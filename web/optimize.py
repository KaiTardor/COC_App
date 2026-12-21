"""Repack verified v1 derivatives as content-addressed, static v2 assets."""

import argparse
import base64
import gzip
import hashlib
import json
import math
import os
import re
import resource
import shutil
import tempfile
from pathlib import Path
from time import perf_counter, process_time

from . import profiles, rankings, search
from .contract import ASSET_LIMIT, MOBILE_BLOB_GZIP_LIMIT, distribution, encode, pinned_snapshot, slot, verify
from .publish import public_audit
from .rank_layout import materialize


VERSION = 2
FRONTEND_RESERVE = 200


def load(path):
    return json.loads(path.read_bytes())


def packed_bytes(data):
    return len(gzip.compress(data, compresslevel=6, mtime=0))


class Blobs:
    def __init__(self, root):
        self.root = root
        self.files = {}
        self.routes = {}
        self.hash_seconds = 0.0
        (root / "blobs").mkdir(parents=True)

    def add(self, route, value):
        data = encode(value)
        if len(data) > ASSET_LIMIT:
            raise ValueError(f"Oversize asset: {route}")
        start = perf_counter()
        digest = hashlib.sha256(data).hexdigest()
        self.hash_seconds += perf_counter() - start
        if digest not in self.files:
            (self.root / "blobs" / f"{digest}.json").write_bytes(data)
            self.files[digest] = [len(data), packed_bytes(data)]
        if route in self.routes:
            raise ValueError(f"Duplicated logical route: {route}")
        self.routes[route] = digest
        return digest

    def hash_buckets(self, route, values, n):
        buckets = [{} for _ in range(n)]
        for key, value in values:
            buckets[slot(key, n)][key] = value
        return self.add(route, [self.add(f"{route}/{i}", dict(sorted(row.items())))
                                for i, row in enumerate(buckets)])

    def adaptive(self, route, values, target, *, short=False, paged=False):
        """Split by successive bits, without over-splitting into sixteen leaves."""
        entries = [(f"{int.from_bytes(hashlib.sha256(key.encode()).digest(), 'big'):0256b}", key, value,
                    len(encode([key, value])) + 1) for key, value in values.items()]
        leaves = {}

        def place(prefix, partition):
            if sum(entry[3] for entry in partition) > target and len(partition) > 1:
                children = {}
                for entry in partition:
                    children.setdefault(entry[0][len(prefix)], []).append(entry)
                for digit, child in sorted(children.items()):
                    place(prefix + digit, child)
                return
            bucket = {key: value for _, key, value, _ in sorted(partition, key=lambda x: x[1])}
            if short:
                rows = {}
                lists = {}
                for key, matches in bucket.items():
                    lists[key] = [rows.setdefault(tuple(row), len(rows)) for row in matches]
                bucket = [lists, list(rows)]
            leaves[prefix] = self.add(f"{route}/{prefix}", bucket)

        place("", entries)
        if paged:
            pages = [{} for _ in range(32)]
            for prefix, address in leaves.items():
                if len(prefix) >= 5:
                    pages[int(prefix[:5], 2)][prefix] = address
                else:
                    for index, page in enumerate(pages):
                        if f"{index:05b}".startswith(prefix):
                            page[prefix] = address
            return self.add(route, [self.add(f"{route}/directory/{i}", page) for i, page in enumerate(pages)])
        return self.add(route, leaves)


def flat(source, route):
    for path in sorted((source / route).glob("*.json")):
        yield from load(path).items()


def repackage_search(source, blobs, kind, n):
    route = f"search/{kind}"
    tags = dict(flat(source, f"{route}/tag"))
    lexicon = [blobs.add(f"{route}/lex/{i}", load(source / route / "lex" / f"{i}.json"))
               for i in range((len(tags) + search.LEXICON_ROWS - 1) // search.LEXICON_ROWS)]
    short = dict(flat(source, f"{route}/short"))
    grams = dict(flat(source, f"{route}/grams"))
    lex_directories = [blobs.add(f"{route}/lex/directory/{i // 64}", lexicon[i:i + 64])
                       for i in range(0, len(lexicon), 64)]
    # Lossy selectivity estimates may pick a suboptimal gram, but zero always
    # proves absence. Matching still checks the full, exact substrings.
    scores = bytearray((256 if kind == "player" else 32) * 1024)
    for gram, rows in grams.items():
        index = slot(gram, len(scores))
        scores[index] = max(scores[index], math.ceil(math.log2(len(rows) + 1) * 8))
    count_dirs = [blobs.add(f"{route}/counts/{i // 4096}", base64.b64encode(scores[i:i + 4096]).decode())
                  for i in range(0, len(scores), 4096)]
    # Larger leaves reduce the number of static assets substantially.
    # Each leaf stays below the small-mobile-read ceiling.
    mobile_target = MOBILE_BLOB_GZIP_LIMIT
    if mobile_target > ASSET_LIMIT:
        raise ValueError("Mobile read ceiling exceeds the asset limit")
    return {
        "tag": blobs.hash_buckets(f"{route}/tag", tags.items(), n),
        "tagAlphabet": "".join(sorted(set("".join(tags)))),
        "tagLengths": sorted({len(tag) for tag in tags}),
        "lex": blobs.add(f"{route}/lex", lex_directories),
        "short": blobs.adaptive(f"{route}/short", short, mobile_target, short=True, paged=True),
        "grams": blobs.adaptive(f"{route}/grams", grams, mobile_target, paged=True),
        "counts": blobs.add(f"{route}/counts", count_dirs),
        "count": len(tags),
    }


def ranking_data(source, blobs):
    kinds = {}
    coverage = {"hot_metrics": 0, "cold_metrics": 0, "alias_populations": 0, "cases": 0,
                "materialized_variants": 0, "largest_hot_gzip": 0}
    for kind in ("player", "clan"):
        route = f"ranking/{kind}"
        candidates = dict(flat(source, route))
        cold = {}
        hot = {}
        aliases = []
        for cohort, rows in sorted(candidates.items()):
            if kind == "player":
                measured = cohort.endswith("/True")
                metrics = ("destruction",) if measured else ("triples", "avg_stars")
                alias = cohort.removesuffix("/True") + "/False"
                if measured and rows == candidates.get(alias):
                    aliases.append(cohort)
            else:
                metrics = ("wins", "usage")
            coverage["cases"] += 96 * len(metrics)
            if cohort in aliases:
                continue
            if packed_bytes(encode(rows)) <= 32 * 1024:
                cold[cohort] = rows
                coverage["cold_metrics"] += len(metrics)
                continue
            for metric in metrics:
                variants = materialize(kind, metric, rows)
                hot[f"{cohort}/{metric}"] = variants
                coverage["hot_metrics"] += 1
                coverage["materialized_variants"] += len(variants)
                coverage["largest_hot_gzip"] = max(coverage["largest_hot_gzip"], packed_bytes(encode(variants)))
            if kind == "player" and not measured:
                other = cohort.removesuffix("/False") + "/True"
                if candidates.get(other) == rows:
                    variants = materialize(kind, "destruction", rows)
                    hot[f"{cohort}/destruction"] = variants
                    coverage["hot_metrics"] += 1
                    coverage["materialized_variants"] += len(variants)
                    coverage["largest_hot_gzip"] = max(coverage["largest_hot_gzip"], packed_bytes(encode(variants)))
        coverage["alias_populations"] += len(aliases)
        kinds[kind] = {
            "cold": blobs.adaptive(f"{route}/cold", cold, MOBILE_BLOB_GZIP_LIMIT),
            "hot": blobs.add(f"{route}/hot", {
                name: blobs.add(f"{route}/hot/{name}", rows) for name, rows in hot.items()
            }),
            "aliases": blobs.add(f"{route}/aliases", aliases),
        }
    selectors = dict(flat(source, "ranking/selectors"))
    scopes = {}
    for key in sorted(selectors):
        month, mode, division, _ = key.split("/")
        options = scopes.setdefault(month, {}).setdefault(mode, [])
        if division not in options:
            options.append(division)
    clan_scopes = {}
    for key, _ in flat(source, "ranking/clan"):
        month, division = key.split("/")
        clan_scopes.setdefault(month, []).append(division)
    return {
        **kinds, "selectors": blobs.hash_buckets("ranking/selectors", selectors.items(), 16),
        "scopes": blobs.add("ranking/scopes", [scopes, {key: sorted(set(divisions))
                                                      for key, divisions in sorted(clan_scopes.items())}]),
    }, coverage


def profile_summaries(source, blobs, manifest):
    for kind, partitions in (("clan", 192), ("player", 640)):
        summaries = {}
        fields = manifest["history_fields"][kind]
        for tag, rows in flat(source, f"history/{kind}"):
            months = {}
            count = attempts = available = successful = measured = 0
            for values in rows:
                row = dict(zip(fields, values))
                count += 1
                month = row["month"]
                app_count = 1 if kind == "clan" else (row["scored_attacks"] or 0)
                if month:
                    key = month[:7]
                    months[key] = months.get(key, 0) + app_count
                if kind == "clan":
                    if row["result"] in {"win", "lose", "tie"}:
                        measured += 1
                        successful += row["result"] == "win"
                    if row["attacks_available"] is not None and row["attacks_used"] is not None:
                        attempts += row["attacks_used"]
                        available += row["attacks_available"]
                else:
                    attempts += row["attack_stars"] or 0
                    available += app_count
                    successful += row["triples"] or 0
                    measured += app_count
            summaries[tag] = [count, attempts, available, successful, measured, sorted(months.items())]
        key = f"profile/{kind}"
        manifest["profiles"][key] = blobs.hash_buckets(key, (
            (tag, [*header, summaries.get(tag)]) for tag, header in flat(source, key)
        ), partitions)


def optimize(source, target, reuse=None):
    wall, cpu = perf_counter(), process_time()
    started = wall
    timings = {}
    phase2 = verify(source)
    provenance = load(source.parent / "build-report.json")
    timings["verify_source"] = round(perf_counter() - started, 3)
    if source.name != phase2["snapshot_id"] or provenance["snapshot_id"] != source.name:
        raise ValueError("Source path must pin the manifest ID")
    if target.exists() or target.resolve().is_relative_to(source.resolve()):
        raise ValueError("Choose a fresh output directory outside the source")
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent, prefix=".clan-v2-") as work:
        out = Path(work) / "output"
        blobs = Blobs(out)
        manifest = {key: phase2[key] for key in
                    ("snapshot_id", "published_at_utc", "history_fields", "ranking_fields")}
        manifest["format_version"] = VERSION
        if reuse:
            old = load(reuse / "report.json")
            prior = load(reuse / "version.json")
            if old["catalog"] != provenance["local_catalog"] or prior["snapshot_id"] != source.name:
                raise ValueError("Reuse must be from the same immutable snapshot and catalog")
            for name in ("global", "coverage", "ranking", "profiles"):
                manifest[name] = prior[name]
            manifest["profiles"] = dict(manifest["profiles"])
            for route, key in old["routes"].items():
                if route.startswith(("search/", "profile/")):
                    continue
                blobs.routes[route] = key
                if key not in blobs.files:
                    old_file = reuse / "blobs" / f"{key}.json"
                    new_file = blobs.root / "blobs" / f"{key}.json"
                    try:
                        os.link(old_file, new_file)
                    except OSError:
                        shutil.copyfile(old_file, new_file)
                    blobs.files[key] = old["files"][key]
        else:
            manifest["global"] = blobs.add("global", load(source / "global.json"))
            manifest["coverage"] = blobs.add("coverage", load(source / "coverage.json"))
        started = perf_counter()
        manifest["case"] = blobs.add("search/case", load(source / "search" / "case.json"))
        manifest["search"] = {kind: repackage_search(source, blobs, kind, n)
                              for kind, n in [("clan", 32), ("player", 256)]}
        timings["search"] = round(perf_counter() - started, 3)
        started = perf_counter()
        if reuse:
            coverage = dict(old["rank_coverage"])
        else:
            manifest["profiles"] = {}
            for name, buckets in [("history/clan", 256), ("history/player", 768),
                                  ("history/player_attacks", 384)]:
                manifest["profiles"][name] = blobs.hash_buckets(name, flat(source, name), buckets)
            timings["profiles"] = round(perf_counter() - started, 3)
            started = perf_counter()
            manifest["ranking"], coverage = ranking_data(source, blobs)
            timings["ranking"] = round(perf_counter() - started, 3)
        started = perf_counter()
        profile_summaries(source, blobs, manifest)
        coverage["cold_metrics"] = coverage["cases"] // 96 - coverage["hot_metrics"]
        timings["profile_summaries"] = round(perf_counter() - started, 3)
        started = perf_counter()
        asset = out / "version.json"
        asset.write_bytes(encode(manifest))
        public_audit(out)
        timings["public_audit"] = round(perf_counter() - started, 3)
        summary = {
            "snapshot_id": phase2["snapshot_id"], "catalog": provenance["local_catalog"],
            "files": blobs.files, "routes": blobs.routes,
            "wall_seconds": round(perf_counter() - wall, 3), "cpu_seconds": round(process_time() - cpu, 3),
            "hash_seconds": round(blobs.hash_seconds, 3),
            "peak_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            "timings": timings, "rank_coverage": coverage,
        }
        (out / "report.json").write_bytes(encode(summary))
        out.rename(target)
    return summary


def observed_scopes(snapshot):
    """Include the current UI's seasons/divisions even when they have no ranked rows."""
    from app.queries import analysis
    from app.services.database import connection

    player, samples = {}, {}
    for mode in ("cwl", "normal"):
        for item in analysis.attack_seasons(snapshot, mode):
            month = item["season"] + "-01"
            player.setdefault(month, {})[mode] = [""]
            samples.setdefault(month, {})[mode] = item["sample"]
    clan = {month + "-01": [] for month in analysis.seasons(snapshot, "cwl")}
    names = {}
    with connection(snapshot) as con:
        for table, scopes in [("fct_war_attacks", player), ("fct_war_results", clan)]:
            rows = con.execute(f"""
                select distinct strftime(f.month_start_date, '%Y-%m-%d') as month,
                       d.division_id, d.division_name
                from {table} f join dim_cwl_group g using (id_group)
                join dim_division d using (id_division)
                where f.war_type='cwl' and f.month_start_date is not null
                      and d.division_name is not null and d.division_id is not null
                order by month, d.division_id, d.division_name
            """).fetchall()
            for month, division, name in rows:
                names[division] = name
                if month not in scopes:
                    continue
                if table == "fct_war_results":
                    clan[month].append(division)
                elif "cwl" in player[month]:
                    player[month]["cwl"].append(division)
    return [player, clan, names, samples]


def package(current, previous, out, gold_root=None):
    sources = [current, *([previous] if previous else [])]
    reports = [load(source / "report.json") for source in sources]
    manifests = [load(source / "version.json") for source in sources]
    if previous and manifests[0]["snapshot_id"] <= manifests[1]["snapshot_id"]:
        raise ValueError("Expected newest snapshot first")
    if out.exists():
        raise FileExistsError(out)
    ids = {manifest["snapshot_id"] for manifest in manifests}
    # Catalog boundary: paths are read from the caller's known local stores, but
    # the explicit environment marker is never published in an asset.
    catalogs = {report.get("catalog") for report in reports}
    if len(catalogs) != 1 or None in catalogs:
        raise ValueError("Cannot publish packages from different or unknown environments")
    scope_assets = {}
    obsolete_scopes = {}
    if gold_root is not None:
        for manifest, report in zip(manifests, reports):
            snapshot, original = pinned_snapshot(gold_root, manifest["snapshot_id"])
            if original["catalog"] not in catalogs:
                raise ValueError("Gold filter metadata has the wrong catalog or snapshot")
            data = encode(observed_scopes(snapshot))
            key = hashlib.sha256(data).hexdigest()
            old = manifest["ranking"]["scopes"]
            if list(report["routes"].values()).count(old) == 1:
                obsolete_scopes[manifest["snapshot_id"]] = old
            scope_assets[key] = data
            manifest["ranking"]["scopes"] = key
    unique = {key: sizes for report in reports for key, sizes in report["files"].items()
              if key != obsolete_scopes.get(report["snapshot_id"])}
    if len(set(unique) | set(scope_assets)) + len(ids) + 1 + FRONTEND_RESERVE > 20_000:
        raise ValueError("Combined deployable paths exceed Static Assets limit")
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent, prefix=".clan-stage-") as work:
        site = Path(work) / "site"
        files = site / "blobs"
        versions = site / "versions"
        files.mkdir(parents=True)
        versions.mkdir()
        for source, manifest, report in zip(sources, manifests, reports):
            if (manifest["format_version"] != VERSION or manifest["snapshot_id"] != report["snapshot_id"]
                    or not set(report["routes"].values()) <= set(report["files"])):
                raise ValueError("Invalid source publication metadata")
            (versions / f"{manifest['snapshot_id']}.json").write_bytes(encode(manifest))
            for content_hash, (size, _) in report["files"].items():
                if not re.fullmatch(r"[a-f0-9]{64}", content_hash):
                    raise ValueError("Invalid content address")
                if content_hash == obsolete_scopes.get(manifest["snapshot_id"]):
                    continue
                target = files / f"{content_hash}.json"
                if not target.exists():
                    data = (source / "blobs" / f"{content_hash}.json").read_bytes()
                    if len(data) != size or hashlib.sha256(data).hexdigest() != content_hash:
                        raise ValueError(f"Invalid blob: {content_hash}")
                    target.write_bytes(data)
        for content_hash, data in scope_assets.items():
            (files / f"{content_hash}.json").write_bytes(data)
            unique[content_hash] = [len(data), packed_bytes(data)]
        pointer = {"snapshot_id": manifests[0]["snapshot_id"], "format_version": VERSION,
                   "sha256": hashlib.sha256(encode(manifests[0])).hexdigest()}
        pointer_data = encode(pointer)
        (site / "current.json").write_bytes(pointer_data)
        site.rename(out)
    metadata = [pointer_data, *(encode(manifest) for manifest in manifests)]
    totals = {"paths": len(unique) + len(ids) + 1,
              "raw": sum(v[0] for v in unique.values()) + sum(map(len, metadata)),
              "gzip": sum(v[1] for v in unique.values()) + sum(map(packed_bytes, metadata))}
    if previous:
        new, old = reports
        same = set(new["files"]) & set(old["files"])
        routes, old_routes = new["routes"], old["routes"]
        totals.update({
            "unchanged_routes": sum(digest == old_routes.get(route) for route, digest in routes.items()),
            "changed_routes": sum(route in old_routes and digest != old_routes[route]
                                  for route, digest in routes.items()),
            "new_routes": len(set(routes) - set(old_routes)), "removed_routes": len(set(old_routes) - set(routes)),
            "shared_blobs": len(same), "new_blobs": len(set(new["files"]) - same),
            "raw_saved": sum(new["files"][digest][0] for digest in same),
            "gzip_saved": sum(new["files"][digest][1] for digest in same),
        })
    return totals


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    build = commands.add_parser("build")
    build.add_argument("source", type=Path)
    build.add_argument("out", type=Path)
    build.add_argument("--reuse-from", type=Path)
    publish = commands.add_parser("package")
    publish.add_argument("current", type=Path)
    publish.add_argument("out", type=Path)
    publish.add_argument("--previous", type=Path)
    publish.add_argument("--gold-root", type=Path)
    args = parser.parse_args()
    if args.action == "build":
        result = optimize(args.source, args.out, args.reuse_from)
        files = list(result.pop("files").values())
        result.pop("routes")
        result.update(raw=distribution([v[0] for v in files]), gzip=distribution([v[1] for v in files]))
    else:
        result = package(args.current, args.previous, args.out, args.gold_root)
    print(encode(result).decode())


if __name__ == "__main__":
    main()
