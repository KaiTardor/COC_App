"""Verify served artifacts against the current application, and measure cold reads."""

import argparse
import json
import math
import statistics
import tempfile
from pathlib import Path
from time import perf_counter

import duckdb
import pandas as pd

from app.queries import analysis, profiles as source_profiles
from app.services.database import connection

from . import profiles, rankings, search
from .contract import Reader, Writer, encode, verify
from .publish import aggregates, public_audit


TERMS = ("#22QCLJQYV", "#20YYQLCY8", "20YYQLCY8", "#NOTFOUND", "COC", "STYLE",
         "sajad", "War", "Clash", "Dragon", "the", "king", "pro player", "clan",
         "an", "oo", "a", "⚡", "中文", "伊", "İ", "ος", "ÉLITE", "zzzzzz",
         "   ", "")


def json_records(frame):
    rows = frame.astype(object).where(pd.notna(frame), None).to_dict("records")
    for row in rows:
        for field, value in row.items():
            if isinstance(value, pd.Timestamp):
                row[field] = value.date()
    return json.loads(encode(rows))


def equal(actual, expected, label):
    if actual != expected:
        raise AssertionError(f"{label}: expected {str(expected)[:600]}; actual {str(actual)[:600]}")


def measure(root, sizes, action):
    reader = Reader(root, sizes)
    start = perf_counter()
    result = action(reader)
    return result, {"requests": len(reader.cache), "gzip_bytes": reader.bytes,
                    "ms": round(1000 * (perf_counter() - start), 3)}


def search_cases(snapshot, root, sizes, manifest):
    out = []
    for kind in ("clan", "player"):
        with connection(snapshot) as con:
            eligible = search.dimensions(con, kind)
        if kind == "clan":
            eligible = [row for row in eligible if row[-1]]
        observed = max((row for row in eligible if len(row[3] or "") > 4), key=lambda row: row[-1])
        worst_bucket = max(
            (path for path in sizes if path.startswith(f"search/{kind}/grams/")),
            key=lambda path: sizes[path]["gzip_bytes"],
        )
        postings = json.loads((root / worst_bucket).read_bytes())
        worst_gram = max(postings, key=lambda gram: len(postings[gram]))
        worst_term = worst_gram + "\U0010ffff"
        terms = dict.fromkeys((*TERMS, observed[1], observed[1][1:], observed[2], worst_term))
        for term in terms:
            start = perf_counter()
            expected = source_profiles.search_entities(snapshot, kind, term)
            reference = round((perf_counter() - start) * 1000, 3)
            results = {}
            for strategy in ("grams", "scan"):
                actual, timing = measure(root, sizes, lambda reader: search.lookup(
                    reader, kind, term, manifest["entity_counts"][kind], strategy))
                equal(actual, expected, (kind, term, strategy))
                results[strategy] = timing
            out.append({"kind": kind, "term": term, "matches": len(expected),
                        "stress": term == worst_term,
                        "reference_ms": reference, **results})
    return out


def profile_cases(snapshot, root, sizes, manifest):
    out = []
    large_ids = 0
    for kind in ("clan", "player"):
        with connection(snapshot) as con:
            dimensions = search.dimensions(con, kind)
            id_reference = dict(con.execute(
                f"select {kind}_tag, cast(id_{kind} as varchar) from dim_{kind}"
            ).fetchall())
        popular = sorted(dimensions, key=lambda row: -row[-1])[:2]
        unobserved = next(row for row in dimensions if row[-1] == 0)
        large = next(row for row in dimensions if int(row[0]) > 2**53)
        for row in [*popular, unobserved, large, (None, "#NOTFOUND")]:
            tag = row[1]
            actual, timing = measure(root, sizes, lambda reader: reader.bucket(
                f"profile/{kind}", tag, profiles.HEADER_BUCKETS))
            reference = source_profiles.entity_profile(snapshot, kind, tag)
            if reference:
                item, = reference
                expected = ([id_reference[tag], item["clan_name"], item["badge_url"],
                             item["clan_level"], item["has_published_wars"]] if kind == "clan"
                            else [id_reference[tag], item["player_name"], item["town_hall_level"]])
                large_ids += int(int(expected[0]) > 2**53)
            else:
                expected = None
            equal(actual, expected, (kind, tag))
            out.append({"dataset": f"{kind}_header", "tag": tag, **timing})
            statement = source_profiles.clan_record if kind == "clan" else source_profiles.player_record
            datasets = [(kind, statement)]
            if kind == "player":
                datasets.append(("player_attacks", source_profiles.player_attack_history))
            for dataset, fn in datasets:
                all_rows = json_records(fn(snapshot, tag, None, None))
                first = next((record for record in all_rows if record["month"]), None)
                selections = [(None, None), ("2099-01-01", "normal")]
                if first:
                    selections.append((first["month"][:7] + "-01", first["war_type"]))
                for month, mode in selections:
                    actual, timing = measure(root, sizes, lambda reader: profiles.history(
                        reader, manifest, dataset, tag, month, mode))
                    expected = all_rows if not month else json_records(fn(snapshot, tag, month, mode))
                    equal(actual, expected, (dataset, tag, month, mode))
                    out.append({"dataset": dataset, "tag": tag, "month": month,
                                "mode": mode, "rows": len(actual), **timing})
    assert large_ids >= 2
    return {"cases": out, "large_ids": large_ids}


def check_player_denominators(con, actual, month, mode, attack, defense, division, metric):
    if not actual:
        return
    checks = con.execute("""
        select p.player_tag, count(*), sum(a.stars), count_if(a.stars = 3),
               count(a.destruction_pct), sum(a.destruction_pct)
        from fct_war_attacks a join dim_player p on p.id_player = a.id_attacker
        left join dim_cwl_group g using (id_group) left join dim_division d using (id_division)
        where a.month_start_date = ?::date and a.war_type = ?
          and a.attacker_th = ? and a.defender_th = ?
          and (? is null or d.division_id = ?) and a.stars is not null
          and (? <> 'destruction' or a.destruction_pct is not null)
          and p.player_tag in (select unnest(?::varchar[]))
        group by 1
    """, [month, mode, attack, defense, division, division, metric, [r["tag"] for r in actual]])
    counts = {row[0]: row[1:] for row in checks.fetchall()}
    for row in actual:
        expected = counts[row["tag"]]
        equal(tuple(row[field] for field in ("sample", "stars_sum", "triple_count", "destruction_count")),
              expected[:4], ("player denominators", row["tag"]))
        assert row["destruction_sum"] == expected[4] or math.isclose(
            row["destruction_sum"], expected[4], rel_tol=1e-12
        )


def check_clan_denominators(con, actual, month, division):
    if not actual:
        return
    checks = con.execute("""
        select c.clan_tag, count_if(f.result = 'win'),
               count_if(f.result in ('win', 'lose', 'tie')),
               count_if(f.attacks_available > 0 and f.attacks_used is not null),
               sum(f.attacks_used) filter (where f.attacks_available > 0),
               sum(f.attacks_available) filter (where f.attacks_available > 0 and f.attacks_used is not null)
        from fct_war_results f join dim_clan c using (id_clan)
        join dim_cwl_group g using (id_group) join dim_division d using (id_division)
        where f.war_type = 'cwl' and f.month_start_date = ?::date and d.division_id = ?
          and c.clan_tag in (select unnest(?::varchar[]))
        group by 1
    """, [month, division, [r["clan_tag"] for r in actual]])
    counts = {row[0]: row[1:] for row in checks.fetchall()}
    for row in actual:
        equal(tuple(row[field] for field in ("wins", "wars_with_result", "wars_with_attacks", "used", "available")),
              counts[row["clan_tag"]], ("clan denominators", row["clan_tag"]))


def compare_rank(actual, expected, case):
    rows = json_records(expected)
    selection = [{field: row[field] for field in expected.columns} for row in actual]
    equal(selection, rows, case)


def ranking_cases(snapshot, root, sizes):
    output = []
    tie_rows = null_metrics = selectors = 0
    with connection(snapshot) as con:
        divisions = con.execute("""
            select strftime(a.month_start_date, '%Y-%m-%d'), d.division_id, count(*)
            from fct_war_attacks a join dim_cwl_group g using (id_group)
            join dim_division d using (id_division)
            where a.war_type = 'cwl' and a.month_start_date is not null
            group by 1, 2 order by 3 desc, 1, 2
        """).fetchall()
        top = divisions[0]
        other = next(row for row in divisions if row[0] != top[0] and row[1] != top[1])
        normal = con.execute("""
            select strftime(month_start_date, '%Y-%m-%d') from fct_war_attacks
            where war_type = 'normal' and month_start_date is not null
            group by 1 order by count(*) desc, 1 limit 1
        """).fetchone()[0]
        for month, mode, div in [
            (top[0], "cwl", None), (top[0], "cwl", top[1]),
            (other[0], "cwl", other[1]), (normal, "normal", None),
        ]:
            for metric in rankings.PLAYER_METRICS:
                baseline = analysis.matchup_levels(snapshot, month, mode, div, 5, metric)
                for minimum in (5, 7, 17, 100):
                    options, option_cost = measure(root, sizes, lambda reader: rankings.matchups(
                        reader, month, mode, div, minimum, metric))
                    equal(options, analysis.matchup_levels(snapshot, month, mode, div, minimum, metric),
                          ("matchups", month, mode, div, minimum, metric))
                    selectors += 1
                    pair = (options or baseline or [(18, 18)])[0]
                    pairs = [pair]
                    if minimum == 5 and len(options) > 1:
                        pairs.append(options[-1])
                    for attack, defense in pairs:
                        start = perf_counter()
                        expected = analysis.ranked_players(snapshot, month, mode, attack, defense,
                                                           div, minimum, metric)
                        reference_ms = round((perf_counter() - start) * 1000, 3)
                        actual, cost = measure(root, sizes, lambda reader: list(rankings.lookup(
                            reader, "player", month, div, minimum, metric, mode, attack, defense)))
                        case = {"kind": "player", "month": month, "mode": mode, "division": div,
                                "minimum": minimum, "metric": metric, "th": [attack, defense]}
                        compare_rank(actual, expected, case)
                        check_player_denominators(con, actual, month, mode, attack, defense, div, metric)
                        tie_rows += len(actual) - len({row["position"] for row in actual})
                        null_metrics += sum(row["destruction"] is None for row in actual)
                        output.append({**case, **cost, "rows": len(actual), "selector": option_cost,
                                       "reference_ms": reference_ms})
        for month, division, _ in (top, other):
            for metric in rankings.CLAN_METRICS:
                for minimum in (5, 7, 17, 100):
                    expected = analysis.ranked_clans(snapshot, month, division, minimum, metric)
                    actual, cost = measure(root, sizes, lambda reader: list(rankings.lookup(
                        reader, "clan", month, division, minimum, metric)))
                    case = {"kind": "clan", "month": month, "division": division,
                            "minimum": minimum, "metric": metric}
                    compare_rank(actual, expected, case)
                    check_clan_denominators(con, actual, month, division)
                    tie_rows += len(actual) - len({row["position"] for row in actual})
                    output.append({**case, **cost, "rows": len(actual)})
    assert tie_rows > 0 and any(case["rows"] == 0 for case in output)
    return {"cases": output, "tie_rows": tie_rows, "null_destruction": null_metrics,
            "selector_cases": selectors}


def fixture():
    """Cover missing/zero values and a tie at the limit even if Gold is fully measured."""
    with tempfile.TemporaryDirectory(prefix="clan-parity-") as work, duckdb.connect() as con:
        root = Path(work)
        con.execute("""
            create table dim_player as
              select 9007199254740993::decimal(20,0) + i as id_player,
                     '#' || lpad(i::varchar, 3, '0') as player_tag, null::varchar as player_name
              from range(110) t(i);
            create table dim_cwl_group as select 1 as id_group, 1 as id_division;
            create table dim_division as select 1 as id_division, 'example' as division_id;
            create table fct_war_attacks as
              select id_player as id_attacker, date '2026-01-01' as month_start_date, 'cwl' as war_type,
                     18 as attacker_th, 18 as defender_th, 1 as id_group,
                     case when player_tag = '#109' then 0 else 3 end as stars,
                     case when player_tag = '#000' then null when player_tag = '#109' then 0.0 else 100.0 end
                       as destruction_pct
              from dim_player cross join range(9) t(attack)
              where attack <= case when player_tag = '#000' then 8 else 4 end;
            create table dim_clan as
              select 9007199254740993::decimal(20,0) as id_clan, '#C' as clan_tag,
                     'example' as clan_name, null::varchar as badge_url;
            create table fct_war_results as
              select id_clan, 'cwl' as war_type, date '2026-01-01' as month_start_date,
                     1 as id_group, 'lose' as result, null::integer as attacks_used,
                     15 as attacks_available
              from dim_clan cross join range(5);
        """)
        # Add an unscored row that would otherwise change the min-9 eligibility.
        con.execute("insert into fct_war_attacks select * replace (null as stars) from fct_war_attacks limit 1")
        tables = {}
        for table, in con.execute("show tables").fetchall():
            con.table(table).write_parquet(str(root / f"{table}.parquet"))
            tables[table] = {"file": f"{table}.parquet"}
        (root / "manifest.json").write_bytes(encode({"tables": tables}))
        writer = Writer(root / "assets")
        rankings.build(writer, con)
        tested = 0
        for metric in rankings.PLAYER_METRICS:
            for minimum in (5, 6, 9):
                args = ("2026-01-01", "cwl", 18, 18, "example", minimum, metric)
                expected = analysis.ranked_players(root, *args)
                actual = list(rankings.lookup(Reader(writer.root, writer.files), "player",
                                              args[0], args[4], minimum, metric, *args[1:4]))
                compare_rank(actual, expected, ("synthetic", metric, minimum))
                if metric == "destruction" and minimum == 5:
                    assert len(actual) == 100 and {row["position"] for row in actual} == {1}
                if metric == "triples" and minimum == 9:
                    assert actual[0]["destruction"] is None and actual[0]["destruction_count"] == 0
                tested += 1
        for metric in rankings.CLAN_METRICS:
            expected = analysis.ranked_clans(root, "2026-01-01", "example", 5, metric)
            actual = list(rankings.lookup(Reader(writer.root, writer.files), "clan",
                                          "2026-01-01", "example", 5, metric))
            compare_rank(actual, expected, ("synthetic", metric))
            if metric == "wins":
                assert actual[0]["win_rate"] == 0 and actual[0]["usage"] is None
            tested += 1
        return tested


def validate(snapshot, package, report):
    manifest = verify(package)
    gold = json.loads((snapshot / "manifest.json").read_bytes())
    equal(manifest["snapshot_id"], gold["snapshot_id"], "pinned snapshot")
    public_audit(package)
    sizes = json.loads((package / "inventory.json").read_bytes())
    expected = json.loads(encode(aggregates(snapshot)))
    reader = Reader(package, sizes)
    equal(reader.get("global.json"), expected.pop("global"), "global")
    equal(reader.get("coverage.json"), expected, "coverage")
    out = {"snapshot_id": manifest["snapshot_id"], "aggregates": 6,
           "search": search_cases(snapshot, package, sizes, manifest),
           "profiles": profile_cases(snapshot, package, sizes, manifest),
           "rankings": ranking_cases(snapshot, package, sizes), "synthetic_rankings": fixture()}
    report.write_bytes(encode(out))
    for key in ("grams", "scan"):
        searches = [case[key] for case in out["search"]]
        print(key, "cases", len(searches), "median gzip", statistics.median(x["gzip_bytes"] for x in searches),
              "max gzip", max(x["gzip_bytes"] for x in searches))
    print("Profiles", len(out["profiles"]["cases"]), "Rankings", len(out["rankings"]["cases"]),
          "selectors", out["rankings"]["selector_cases"], "tied rows", out["rankings"]["tie_rows"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--snapshot-id", required=True)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    validate(args.root / args.snapshot_id, args.out / args.snapshot_id, args.out / "parity.json")
