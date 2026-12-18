"""Publish the additive public-view contract from a pinned, verified Gold snapshot."""

import argparse
import os
import shutil
import tempfile
from itertools import groupby
from pathlib import Path
from time import perf_counter

from app.queries import analysis, profiles
from app.services.database import connection

from .benchmark import json_records
from .contract import encode, pinned_snapshot
from .equivalent import REFERENCE
from .optimize import Blobs, load
from .publish import public_audit


def keyed(con, sql):
    """First column is the entity key; preserve the remaining named projections."""
    cursor = con.execute(sql)
    names = [col[0] for col in cursor.description][1:]
    batches = iter(lambda: cursor.fetchmany(20_000), [])
    for key, rows in groupby((row for batch in batches for row in batch), key=lambda row: row[0]):
        yield key, [dict(zip(names, row[1:])) for row in rows]


ATTACKS = """
    select e.{kind}_tag, strftime(a.month_start_date, '%Y-%m') as month, a.war_type,
           a.attacker_th, a.defender_th, a.stars, count(*) as attacks,
           sum(a.destruction_pct) as destruction_sum, count(a.destruction_pct) as attacks_with_destruction
    from fct_war_attacks a join dim_{kind} e on e.id_{kind} = a.{key}
    where e.{kind}_tag is not null
    group by all order by 1, 2, 3, 4, 5, 6
"""

DEFENSE = """
    select p.player_tag, strftime(a.month_start_date, '%Y-%m') as month, a.war_type, a.attacker_th,
           count(*) as attacks, count(a.stars) as scored, sum(a.stars)::bigint as stars_sum,
           count_if(a.stars = 3)::bigint as triples,
           count(a.destruction_pct) as measured, sum(a.destruction_pct) as destruction_sum
    from fct_war_attacks a join dim_player p on a.id_defender = p.id_player
    where p.player_tag is not null and a.attacker_th is not null
    group by all order by 1, 2, 3, 4
"""

ROSTER = """
    select c.clan_tag, strftime(w.month_start_date, '%Y-%m') as month, w.war_type,
           p.player_tag as tag, coalesce(p.player_name, p.player_tag) as player, p.town_hall_level as observed_th,
           count(*)::bigint as participations,
           sum(w.attacks_used)::bigint as attacks_used, sum(w.attacks_available)::bigint as attacks_available,
           sum(w.attacks_used) filter (where w.attacks_available is not null)::bigint as eligible_used,
           sum(w.attacks_available) filter (where w.attacks_used is not null)::bigint as eligible_available,
           sum(w.scored_attacks)::bigint as sample, sum(w.attack_stars)::bigint as stars,
           sum(w.triples)::bigint as triples,
           sum(w.destruction_sum) as destruction_sum, sum(w.attacks_with_destruction)::bigint as measured
    from fct_war_player_participation w join dim_clan c using(id_clan) join dim_player p using(id_player)
    where c.clan_tag is not null group by all order by 1, 2, 3, 4
"""

NORMAL = """
    select c.clan_tag, strftime(w.month_start_date, '%Y-%m') as month, count(*) as wars,
           count_if(exists (
               select 1 from fct_war_attacks a where a.war_type='normal'
                 and a.id_normal_war=w.id_normal_war and a.id_attacker_clan=w.id_clan
           ))::bigint as with_attacks,
           count_if(exists (
               select 1 from fct_war_player_participation p where p.war_type='normal'
                 and p.id_normal_war=w.id_normal_war and p.id_clan=w.id_clan
           ))::bigint as with_players
    from fct_war_results w join dim_clan c using(id_clan)
    where w.war_type='normal' and c.clan_tag is not null group by all order by 1, 2
"""

# Each own row is one distinct attacker within the exact cohort. Subtract
# that row from its cohort total rather than joining every player to all peers.
# A missing month never joins (same equality rule as analysis.peer_triples).
PEERS = """
    with own as (
        select a.month_start_date, a.war_type, g.id_division, a.attacker_th, a.defender_th, a.id_attacker,
               count(*) as attacks, count_if(a.stars=3)::bigint as triples
        from fct_war_attacks a left join dim_cwl_group g using(id_group)
        where a.stars is not null and a.attacker_th is not null and a.defender_th is not null group by all
    ), stats as (
        select *, sum(attacks) over peer - attacks as peer_attacks,
                  sum(triples) over peer - triples as peer_triples,
                  count(*) over peer - 1 as peer_players
        from own window peer as (partition by month_start_date, war_type, id_division, attacker_th, defender_th)
    ), scored as (
        select *, month_start_date is not null and peer_attacks >= 30 and peer_players >= 3 as comparable
        from stats
    )
    select p.player_tag, strftime(a.month_start_date, '%Y-%m') as month, a.war_type,
           sum(a.attacks)::bigint as total,
           coalesce(sum(a.attacks) filter (where comparable),0)::bigint as matched,
           coalesce(sum(peer_attacks) filter (where comparable),0)::bigint as peers,
           sum(triples) filter (where comparable)::bigint as own_triples,
           sum(a.attacks * (peer_triples / nullif(peer_attacks,0))
               order by a.month_start_date, a.id_division nulls first, a.attacker_th, a.defender_th, a.id_attacker)
               filter (where comparable) as peer_triples
    from scored a join dim_player p on p.id_player=a.id_attacker
    where p.player_tag is not null group by 1,2,3 order by 1,2,3
"""

CWL_CLAN = """
    with own as (
        select r.month_start_date,d.division_id,d.division_name,r.id_clan,
               sum(r.wars_played)::bigint as wars, sum(r.wars_with_result)::bigint as with_result,
               sum(r.wins)::bigint as wins, sum(r.attacks_used) as used, sum(r.attacks_available) as available
        from cwl_round_performance r join dim_cwl_group g using(id_group)
        left join dim_division d using(id_division) group by all
    ), cohort as (
        select month_start_date,division_id,count(*) as clans,sum(with_result)::bigint as with_result,
               sum(wins)::bigint as wins
        from own where with_result > 0 and division_id is not null group by all
    )
    select c.clan_tag, strftime(r.month_start_date,'%Y-%m') as season,r.division_name,r.division_id,r.wars,
           r.with_result,r.wins,100*r.wins/nullif(r.with_result,0) as win_rate,
           100*r.used/nullif(r.available,0) as usage,cast(r.used as bigint) as used,
           cast(r.available as bigint) as available,
           coalesce(p.clans,0)-case when p.clans is not null and r.with_result>0 then 1 else 0 end as peer_clans,
           coalesce(p.with_result-r.with_result,0) as peer_wars,
           case when r.with_result>=5 and p.clans>=4 and p.with_result-r.with_result>=30
                then 100*(p.wins-r.wins)/nullif(p.with_result-r.with_result,0) end as peer_win_rate
    from own r join dim_clan c using(id_clan) left join cohort p using(month_start_date,division_id)
    where c.clan_tag is not null order by 1, season desc, division_name
"""

GROUPS = """
    with observations as (
        select month_start_date,id_group,id_clan,id_opponent_clan,id_cwl_war
        from fct_war_results where war_type='cwl' and id_group is not null and month_start_date is not null
    ), participants as (
        select month_start_date,id_group,id_clan,id_cwl_war from observations
        union
        select month_start_date,id_group,id_opponent_clan,id_cwl_war from observations
    )
    select cast(month_start_date as varchar)||'/'||cast(id_group as varchar) as scope,
           c.badge_url,c.clan_name,c.clan_tag,count(distinct p.id_cwl_war) as wars
    from participants p join dim_clan c using(id_clan)
    group by all order by 1,c.clan_name nulls last,c.clan_tag
"""

DATASETS = {
    "clan-attacks": (320, ATTACKS.format(kind="clan", key="id_attacker_clan")),
    "player-attacks": (320, ATTACKS.format(kind="player", key="id_attacker")),
    "player-defense": (320, DEFENSE),
    "roster": (192, ROSTER),
    "clan-normal": (192, NORMAL),
    "clan-cwl": (192, CWL_CLAN),
    "peers": (192, PEERS),
}

LEAGUE_LINEUPS = """
    select strftime(w.month_start_date, '%Y-%m'), d.division_id::varchar, d.division_name,
           w.town_hall_level, count(*),
           sum(w.attacks_used) filter (where w.attacks_available is not null)::bigint,
           sum(w.attacks_available) filter (where w.attacks_used is not null)::bigint,
           count(*) filter (where w.attacks_used is not null and w.attacks_available is not null)
    from fct_war_player_participation w
    join dim_cwl_group g using (id_group)
    join dim_division d on g.id_division = d.id_division
    where w.war_type = 'cwl' and w.month_start_date is not null
    group by all order by 1, 2, 4
"""

LEAGUE_ATTACKS = """
    select strftime(a.month_start_date, '%Y-%m'), d.division_id::varchar, d.division_name,
           a.attacker_th, a.defender_th, count(a.stars), count_if(a.stars = 3)::bigint,
           sum(a.stars)::bigint, count(a.destruction_pct),
           round(sum(a.destruction_pct::decimal(18, 8)), 8)::double
    from fct_war_attacks a
    join dim_cwl_group g using (id_group)
    join dim_division d on g.id_division = d.id_division
    where a.war_type = 'cwl' and a.month_start_date is not null
    group by all order by 1, 2, 4, 5
"""


def search_highlights(snapshot, blobs):
    """Cache terminal answers for frequently occurring corpus words, not arbitrary substrings."""
    with connection(snapshot) as con:
        terms = con.execute("""
            with names as (
                select clan_name as name from dim_clan c where exists (
                    select 1 from fct_war_results w where w.id_clan=c.id_clan
                )
                union all select player_name from dim_player
            )
            select word from names,
              unnest(regexp_extract_all(lower(name), '[a-z0-9]+')) as matches(word)
            where regexp_full_match(word, '[a-z]{4,16}')
            group by word order by count(*) desc, word limit 24
        """).fetchall()
    result = {}
    for (term,) in terms:
        hits = {}
        for kind in ("clan", "player"):
            hits[kind] = [list(row.values()) for row in profiles.search_entities(snapshot, kind, term)]
        result[term] = blobs.add(f"search/highlights/{term}", hits)
    return result


def build_views(snapshot, blobs, legacy=False, recovery=None):
    public = {}

    def single(name, value):
        public[name] = [blobs.add(f"views/{name}", value), 0]

    def index(name, values, n):
        public[name] = [blobs.hash_buckets(f"views/{name}", values, n), 1]

    def adaptive(name, values, target):
        public[name] = [blobs.adaptive(f"views/{name}", dict(values), target * 1024), 2]

    months = analysis.seasons(snapshot, "cwl")
    seasons = {}
    for month in months:
        date = month + "-01"
        divisions = analysis.divisions(snapshot, date)
        seasons[month] = {
            "summary": analysis.league_summary(snapshot, date, None),
            "coverage": json_records(analysis.league_division_coverage(snapshot, date)),
            "divisions": divisions,
            "rounds": {division: json_records(analysis.league_rounds(snapshot, date, division or None))
                       for division in ["", *(row["division_id"] for row in divisions)]},
        }
    index("leagues", seasons.items(), 16)
    single("league-months", months)
    single("examples", {kind: profiles.explorer_examples(snapshot, kind) for kind in ("clan", "player")})

    recovery_rows = list(recovery.get("rows", [])) if recovery else []
    tracking_rows = []
    try:
        with connection(snapshot) as con:
            tables = {row[0] for row in con.execute(
                "select table_name from information_schema.tables where table_schema = 'main'"
            ).fetchall()}
            if not recovery_rows and "clan_recovery_status" in tables:
                recovery_rows = con.execute("""
                    select clan_tag, recovery_status, months_from, months_to,
                           last_recovered_month, cast(updated_at as varchar)
                    from clan_recovery_status
                    order by clan_tag
                """).fetchall()
                recovery_rows = [
                    {"clan_tag": r[0], "recovery_status": r[1], "months_from": r[2],
                     "months_to": r[3], "last_recovered_month": r[4], "updated_at": r[5]}
                    for r in recovery_rows
                ]
            if "clan_tracking_status" in tables:
                tracking_rows = con.execute("""
                    select clan_tag, tracking_status
                    from clan_tracking_status
                    order by clan_tag
                """).fetchall()
    except Exception:
        pass

    if recovery_rows:
        index("clan-recovery", (
            (row["clan_tag"], {
                "status": row["recovery_status"],
                "months_from": row.get("months_from"),
                "months_to": row.get("months_to"),
                "last_recovered_month": row.get("last_recovered_month"),
                "updated_at": row.get("updated_at"),
            })
            for row in recovery_rows
            if row.get("clan_tag")
        ), 16)
        single("clan-recovery-note", {
            "lookback_months": (recovery or {}).get("lookback_months"),
            "note": (recovery or {}).get("note") or
                "Ventana reciente de recuperación automática. ClanReport muestra el histórico completo disponible.",
        })
    if tracking_rows:
        index("clan-tracking", ((r[0], {"status": r[1]}) for r in tracking_rows), 16)
    preview = None
    available = analysis.attack_seasons(snapshot, "cwl")
    if not legacy:
        single("ranking-seasons", {mode: {row["season"]: row["sample"] for row in rows}
                                   for mode, rows in (("cwl", available), ("normal", analysis.attack_seasons(snapshot, "normal")))})
    for season in available:
        date = season["season"] + "-01"
        matches = analysis.matchup_levels(snapshot, date, "cwl", None, analysis.MIN_RANKED_ATTACKS, "triples")
        if matches:
            attack, defense = matches[0]
            preview = {"month": date, "latest": available[0]["season"], "attack": attack, "defense": defense,
                       "rows": json_records(analysis.ranked_players(snapshot, date, "cwl", attack, defense,
                                                                    None, analysis.MIN_RANKED_ATTACKS, "triples").head(5))}
            break
    single("preview", preview)
    groups = {f"{row['month']}/{row['group_key']}": row
              for row in analysis.league_groups(snapshot, None, None)}
    by_clan = {}
    with connection(snapshot) as con:
        if not legacy:
            single("league-analytics", {
                "lineups": con.execute(LEAGUE_LINEUPS).fetchall(),
                "attacks": con.execute(LEAGUE_ATTACKS).fetchall(),
            })

        def group_values():
            for key, rows in keyed(con, GROUPS):
                group = groups.get(key)
                if group is None:
                    continue
                for row in rows:
                    if row["clan_tag"]:
                        by_clan.setdefault(row["clan_tag"], []).append(
                            {**{name: group[name] for name in ("month", "group_key", "division_name", "names", "wars", "rounds", "clans")},
                             **({"links": [[item["clan_name"], item["clan_tag"]]
                                           for item in rows if item["clan_tag"]][:2]} if not legacy else {})})
                yield key, {**group, "participants": rows}
        if legacy:
            index("groups", group_values(), 128)
            index("clan-groups", by_clan.items(), 128)
            for (name, (_, sql)), count in zip(DATASETS.items(), (192, 384, 256, 384, 32, 64, 192)):
                index(name, keyed(con, sql), count)
            return public
        adaptive("groups", group_values(), 160)
        adaptive("clan-groups", by_clan.items(), 160)
        for name, (target, sql) in {**DATASETS, "equivalent-attacks": (256, REFERENCE)}.items():
            fields = []

            def compact():
                for key, rows in keyed(con, sql):
                    if not fields:
                        fields.extend(rows[0])
                    yield key, [list(row.values()) for row in rows]

            adaptive(name, compact(), target)
            public[name].append(fields)
    return public


def extend(root, snapshot_id, source, target, retain_layout=None, legacy=False, recovery=None):
    start = perf_counter()
    snapshot, gold = pinned_snapshot(root, snapshot_id)
    report, manifest = load(source / "report.json"), load(source / "version.json")
    if report["catalog"] != gold["catalog"] or manifest["snapshot_id"] != snapshot_id:
        raise ValueError("Pinned Gold and base publication must match")
    if "public_views" in manifest or target.exists():
        raise ValueError("Require a fresh destination and an unextended base")
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent, prefix=".public-views-") as work:
        out = Path(work) / "output"
        blobs = Blobs(out)
        manifest["public_views"] = build_views(snapshot, blobs, legacy, recovery)
        if not legacy:
            manifest["search_highlights"] = search_highlights(snapshot, blobs)
        public_audit(out)
        origins = {key: source for key in report["files"]}
        if retain_layout:
            retained = load(retain_layout / "version.json")
            retained_report = load(retain_layout / "report.json")
            if gold["catalog"] != "dev_coc" or retained_report["catalog"] != "dev_coc" or retained["snapshot_id"] != snapshot_id:
                raise ValueError("Only a prior layout for the same DEV snapshot can be retained")
            manifest["retained_public_views"] = retained["public_views"]
            for route, key in retained_report["routes"].items():
                if route.startswith("views/"):
                    report["routes"][f"retained/{route}"] = key
                    report["files"][key] = retained_report["files"][key]
                    origins.setdefault(key, retain_layout)
        for key in report["files"]:
            destination = out / "blobs" / f"{key}.json"
            if not destination.exists():
                origin = origins[key] / "blobs" / destination.name
                try:
                    os.link(origin, destination)
                except OSError:
                    shutil.copyfile(origin, destination)
        extra = set(blobs.files) - set(report["files"])
        report["public_views"] = {
            "seconds": round(perf_counter() - start, 3), "new_blobs": len(extra),
            "raw": sum(blobs.files[key][0] for key in extra), "gzip": sum(blobs.files[key][1] for key in extra),
            "largest_gzip": max(blobs.files[key][1] for key in extra),
        }
        report["files"].update(blobs.files)
        report["routes"].update(blobs.routes)
        (out / "version.json").write_bytes(encode(manifest))
        (out / "report.json").write_bytes(encode(report))
        out.rename(target)
    return report["public_views"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--snapshot-id", required=True)
    parser.add_argument("--base", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--retain-layout", type=Path)
    parser.add_argument("--phase5-layout", action="store_true", help="Reproduce the previous public-view layout")
    parser.add_argument("--recovery", type=Path)
    args = parser.parse_args()
    recovery = load(args.recovery) if args.recovery else None
    print(extend(args.root, args.snapshot_id, args.base, args.out, args.retain_layout, args.phase5_layout, recovery))
