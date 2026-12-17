"""Produce a pinned set of expected responses from the existing DuckDB queries."""

import argparse
from pathlib import Path

from app.queries import analysis, overview, profiles
from app.services.database import connection

from .benchmark import json_records
from .contract import encode


TERMS = ["#20YYQLCY8", "#22QCLJQYV", "20YYQLCY8", "#NOTFOUND", "War", "Clash", "Dragon",
         "sajad", "king", "pro player", "clan", "an", "oo", "a", "⚡", "中文", "伊", "İ",
         "ος", "ÉLITE", "zzzzzz", "the\U0010ffff", "STYLE", "the", "aaa", "",
         "__proto__", "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"]


def oracle(snapshot):
    results = {"id": snapshot.name, "global": overview.global_metrics(snapshot),
               "search": {}, "profiles": {}, "rankings": []}
    for term in TERMS:
        results["search"][term] = {kind: profiles.search_entities(snapshot, kind, term)
                                   for kind in ("clan", "player")}
    with connection(snapshot) as con:
        for kind, known_tag in (("clan", "#22QCLJQYV"), ("player", "#20YYQLCY8")):
            fact = "fct_war_results" if kind == "clan" else "fct_war_player_participation"
            popular = con.execute(f"""
                select {kind}_tag from {fact} join dim_{kind} using (id_{kind})
                group by 1 order by count(*) desc, 1 limit 1
            """).fetchone()[0]
            row = con.execute(f"select {kind}_tag from dim_{kind} where {kind}_tag = ?", [known_tag]).fetchone()
            tag = row[0] if row else popular
            identifier = con.execute(f"""
                select cast(id_{kind} as varchar) from dim_{kind} where {kind}_tag = ?
            """, [tag]).fetchone()[0]
            record = profiles.clan_record if kind == "clan" else profiles.player_record
            results["profiles"][kind] = {"tag": tag, "id": identifier, "history": json_records(
                record(snapshot, tag, None, None)), "header": profiles.entity_profile(snapshot, kind, tag)[0]}
        observed = con.execute("""
            select strftime(month_start_date, '%Y-%m-%d'), d.division_id
            from fct_war_attacks a join dim_cwl_group g using (id_group)
            join dim_division d using (id_division)
            where war_type='cwl' and month_start_date is not null
            group by 1, 2 order by count(*) desc, 1, 2 limit 2
        """).fetchall()
    for month, division in observed:
        for metric in ("wins", "usage"):
            for minimum in (5, 7, 100):
                query = analysis.ranked_clans(snapshot, month, division, minimum, metric)
                results["rankings"].append({
                    "filter": dict(kind="clan", month=month, mode="cwl", division=division,
                                   metric=metric, minimum=minimum, pair=""),
                    "rows": json_records(query),
                })
        for scope in (division, ""):
            for metric in ("triples", "avg_stars", "destruction"):
                for minimum in (5, 8, 100):
                    options = analysis.matchup_levels(snapshot, month, "cwl", scope or None, minimum, metric)
                    attack, defense = options[0] if options else (18, 18)
                    query = analysis.ranked_players(snapshot, month, "cwl", attack, defense, scope or None,
                                                     minimum, metric)
                    results["rankings"].append({
                        "filter": dict(kind="player", month=month, mode="cwl", division=scope, metric=metric,
                                       minimum=minimum, pair=f"{attack}/{defense}"),
                        "pairs": [f"{a}/{d}" for a, d in options], "rows": json_records(query),
                    })
    for month in [entry["season"] + "-01" for entry in analysis.attack_seasons(snapshot, "normal")][:2]:
        for metric in ("triples", "destruction"):
            options = analysis.matchup_levels(snapshot, month, "normal", None, 5, metric)
            attack, defense = options[0] if options else (18, 18)
            query = analysis.ranked_players(snapshot, month, "normal", attack, defense, None, 5, metric)
            results["rankings"].append({
                "filter": dict(kind="player", month=month, mode="normal", division="",
                               metric=metric, minimum=5, pair=f"{attack}/{defense}"),
                "pairs": [f"{a}/{d}" for a, d in options], "rows": json_records(query),
            })
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    result = oracle(args.snapshot)
    args.out.write_bytes(encode(result))
    print(result["id"], len(result["search"]), len(result["rankings"]))
