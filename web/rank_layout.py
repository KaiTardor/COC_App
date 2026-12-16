"""Size an alternative static layout for the heaviest ranking cohorts."""

import argparse
import gzip
import json
from pathlib import Path

from . import rankings
from .contract import encode


def gzip_size(value):
    return len(gzip.compress(encode(value), compresslevel=6, mtime=0))


def materialize(kind, metric, rows):
    fields, value, sample, tag = rankings.ranking_fields(kind, metric)
    ordered = rankings.ordered_candidates(rows, fields, value, sample, tag)
    # Apply each threshold before selecting 100. Store only changed results.
    # This file answers one complete cohort/metric with no dependence on other assets.
    variants = {}
    previous = None
    for minimum in range(5, 101):
        top = [[row["position"], row["sample"], *(row[name] for name in fields)]
               for row in rankings.top_at_minimum(ordered, minimum, value, sample)]
        if top != previous:
            variants[minimum] = top
            previous = top
    return variants


def study(package):
    out = []
    for kind in ("player", "clan"):
        largest = []
        for path in (package / "ranking" / kind).glob("*.json"):
            for cohort, rows in json.loads(path.read_bytes()).items():
                largest.append((len(rows), cohort, rows))
        for count, cohort, rows in sorted(largest, reverse=True)[:12]:
            metrics = (("destruction",) if cohort.endswith("/True") else ("triples", "avg_stars")
                       ) if kind == "player" else ("wins", "usage")
            for metric in metrics:
                variants = materialize(kind, metric, rows)
                out.append({"kind": kind, "cohort": cohort, "metric": metric, "candidates": count,
                            "candidate_gzip": gzip_size(rows), "materialized_gzip": gzip_size(variants),
                            "distinct_minimum_results": len(variants)})
    return out


def validate_example(package, snapshot, estimates):
    """Compare the largest general and destruction populations with the app."""
    from app.queries.analysis import ranked_players

    from .benchmark import compare_rank
    from .contract import slot

    if package.name != snapshot.name:
        raise ValueError("The package and oracle snapshot must match")
    checks = 0
    for metric in ("triples", "destruction"):
        largest = next(item for item in estimates if item["kind"] == "player" and item["metric"] == metric)
        cohort = largest["cohort"]
        bucket = slot(cohort, rankings.BUCKETS)
        rows = json.loads((package / "ranking" / "player" / f"{bucket}.json").read_bytes())[cohort]
        variants = materialize("player", metric, rows)
        month, mode, division, attack, defense, _ = cohort.split("/")
        for minimum in (5, 6, 7, 17, 100):
            chosen = variants[max(bound for bound in variants if bound <= minimum)]
            actual = [dict(zip(("position", "sample", *rankings.PLAYER_FIELDS), row)) for row in chosen]
            expected = ranked_players(snapshot, month, mode, int(attack), int(defense),
                                      division or None, minimum, metric)
            compare_rank(actual, expected, (cohort, minimum, metric))
            checks += 1
    return checks


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", type=Path)
    parser.add_argument("--snapshot", type=Path)
    args = parser.parse_args()
    estimates = study(args.package)
    checks = validate_example(args.package, args.snapshot, estimates) if args.snapshot else None
    print(encode({"materialization": estimates, "oracle_checks": checks}).decode())
