"""Publish all candidates eligible for any supported minimum, before ranking."""

import gzip
from collections import defaultdict
from itertools import groupby

from app.queries.analysis import MIN_RANKED_ATTACKS

from .contract import distribution, encode


BUCKETS = 256
PLAYER_FIELDS = ("tag", "player", "sample", "avg_stars", "triples", "destruction",
                 "triple_count", "stars_sum", "destruction_sum", "destruction_count")
CLAN_FIELDS = ("clan_tag", "clan_name", "badge_url", "wars_with_result",
               "wars_with_attacks", "win_rate", "usage", "wins", "used", "available")
PLAYER_METRICS = {"triples": "triples", "avg_stars": "avg_stars", "destruction": "destruction"}
CLAN_METRICS = {"wins": ("win_rate", "wars_with_result"), "usage": ("usage", "wars_with_attacks")}


def key(*parts):
    return "/".join("" if part is None else str(part) for part in parts)


def player_candidates(con):
    # Two populations: destruction excludes unmeasured attacks from *all* its metrics.
    # Keep DuckDB's rounded values alongside sums to preserve ranking ties.
    return con.execute("""
        with observed as (
            select strftime(a.month_start_date, '%Y-%m-%d') as month, a.war_type,
                   d.division_id as division, a.attacker_th, a.defender_th,
                   id_attacker, stars, destruction_pct
            from fct_war_attacks a
            left join dim_cwl_group g using (id_group)
            left join dim_division d using (id_division)
            where a.stars is not null and a.month_start_date is not null
                  and a.attacker_th is not null and a.defender_th is not null
        ), scoped as (
            select * replace (null as division) from observed
            union all
            select * from observed where division is not null
        ), populations as (
            select *, false as measured from scoped
            union all
            select *, true as measured from scoped where destruction_pct is not null
        ), scoring as (
            select month, war_type, division, attacker_th, defender_th, measured, id_attacker,
                   count(*) as sample, round(avg(stars), 2) as avg_stars,
                   round(100 * avg((stars = 3)::integer), 2) as triples,
                   round(avg(destruction_pct), 2) as destruction,
                   count_if(stars = 3)::bigint as triple_count,
                   sum(stars)::bigint as stars_sum, sum(destruction_pct) as destruction_sum,
                   count(destruction_pct) as destruction_count
            from populations group by all having count(*) >= ?
        )
        select month, war_type, division, attacker_th, defender_th, measured,
               p.player_tag, coalesce(p.player_name, p.player_tag), sample, avg_stars,
               triples, destruction, triple_count, stars_sum, destruction_sum, destruction_count
        from scoring join dim_player p on p.id_player = scoring.id_attacker
        order by 1, 2, 3, 4, 5, 6, p.player_tag
    """, [MIN_RANKED_ATTACKS]).fetchall()


def clan_candidates(con):
    return con.execute("""
        with scoring as (
            select strftime(f.month_start_date, '%Y-%m-%d') as month, d.division_id,
                   id_clan, count_if(f.result in ('win', 'lose', 'tie'))::bigint as wins_sample,
                   count_if(f.attacks_available > 0 and f.attacks_used is not null)::bigint as usage_sample,
                   count_if(f.result = 'win')::bigint as wins,
                   sum(f.attacks_used) filter (where f.attacks_available > 0)::bigint as used,
                   sum(f.attacks_available) filter (where f.attacks_available > 0
                       and f.attacks_used is not null)::bigint as available
            from fct_war_results f
            join dim_cwl_group g using (id_group)
            join dim_division d using (id_division)
            where f.war_type = 'cwl' and f.month_start_date is not null
            group by all
        )
        select month, division_id, c.clan_tag, c.clan_name, c.badge_url, wins_sample, usage_sample,
               round(100 * wins / nullif(wins_sample, 0), 2),
               round(100 * used / nullif(available, 0), 2), wins, used, available
        from scoring join dim_clan c using (id_clan)
        where wins_sample >= ? or usage_sample >= ?
        order by 1, 2, c.clan_tag
    """, [MIN_RANKED_ATTACKS, MIN_RANKED_ATTACKS]).fetchall()


def groups(rows, width):
    for parts, cohort in groupby(rows, key=lambda row: row[:width]):
        yield key(*parts), [row[width:] for row in cohort]


def build(writer, con):
    player = dict(groups(player_candidates(con), 6))
    clan = dict(groups(clan_candidates(con), 2))
    selectors = defaultdict(dict)
    for cohort, rows in player.items():
        month, mode, division, attack, defense, measured = cohort.split("/")
        histogram = defaultdict(int)
        for row in rows:
            histogram[row[2]] += 1
        scope = key(month, mode, division, measured)
        selectors[scope][key(attack, defense)] = sorted(histogram.items())
    writer.buckets("ranking/selectors", selectors.items(), 32)
    writer.buckets("ranking/player", player.items(), BUCKETS)
    writer.buckets("ranking/clan", clan.items(), 64)

    formats = {}
    for label, to_value in [
        ("rows", lambda rows, fields: rows),
        ("objects", lambda rows, fields: [dict(zip(fields, row)) for row in rows]),
        ("columns", lambda rows, fields: dict(zip(fields, zip(*rows)))),
    ]:
        # Same logical cohorts, no change to physical packing between alternatives.
        payloads = [encode(to_value(rows, fields))
                    for cohorts, fields in [(player, PLAYER_FIELDS), (clan, CLAN_FIELDS)]
                    for rows in cohorts.values()]
        formats[label] = {
            "json": distribution([len(data) for data in payloads]),
            "gzip": distribution([len(gzip.compress(data, compresslevel=6, mtime=0)) for data in payloads]),
        }
    return {
        "player_cohorts": len(player), "clan_cohorts": len(clan),
        "player_candidates": sum(map(len, player.values())),
        "clan_candidates": sum(map(len, clan.values())),
        "player_cohort_rows": distribution(list(map(len, player.values()))),
        "clan_cohort_rows": distribution(list(map(len, clan.values()))),
        "formats": formats,
    }


def matchups(reader, month, war_type, division, minimum, metric):
    scope = key(month, war_type, division, metric == "destruction")
    histograms = reader.bucket("ranking/selectors", scope, 32, {})
    options = []
    for pair, histogram in histograms.items():
        players = sum(count for sample, count in histogram if sample >= minimum)
        attacks = sum(sample * count for sample, count in histogram if sample >= minimum)
        if players:
            attack, defense = map(int, pair.split("/"))
            options.append((players, attacks, attack, defense))
    return [(attack, defense) for _, _, attack, defense in sorted(options, reverse=True)]


def ranking_fields(kind, metric):
    if kind == "player":
        return PLAYER_FIELDS, PLAYER_METRICS[metric], "sample", "tag"
    value, sample = CLAN_METRICS[metric]
    return CLAN_FIELDS, value, sample, "clan_tag"


def ordered_candidates(candidates, fields, value, sample, tag):
    rows = (dict(zip(fields, row)) for row in candidates)
    return sorted(rows, key=lambda row: (
        row[value] is None, -(row[value] or 0), -row[sample], row[tag] or ""
    ))


def top_at_minimum(ordered, minimum, value, sample):
    previous, position = object(), 0
    eligible = (row for row in ordered if row[sample] >= minimum)
    for index, row in enumerate(eligible, start=1):
        if index > 100:
            break
        if previous != row[value]:
            position, previous = index, row[value]
        yield {**row, "position": position, "sample": row[sample]}


def lookup(reader, kind, month, division, minimum, metric, war_type="cwl", attack=None, defense=None):
    if not MIN_RANKED_ATTACKS <= minimum <= 100:
        raise ValueError("Minimum outside the supported UI range")
    if kind == "player":
        cohort = key(month, war_type, division, attack, defense, metric == "destruction")
        buckets = BUCKETS
    else:
        cohort = key(month, division)
        buckets = 64
    candidates = reader.bucket(f"ranking/{kind}", cohort, buckets, [])
    fields, value, sample, tag = ranking_fields(kind, metric)
    yield from top_at_minimum(ordered_candidates(candidates, fields, value, sample, tag),
                              minimum, value, sample)
