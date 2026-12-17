"""Model growth from measured artifact groups; no synthetic snapshots are generated."""

import argparse
import json
import math
from pathlib import Path

from .contract import ASSET_LIMIT, encode


FILES_LIMIT = 20_000
FRONTEND_RESERVE = 200


def multiplier(group, growth):
    # Scenario, not a forecast: catalogue grows fastest, old clans accumulate
    # more detail, and more observations can make rank cohorts denser.
    slopes = {
        "players": 1.0, "clans": 0.40, "wars": 0.55,
        "participations": 0.80, "attacks": 0.70, "cohort_candidates": 0.65,
        "distinct_name_grams": 0.35,
    }
    factors = {name: 1 + (growth - 1) * slope for name, slope in slopes.items()}
    if group == "history/player_attacks":
        return factors["attacks"]
    if group == "history/clan":
        return factors["wars"]
    if group == "history/player":
        return factors["participations"]
    if group.startswith("ranking/"):
        return factors["cohort_candidates"]
    if group.startswith("search/") and group.endswith("/short"):
        return factors["distinct_name_grams"]
    if "player" in group:
        return factors["players"]
    if "clan" in group:
        return factors["clans"]
    return 1


def model(report, growth, *, uniform=False):
    assets = total_raw = total_gzip = largest = largest_gzip = stable_files = 0
    weighted_p95 = {}
    for group, measures in report["groups"].items():
        scale = (growth if "/" in group else 1) if uniform else multiplier(group, growth)
        raw, gzip = measures["bytes"], measures["gzip_bytes"]
        # Lexicon pages have a fixed number of rows; the other layouts have a
        # fixed number of shards. Scaled maxima assume unchanged skew.
        lex = group.endswith("/lex")
        count = math.ceil(raw["files"] * scale) if lex else raw["files"]
        assets += count
        largest = max(largest, round(raw["max"] * (1 if lex else scale)))
        largest_gzip = max(largest_gzip, round(gzip["max"] * (1 if lex else scale)))
        if group in {"search/player/grams", "history/player", "history/player_attacks", "ranking/player"}:
            weighted_p95[group] = round(gzip["p95"] * scale)
        total_raw += round(raw["total"] * scale)
        total_gzip += round(gzip["total"] * scale)
        # A separate layout with constant per-file payload, preserving bucket families.
        stable_files += math.ceil(raw["files"] * scale)
    return {
        "growth": growth, "raw_bytes": total_raw, "gzip_bytes": total_gzip,
        "fixed_layout_files": assets, "fixed_max_raw": largest, "fixed_max_gzip": largest_gzip,
        "selected_shards_p95_gzip_bytes": weighted_p95,
        "two_versions_with_frontend": 2 * assets + FRONTEND_RESERVE,
        "files_at_constant_payload": stable_files,
        "two_versions_at_constant_payload": 2 * stable_files + FRONTEND_RESERVE,
        "fits_count": 2 * assets + FRONTEND_RESERVE <= FILES_LIMIT,
        "fits_file_size": largest <= ASSET_LIMIT,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("build_report", type=Path)
    args = parser.parse_args()
    report = json.loads(args.build_report.read_bytes())
    print(encode({label: [model(report, x, uniform=uniform) for x in (1, 3, 5, 10)]
                  for label, uniform in [("non_uniform", False), ("uniform", True)]}).decode())
