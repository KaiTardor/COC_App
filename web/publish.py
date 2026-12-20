"""Build a versioned serving package from an explicitly pinned local Gold snapshot."""

import argparse
import re
import shutil
import tempfile
from pathlib import Path
from time import perf_counter

from app.queries import analysis, overview, profiles as source_profiles
from app.services.database import connection

from . import profiles, rankings, search
from .contract import VERSION, Writer, digest, distribution, encode, pinned_snapshot, verify


def aggregates(snapshot):
    return {
        "global": overview.global_metrics(snapshot),
        "wars": overview.monthly_wars(snapshot).to_pylist(),
        "attacks": overview.monthly_attacks(snapshot).to_pylist(),
        "distribution": overview.attack_distribution(snapshot).to_pylist(),
        "matchups": overview.town_hall_counts(snapshot).to_pylist(),
        "normal_coverage": analysis.normal_war_coverage(snapshot, None).to_dict("records"),
    }


def public_audit(root):
    # Defense in depth: publication uses explicit columns and never copies Gold metadata,
    # configuration files, or environment variables. Names are user-provided text.
    forbidden = re.compile(
        rb'(?i)("(?:databricks_(?:host|token)|coc_activation_(?:url|token)|api_token|client_secret)"\s*:'
        rb'|https?://[^"/\s]*(?:databricks\.com|databricks\.net|coc-activation-[^"/\s]*)'
        rb'|/Volumes/(?:dev|pro)_coc/|dapi[a-f0-9]{32}\b)'
    )
    for file in root.rglob("*.json"):
        if forbidden.search(file.read_bytes()):
            raise ValueError(f"Possible private configuration in {file.relative_to(root)}")


def publish(root, snapshot_id, out):
    start = perf_counter()
    snapshot, gold = pinned_snapshot(root, snapshot_id)
    if out.resolve().is_relative_to(root.resolve()) or out.exists():
        raise ValueError("Choose a fresh output directory outside the snapshot store")
    out.parent.mkdir(parents=True, exist_ok=True)
    seconds = {"source_validation": round(perf_counter() - start, 3)}
    with tempfile.TemporaryDirectory(dir=out.parent, prefix=".web-serving-") as work:
        target = Path(work) / snapshot_id
        writer = Writer(target)
        stage = perf_counter()
        global_data = aggregates(snapshot)
        # Home only needs headline totals. Coverage is loaded on demand.
        writer.write("global.json", global_data.pop("global"))
        writer.write("coverage.json", global_data)
        seconds["aggregates"] = round(perf_counter() - stage, 3)
        entity_counts = {}
        history_fields = {}
        with connection(snapshot) as con:
            stage = perf_counter()
            search.build_case_map(con, writer)
            for kind in ("clan", "player"):
                entities = search.dimensions(con, kind)
                entity_counts[kind] = search.build(writer, kind, entities)
                profiles.build_headers(writer, kind, entities)
            seconds["search_and_headers"] = round(perf_counter() - stage, 3)
            stage = perf_counter()
            for dataset, fn, alias, kind in [
                ("clan", source_profiles.clan_record, "c", "clan"),
                ("player", source_profiles.player_record, "p", "player"),
                ("player_attacks", source_profiles.player_attack_history, "p", "player"),
            ]:
                history_fields[dataset] = profiles.build_history(
                    writer, con, dataset, fn, alias, kind, capped=dataset == "player_attacks"
                )
            seconds["history"] = round(perf_counter() - stage, 3)
            stage = perf_counter()
            ranking_report = rankings.build(writer, con)
            seconds["rankings_and_format_comparison"] = round(perf_counter() - stage, 3)

        writer.write("inventory.json", writer.files)
        writer.write("manifest.json", {
            "format_version": VERSION,
            "snapshot_id": snapshot_id,
            "published_at_utc": gold["created_at_utc"],
            "inventory_sha256": digest(target / "inventory.json"),
            "entity_counts": entity_counts,
            "history_fields": history_fields,
            "ranking_fields": {"player": rankings.PLAYER_FIELDS, "clan": rankings.CLAN_FIELDS},
            "partitions": {
                "tag": search.TAG_BUCKETS, "gram": search.GRAM_BUCKETS, "lex_rows": search.LEXICON_ROWS,
                "header": profiles.HEADER_BUCKETS, "history": profiles.HISTORY_BUCKETS,
                "rank_player": rankings.BUCKETS, "rank_clan": 64, "rank_selectors": 32,
            },
            "start": ["global.json"],
        })
        stage = perf_counter()
        verify(target)
        public_audit(target)
        seconds["package_validation"] = round(perf_counter() - stage, 3)
        groups = {}
        for name, metadata in writer.files.items():
            path = name.split("/")
            group = "/".join(path[:-1]) if len(path) > 1 else path[0]
            groups.setdefault(group, []).append(metadata)
        if len(writer.files) > 20_000:
            raise ValueError("Package exceeds the Static Assets file count")
        report = {
            "snapshot_id": snapshot_id, "local_catalog": gold["catalog"],
            "source_rows": {table: meta["rows"] for table, meta in gold["tables"].items()},
            "package": stats(writer.files.values()),
            "groups": {name: stats(files) for name, files in groups.items()},
            "rankings": ranking_report, "seconds": seconds,
            "total_seconds": round(perf_counter() - start, 3),
        }
        work_out = Path(work) / "output"
        work_out.mkdir()
        shutil.move(target, work_out)
        (work_out / "build-report.json").write_bytes(encode(report))
        work_out.rename(out)
    return report


def stats(files):
    files = list(files)
    return {measure: distribution([meta[measure] for meta in files])
            for measure in ("bytes", "gzip_bytes")}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--snapshot-id", required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    report = publish(args.root, args.snapshot_id, args.out)
    print(encode({key: report[key] for key in ("snapshot_id", "package", "seconds", "total_seconds")}).decode())


if __name__ == "__main__":
    main()
