"""Sample the expanded static layouts against the existing public DuckDB queries."""

import argparse
from pathlib import Path
import hashlib

from app.queries import analysis, overview, profiles
from app.services.database import connection

from .benchmark import json_records
from .contract import encode, slot
from .optimize import load


def canonical(value):
    if isinstance(value, float):
        return round(value, 9)
    if isinstance(value, list):
        return [canonical(item) for item in value]
    if isinstance(value, dict):
        return {key: canonical(item) for key, item in value.items()}
    return value


def compare(actual, expected, label):
    if canonical(actual) != canonical(expected):
        raise AssertionError(f"{label}: expected {str(expected)[:650]}, got {str(actual)[:650]}")


def aggregate(rows, keys, sums):
    by_key = {}
    for row in rows:
        key = tuple(row[name] for name in keys)
        total = by_key.setdefault(key, dict(zip(keys, key)))
        for field in sums:
            if row[field] is not None:
                total[field] = (total.get(field) or 0) + row[field]
            else:
                total.setdefault(field, None)
    return list(by_key.values())


def read_views(base):
    manifest = load(base / "version.json")
    cache = {}

    def blob(address):
        if address not in cache:
            cache[address] = load(base / "blobs" / f"{address}.json")
        return cache[address]

    def get(dataset, key=None):
        address, encoding, *fields = manifest["public_views"][dataset]
        if encoding == 0:
            return blob(address)
        directory = blob(address)
        if encoding == 1:
            return blob(directory[slot(key, len(directory))]).get(key, [])
        bits = f"{int.from_bytes(hashlib.sha256(key.encode()).digest(), 'big'):0256b}"
        address = next((address for prefix, address in directory.items() if bits.startswith(prefix)), None)
        value = blob(address).get(key, []) if address else []
        return [dict(zip(fields[0], row)) for row in value] if fields else value

    return manifest, blob, get


def compare_layouts(before, after):
    """Compare every decoded key, row and scalar for a pinned history layout."""
    earlier = load(before / "version.json")
    later = load(after / "version.json")
    if earlier["snapshot_id"] != later["snapshot_id"]:
        raise ValueError("Layout comparison requires the same Gold snapshot")
    counts = {}
    for dataset, (address, encoding, *_) in earlier["public_views"].items():
        _, old_blob, _ = read_views(before)
        _, new_blob, get = read_views(after)
        if encoding == 0:
            if old_blob(address) != get(dataset):
                raise AssertionError(f"Changed {dataset}")
            counts[dataset] = 1
            continue
        total = 0
        old_directory = old_blob(address)
        old_leaves = old_directory.values() if isinstance(old_directory, dict) else old_directory
        for old_address in set(old_leaves):
            for key, value in old_blob(old_address).items():
                actual = get(dataset, key)
                if isinstance(value, list) and isinstance(actual, list):
                    if value and isinstance(value[0], dict):
                        actual = [{field: row.get(field) for field in value[0]} for row in actual]
                    elif encoding == 2:
                        fields = earlier["public_views"][dataset][2]
                        actual = [[row.get(field) for field in fields] for row in actual]
                compare(actual, value, f"{dataset}/{key}")
                total += 1
        new_address, new_encoding, *_ = later["public_views"][dataset]
        directory = new_blob(new_address)
        leaves = directory if new_encoding == 1 else directory.values()
        if sum(len(new_blob(key)) for key in set(leaves)) != total:
            raise AssertionError(f"Changed key count in {dataset}")
        counts[dataset] = total
    return counts


def check(snapshot, base):
    manifest, blob, get = read_views(base)
    if snapshot.name != manifest["snapshot_id"]:
        raise ValueError("The oracle and publication must use the same snapshot")
    fixture = {"snapshot": snapshot.name, "counts": {}, "profiles": {}, "groups": []}
    compare(blob(manifest["global"]), overview.global_metrics(snapshot), "global")
    coverage = blob(manifest["coverage"])
    coverage_queries = {
        "wars": overview.monthly_wars,
        "attacks": overview.monthly_attacks,
        "distribution": overview.attack_distribution,
        "matchups": overview.town_hall_counts,
    }
    for key, query in coverage_queries.items():
        compare(coverage[key], json_records(query(snapshot).to_pandas()), f"coverage/{key}")
    normal = coverage["normal_coverage"]
    compare(normal, json_records(analysis.normal_war_coverage(snapshot, None)), "coverage/normal")
    for row in normal:
        month = row["season"] + "-01" if row["season"] else None
        if month:
            compare([row], json_records(analysis.normal_war_coverage(snapshot, month)), f"coverage/normal/{month}")
    fixture["coverage_rows"] = {key: len(rows) for key, rows in coverage.items()}
    for term, address in manifest.get("search_highlights", {}).items():
        hits = blob(address)
        for kind in ("clan", "player"):
            compare(hits[kind], [list(row.values()) for row in profiles.search_entities(snapshot, kind, term)],
                    f"search/{kind}/{term}")

    def assert_selected(values, oracle, name, order=None):
        expected = json_records(oracle) if hasattr(oracle, "to_dict") else oracle
        if expected:
            projected = [{key: value.get(key) for key in expected[0]} for value in values]
        else:
            projected = values
        if order:
            key = lambda row: tuple((row[field] is None, row[field]) for field in order)
            projected, expected = sorted(projected, key=key), sorted(expected, key=key)
        compare(projected, expected, name)
        fixture["counts"][name] = fixture["counts"].get(name, 0) + 1
        return expected

    with connection(snapshot) as con:
        # Choose observed tags representative of both formats. Keep a familiar
        # tag when present, as well as a repeat player with multiple cohorts.
        clan = con.execute("""
            select c.clan_tag from fct_war_results w join dim_clan c using(id_clan)
            group by 1 order by count(distinct w.war_type) desc, count(*) desc, 1 limit 1
        """).fetchone()[0]
        player = con.execute("""
            select p.player_tag from fct_war_attacks a join dim_player p on p.id_player=a.id_attacker
            group by 1 order by count(distinct a.war_type) desc, count(*) desc, 1 limit 1
        """).fetchone()[0]
    for kind, tags in (("clan", [clan, "#22QCLJQYV"]), ("player", [player, "#20YYQLCY8"])):
        for tag in dict.fromkeys(tags):
            attack_rows = get(f"{kind}-attacks", tag)
            month = next((row["month"] for row in reversed(attack_rows) if row["month"]), None)
            fixture["profiles"].setdefault(kind, {"tag": tag, "month": month})
            for season, mode in ((None, None), (month, None), (month, "cwl"), (None, "normal")):
                date = season + "-01" if season else None
                pick = lambda rows: [r for r in rows if (not season or r["month"] == season)
                                     and (not mode or r["war_type"] == mode)]
                attack_keys = ("attacker_th", "defender_th", "stars", "war_type")
                assert_selected(aggregate(pick(attack_rows), attack_keys,
                                          ("attacks", "destruction_sum", "attacks_with_destruction")),
                                profiles.attack_breakdown(snapshot, kind, tag, date, mode), "attack-breakdown", attack_keys)
                if kind == "player":
                    defense = aggregate(pick(get("player-defense", tag)), ("attacker_th",),
                                        ("attacks", "scored", "stars_sum", "measured", "destruction_sum"))
                    for row in defense:
                        row["stars"] = row["stars_sum"] / row["scored"] if row["scored"] else None
                        row["destruction"] = row["destruction_sum"] / row["measured"] if row["measured"] else None
                    assert_selected(defense, profiles.player_defense(snapshot, tag, date, mode), "defense", ("attacker_th",))
                    peers = aggregate(pick(get("peers", tag)), ("war_type",), ("total", "matched", "peers", "own_triples", "peer_triples"))
                    assert_selected(peers, analysis.peer_triples(snapshot, tag, date, mode), "weighted-peers", ("war_type",))
                else:
                    own = aggregate(pick(get("roster", tag)), ("tag", "player", "observed_th"), ("sample", "stars", "triples"))
                    for row in own:
                        row["avg_stars"] = row["stars"] / row["sample"] if row["sample"] and row["stars"] is not None else None
                        row["triple_rate"] = 100 * row["triples"] / row["sample"] if row["sample"] and row["triples"] is not None else None
                    own.sort(key=lambda r: (r["stars"] is None, -(r["stars"] or 0), r["sample"] is None,
                                            -(r["sample"] or 0), r["tag"]))
                    assert_selected(own[:100], profiles.clan_players(snapshot, tag, date, mode), "clan-roster")
            if kind == "clan":
                for season in dict.fromkeys([None, month]):
                    date = season + "-01" if season else None
                    normal = [r for r in get("clan-normal", tag) if not season or r["month"] == season]
                    # DuckDB count is zero for no wars, while count_if on the
                    # empty selection is null. A populated bucket can contain
                    # genuine zero capture counts.
                    totals = {"wars": sum(row["wars"] for row in normal),
                              **{key: sum(row[key] for row in normal) if normal else None
                                 for key in ("with_attacks", "with_players")}}
                    compare(totals,
                            profiles.clan_normal_coverage(snapshot, tag, date), "normal-capture")
                    fixture["counts"]["normal-capture"] = fixture["counts"].get("normal-capture", 0) + 1
                    cwl = [r for r in get("clan-cwl", tag) if not season or r["season"] == season]
                    assert_selected(cwl, analysis.clan_cwl_seasons(snapshot, tag, date), "division-peer-wins", ("season", "division_name"))
                groups = analysis.league_groups(snapshot, None, None, tag)
                assert_selected(get("clan-groups", tag), groups, "group-index", ("month", "group_key"))
                for item in groups[:2]:
                    row = get("groups", f"{item['month']}/{item['group_key']}")
                    assert_selected(row["participants"], analysis.group_clans(snapshot, item["month"], item["group_key"]), "group-participants")
                    assert_selected([row], [item], "group-coverage")
                    fixture["groups"].append({"clan": tag, "month": item["month"], "id": item["group_key"]})
    for month in get("league-months"):
        row = get("leagues", month)
        date = month + "-01"
        compare(row["summary"], analysis.league_summary(snapshot, date, None), "league-summary")
        fixture["counts"]["league-summary"] = fixture["counts"].get("league-summary", 0) + 1
        assert_selected(row["coverage"], analysis.league_division_coverage(snapshot, date), "league-coverage")
        for division in list(row["rounds"])[:3]:
            assert_selected(row["rounds"][division], analysis.league_rounds(snapshot, date, division or None), "league-rounds")
    return fixture


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("publication", type=Path)
    parser.add_argument("result", type=Path)
    parser.add_argument("--compare-layout", type=Path)
    args = parser.parse_args()
    result = check(args.snapshot, args.publication)
    if args.compare_layout:
        result["layout_keys"] = compare_layouts(args.compare_layout, args.publication)
    args.result.write_bytes(encode(result))
    print(encode(result).decode())
