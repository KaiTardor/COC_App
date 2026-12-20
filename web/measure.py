"""Summarize physical assets, duplication and cross-entity search actions."""

import argparse
import json
from pathlib import Path

from .contract import distribution, encode


def duplication(package):
    results = {}
    for kind in ("clan", "player"):
        short_entries = 0
        short_tags = set()
        names = set()
        gram_entries = 0
        references = 0
        for path in (package / "search" / kind / "short").glob("*.json"):
            for entries in json.loads(path.read_bytes()).values():
                short_entries += len(entries)
                short_tags.update(row[0] for row in entries)
        for path in (package / "search" / kind / "grams").glob("*.json"):
            for entries in json.loads(path.read_bytes()).values():
                gram_entries += len(entries)
                for name, ids in entries:
                    references += len(ids)
                    names.add(name)
        results[kind] = {"short_entries": short_entries, "short_distinct_tags": len(short_tags),
                         "gram_name_entries": gram_entries, "gram_distinct_names": len(names),
                         "gram_id_references": references}
    player_cohorts = {}
    for path in (package / "ranking" / "player").glob("*.json"):
        player_cohorts.update(json.loads(path.read_bytes()))
    results["ranking"] = {
        "identical_measured_cohorts": sum(
            rows == player_cohorts.get(key.removesuffix("/True") + "/False")
            for key, rows in player_cohorts.items() if key.endswith("/True")
        ),
        "identical_measured_rows": sum(
            len(rows) for key, rows in player_cohorts.items()
            if key.endswith("/True") and rows == player_cohorts.get(key.removesuffix("/True") + "/False")
        ),
    }
    return results


def search_actions(package, report):
    sizes = json.loads((package / "inventory.json").read_bytes())
    base = sizes["search/case.json"]["gzip_bytes"]
    cases = {(row["term"], row["kind"]): row for row in report["search"]}
    terms = sorted({term for term, _ in cases if (term, "clan") in cases and (term, "player") in cases})
    output = {}
    for strategy in ("scan", "grams"):
        output[strategy] = []
        for term in terms:
            parts = [cases[term, kind][strategy] for kind in ("clan", "player")]
            output[strategy].append({
                "term": term, "gzip_bytes": sum(part["gzip_bytes"] for part in parts) - base,
                "requests": sum(part["requests"] for part in parts) - 1,
            })
    return output


def family(sizes, paths):
    return {measure: distribution([sizes[path][measure] for path in paths])
            for measure in ("bytes", "gzip_bytes")}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("build", type=Path)
    args = parser.parse_args()
    report = json.loads((args.build / "build-report.json").read_bytes())
    package = args.build / report["snapshot_id"]
    sizes = json.loads((package / "inventory.json").read_bytes())
    output = {"snapshot_id": report["snapshot_id"], "duplicates": duplication(package), "search": {}}
    for layouts in [("tag", "lex"), ("tag", "lex", "short", "grams")]:
        paths = [path for path in sizes if path.startswith("search/") and (
            path == "search/case.json" or path.split("/")[2] in layouts
        )]
        output["search"]["+".join(layouts)] = family(sizes, paths)
    parity = args.build / "parity.json"
    if parity.exists():
        output["search_actions"] = search_actions(package, json.loads(parity.read_bytes()))
    print(encode(output).decode())
