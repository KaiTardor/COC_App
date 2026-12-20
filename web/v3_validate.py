"""Verify the full ranking layout and model asset growth without synthetic Gold."""

import argparse
import gzip
import hashlib
import math
from collections import Counter
from pathlib import Path

from . import rankings
from .contract import encode
from .optimize import flat, load


def verify_ranks(v1, v2):
    manifest = load(v2 / "version.json")
    cache = {}

    def blob(content_hash):
        if content_hash not in cache:
            cache[content_hash] = load(v2 / "blobs" / f"{content_hash}.json")
        return cache[content_hash]

    comparisons = Counter()
    all_precomputed = {}
    for kind in ("player", "clan"):
        config = manifest["ranking"][kind]
        cohorts = dict(flat(v1, f"ranking/{kind}"))
        hot = blob(config["hot"])
        cold = {key: value for leaf in blob(config["cold"]).values() for key, value in blob(leaf).items()}
        aliases = set(blob(config["aliases"]))
        for cohort, candidates in cohorts.items():
            resolved = cohort.removesuffix("/True") + "/False" if cohort in aliases else cohort
            metrics = (("destruction",) if cohort.endswith("/True") else ("triples", "avg_stars")
                       ) if kind == "player" else ("wins", "usage")
            for metric in metrics:
                address = hot.get(f"{resolved}/{metric}")
                fields, value, sample, tag = rankings.ranking_fields(kind, metric)
                ordered = rankings.ordered_candidates(candidates, fields, value, sample, tag)
                if not address:
                    assert cold.get(resolved) == candidates, (cohort, metric)
                variants = blob(address) if address else None
                changes = {}
                previous = None
                # Eligibility can only change immediately after an observed sample count.
                boundaries = sorted({5, *(row[sample] + 1 for row in ordered if 5 <= row[sample] < 100)})
                for minimum in boundaries:
                    response = [[row["position"], row["sample"], *(row[field] for field in fields)]
                                for row in rankings.top_at_minimum(ordered, minimum, value, sample)]
                    if response != previous:
                        changes[str(minimum)] = response
                        previous = response
                if variants is not None:
                    assert variants == changes, (cohort, metric)
                encoded = encode(changes)
                all_precomputed.setdefault(hashlib.sha256(encoded).hexdigest(),
                                           (len(encoded), len(gzip.compress(encoded, compresslevel=6, mtime=0))))
                comparisons["threshold_cases"] += 96
                comparisons["hot_metric_combinations" if address else "cold_metric_combinations"] += 1
                comparisons["threshold_boundaries"] += len(boundaries)
    return {**comparisons, "all_precompute_unique_blobs": len(all_precomputed),
            "all_precompute_gzip_bytes": sum(item[1] for item in all_precomputed.values())}


def family(route):
    parts = route.split("/")
    if route.startswith("search/") and len(parts) >= 3:
        return "/".join(parts[:3])
    return "/".join(parts[:2])


def model(report, shared):
    grouped = {}
    for route, content_hash in report["routes"].items():
        name = family(route)
        grouped.setdefault(name, set()).add(content_hash)
    totals = {}
    for name, hashes in grouped.items():
        totals[name] = {"blobs": len(hashes), "gzip": sum(report["files"][digest][1] for digest in hashes),
                        "raw": sum(report["files"][digest][0] for digest in hashes),
                        "max_raw": max(report["files"][digest][0] for digest in hashes),
                        "max_gzip": max(report["files"][digest][1] for digest in hashes)}
    seen = set()
    results = []
    for multiplier in (1, 3, 5, 10):
        asset_count = 0
        gzip_bytes = 0
        max_raw = 0
        max_gzip = 0
        for name, values in totals.items():
            if name in {"global", "coverage", "search/case", "ranking/scopes", "ranking/selectors"}:
                slope = 0
            elif name == "history/player_attacks":
                slope = .70
            elif name == "history/player":
                slope = .80
            elif name == "history/clan":
                slope = .55
            elif name.startswith("ranking/"):
                slope = .65
            elif "/short" in name:
                slope = .35
            else:
                slope = .40 if "clan" in name else 1
            scale = 1 + (multiplier - 1) * slope
            asset_count += math.ceil(values["blobs"] * scale)
            gzip_bytes += round(values["gzip"] * scale)
            max_raw = max(max_raw, round(values["max_raw"] * scale))
            max_gzip = max(max_gzip, round(values["max_gzip"] * scale))
            seen.update(grouped[name])
        asset_count -= sum(len(hashes) for hashes in grouped.values()) - len(seen)
        results.append({"growth": multiplier, "files_for_constant_payload": asset_count,
                        "two_with_frontend_no_reuse": 2 * asset_count + 203,
                        "two_if_shared_fraction_holds": round(asset_count * (2 - shared)) + 203,
                        "gzip_one": gzip_bytes, "max_raw_if_fixed_shards": max_raw,
                        "max_gzip_if_fixed_shards": max_gzip})
    return {"families": totals, "growth": results}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("v1", type=Path)
    parser.add_argument("v2", type=Path)
    parser.add_argument("previous", type=Path)
    args = parser.parse_args()
    current, previous = (load(path / "report.json") for path in (args.v2, args.previous))
    shared = len(set(current["files"]) & set(previous["files"])) / len(current["files"])
    print(encode({"rank": verify_ranks(args.v1, args.v2), **model(current, shared)}).decode())
