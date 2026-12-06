"""Cohorts, league summaries and normal-war coverage from Gold."""

from app.services.database import query


MIN_RANKED_ATTACKS = 5
MIN_PEER_ATTACKS = 30


def seasons(snapshot, war_type):
    return [row["season"] for row in query(snapshot, """
        select distinct strftime(month_start_date, '%Y-%m') as season
        from fct_war_results
        where month_start_date is not null and war_type = ?
        order by season desc
    """, [war_type]).to_pylist()]


def attack_seasons(snapshot, war_type):
    return query(snapshot, """
        select strftime(month_start_date, '%Y-%m') as season, sum(scored_attacks)::bigint as sample
        from town_hall_matchups
        where month_start_date is not null and war_type = ? and scored_attacks > 0
        group by season
        order by season desc
    """, [war_type]).to_pylist()


def divisions(snapshot, month, attacks=False):
    source = "fct_war_attacks" if attacks else "fct_war_results"
    return query(snapshot, f"""
        select distinct d.division_id, d.division_name
        from {source} f
        join dim_cwl_group g using (id_group)
        join dim_division d using (id_division)
        where f.war_type = 'cwl' and f.month_start_date = cast(? as date)
              and d.division_id is not null and d.division_name is not null
        order by try_cast(d.division_id as bigint), d.division_name
    """, [month]).to_pylist()


def clan_cwl_seasons(snapshot, tag, month):
    return query(snapshot, """
        with divisions_by_clan as (
            select r.month_start_date, d.division_id, d.division_name, r.id_clan,
                   sum(r.wars_played)::bigint as wars,
                   sum(r.wars_with_result)::bigint as with_result, sum(r.wins)::bigint as wins,
                   100 * sum(r.attacks_used) / nullif(sum(r.attacks_available), 0) as usage
            from cwl_round_performance r
            join dim_cwl_group g using (id_group)
            left join dim_division d using (id_division)
            where (? is null or r.month_start_date = cast(? as date))
            group by all
        ), cohort as (
            select month_start_date, division_id, count(*) as clans,
                   sum(with_result)::bigint as with_result, sum(wins)::bigint as wins
            from divisions_by_clan
            where with_result > 0 and division_id is not null
            group by all
        )
        select strftime(r.month_start_date, '%Y-%m') as season, r.division_name, r.division_id,
               r.wars, r.with_result, 100 * r.wins / nullif(r.with_result, 0) as win_rate, r.usage,
               coalesce(p.clans, 0) - case when p.clans is not null and r.with_result > 0 then 1 else 0 end as peer_clans,
               coalesce(p.with_result - r.with_result, 0) as peer_wars,
               case when r.with_result >= 5 and p.clans >= 4
                          and p.with_result - r.with_result >= 30
                    then 100 * (p.wins - r.wins) / nullif(p.with_result - r.with_result, 0)
               end as peer_win_rate
        from divisions_by_clan r
        join dim_clan c using (id_clan)
        left join cohort p using (month_start_date, division_id)
        where c.clan_tag = ?
        order by season desc, division_name
    """, [month, month, tag]).to_pandas()


def peer_triples(snapshot, tag, month, war_type):
    """Weight peer triple rates by the player's actual matched attack mix."""
    return query(snapshot, """
        with relevant as (
            select a.month_start_date, a.war_type, g.id_division,
                   a.attacker_th, a.defender_th, a.id_attacker, a.stars
            from fct_war_attacks a
            left join dim_cwl_group g using (id_group)
            where a.stars is not null and a.attacker_th is not null and a.defender_th is not null
                  and (? is null or a.month_start_date = cast(? as date))
                  and (? is null or a.war_type = ?)
        ), own as (
            select a.month_start_date, a.war_type, a.id_division, a.attacker_th, a.defender_th,
                   count(*) as attacks, count_if(a.stars = 3) as triples
            from relevant a
            join dim_player p on p.id_player = a.id_attacker
            where p.player_tag = ?
            group by all
        ), peers as (
            select o.month_start_date, o.war_type, o.id_division, o.attacker_th, o.defender_th,
                   count(*) as attacks, count_if(a.stars = 3) as triples
            from own o
            join relevant a on a.month_start_date = o.month_start_date and a.war_type = o.war_type
                 and a.attacker_th = o.attacker_th and a.defender_th = o.defender_th
                 and a.id_division is not distinct from o.id_division
            join dim_player p on p.id_player = a.id_attacker
            where p.player_tag <> ?
            group by all
            having count(*) >= ? and count(distinct a.id_attacker) >= 3
        )
        select o.war_type, sum(o.attacks)::bigint as total,
               coalesce(sum(o.attacks) filter (where p.attacks is not null), 0)::bigint as matched,
               coalesce(sum(p.attacks), 0)::bigint as peers,
               (sum(o.triples) filter (where p.attacks is not null))::bigint as own_triples,
               sum(o.attacks * (p.triples / p.attacks)) as peer_triples
        from own o
        left join peers p on p.month_start_date = o.month_start_date and p.war_type = o.war_type
             and p.attacker_th = o.attacker_th and p.defender_th = o.defender_th
             and p.id_division is not distinct from o.id_division
        group by o.war_type
        order by o.war_type
    """, [month, month, war_type, war_type, tag, tag, MIN_PEER_ATTACKS]).to_pylist()


def league_rounds(snapshot, month, division):
    return query(snapshot, """
        select r.round_number,
               sum(r.scored_attacks)::bigint as sample,
               sum(r.attacks_available)::bigint as available,
               sum(r.attacks_used)::bigint as used,
               sum(r.attack_stars) / nullif(sum(r.scored_attacks), 0) as avg_stars,
               100 * sum(r.triples) / nullif(sum(r.scored_attacks), 0) as triples,
               100 * sum(r.attacks_used) / nullif(sum(r.attacks_available), 0) as usage
        from cwl_round_performance r
        join dim_cwl_group g using (id_group)
        left join dim_division d using (id_division)
        where r.month_start_date = cast(? as date)
              and (? is null or d.division_id = ?)
              and r.round_number is not null
        group by all
        order by r.round_number
    """, [month, division, division]).to_pandas()


def league_division_coverage(snapshot, month):
    return query(snapshot, """
        select d.division_name, count(distinct w.id_cwl_war) as wars,
               count(distinct w.id_group) as groups
        from fct_war_results w
        join dim_cwl_group g using (id_group)
        left join dim_division d using (id_division)
        where w.war_type = 'cwl' and w.month_start_date = cast(? as date)
        group by d.division_id, d.division_name
        order by wars desc, d.division_id
    """, [month]).to_pandas()


def league_groups(snapshot, month, division, clan_tag=None):
    return query(snapshot, """
        with wars as (
            select f.id_group, f.month_start_date, f.id_cwl_war, f.id_clan, f.id_opponent_clan,
                   f.round_number, d.division_name
            from fct_war_results f
            join dim_cwl_group g using (id_group)
            left join dim_division d using (id_division)
            where f.war_type = 'cwl' and (? is null or f.month_start_date = cast(? as date))
                  and (? is null or d.division_id = ?)
        ), participants as (
            select id_group, month_start_date, id_clan from wars
            union
            select id_group, month_start_date, id_opponent_clan as id_clan from wars
        ), groups as (
            select id_group, month_start_date, division_name, count(distinct id_cwl_war) as wars,
                   list(distinct round_number order by round_number)
                       filter (where round_number is not null) as rounds
            from wars group by all
        )
        select groups.id_group::varchar as group_key, groups.wars, groups.division_name, groups.rounds,
               count(p.id_clan) as clans,
               strftime(groups.month_start_date, '%Y-%m-%d') as month,
               list(coalesce(c.clan_name, c.clan_tag) order by lower(c.clan_name), c.clan_tag)
                   filter (where c.clan_tag is not null) as names
        from groups left join participants p using (id_group, month_start_date)
        left join dim_clan c on p.id_clan = c.id_clan
        group by groups.id_group, groups.month_start_date, groups.wars, groups.division_name, groups.rounds
        having (? is null or count(*) filter (where c.clan_tag = ?) > 0)
        order by month desc, groups.id_group
    """, [month, month, division, division, clan_tag, clan_tag]).to_pylist()


def league_summary(snapshot, month, division):
    return query(snapshot, """
        with observed as (
            select f.id_cwl_war, f.id_clan, f.id_opponent_clan
            from fct_war_results f
            join dim_cwl_group g using (id_group)
            left join dim_division d using (id_division)
            where f.war_type = 'cwl' and f.month_start_date = cast(? as date)
                  and (? is null or d.division_id = ?)
        ), participants as (
            select id_clan from observed
            union
            select id_opponent_clan as id_clan from observed
        )
        select count(distinct id_cwl_war) as wars, count(*) as participations,
               (select count(id_clan) from participants) as clans
        from observed
    """, [month, division, division]).to_pylist()[0]


def group_clans(snapshot, month, group_key):
    return query(snapshot, """
        with observations as (
            select id_clan, id_opponent_clan, id_cwl_war
            from fct_war_results
            where war_type = 'cwl' and month_start_date = cast(? as date)
                  and id_group = cast(? as decimal(20,0))
        ), participants as (
            select id_clan, id_cwl_war from observations
            union
            select id_opponent_clan, id_cwl_war from observations
        )
        select c.badge_url, c.clan_name, c.clan_tag, count(distinct p.id_cwl_war) as wars
        from participants p join dim_clan c using (id_clan)
        group by all
        order by c.clan_name nulls last, c.clan_tag
    """, [month, group_key]).to_pandas()


def normal_war_coverage(snapshot, month):
    return query(snapshot, """
        with wars as (
            select id_normal_war, strftime(min(month_start_date), '%Y-%m') as season
            from fct_war_results
            where war_type = 'normal' and id_normal_war is not null
                  and (? is null or month_start_date = cast(? as date))
            group by id_normal_war
        ), attack_detail as (
            select distinct id_normal_war from fct_war_attacks where war_type = 'normal'
        ), player_detail as (
            select distinct id_normal_war from fct_war_player_participation where war_type = 'normal'
        )
        select season, count(*) as wars,
               count(a.id_normal_war) as with_attacks,
               count(p.id_normal_war) as with_players,
               count_if(a.id_normal_war is null and p.id_normal_war is null)::bigint as collective_only
        from wars w
        left join attack_detail a using (id_normal_war)
        left join player_detail p using (id_normal_war)
        group by season
        order by season
    """, [month, month]).to_pandas()


def ranked_players(snapshot, month, war_type, attacker_th, defender_th, division, minimum, metric):
    order_metric = {"triples": "triples", "avg_stars": "avg_stars", "destruction": "destruction"}[metric]
    return query(snapshot, f"""
        with scoring as (
            select a.id_attacker, count(*) as sample,
                   round(avg(a.stars), 2) as avg_stars,
                   count_if(a.stars = 3)::bigint as triple_count,
                   round(100 * avg((a.stars = 3)::integer), 2) as triples,
                   round(avg(a.destruction_pct), 2) as destruction
            from fct_war_attacks a
            left join dim_cwl_group g using (id_group)
            left join dim_division d using (id_division)
            where a.month_start_date = cast(? as date) and a.war_type = ?
                  and a.attacker_th = ? and a.defender_th = ?
                  and (? is null or d.division_id = ?) and a.stars is not null
                  and (? <> 'destruction' or a.destruction_pct is not null)
            group by a.id_attacker
            having count(*) >= ?
        ), ranked as (
            select *, rank() over (order by {order_metric} desc) as position
            from scoring
        )
        select position, coalesce(p.player_name, p.player_tag) as player, p.player_tag as tag,
               sample, avg_stars, triples, destruction, triple_count
        from ranked s join dim_player p on p.id_player = s.id_attacker
        order by position, sample desc, tag
        limit 100
    """, [month, war_type, attacker_th, defender_th, division, division, metric, minimum]).to_pandas()


def ranked_clans(snapshot, month, division, minimum, metric):
    order_metric = {"wins": "win_rate", "usage": "usage"}[metric]
    sample_col = {"wins": "wars_with_result", "usage": "wars_with_attacks"}[metric]
    return query(snapshot, f"""
        with observed as (
            select f.id_clan,
                   count_if(f.result in ('win', 'lose', 'tie'))::bigint as wars_with_result,
                   count_if(f.attacks_available > 0 and f.attacks_used is not null)::bigint as wars_with_attacks,
                   round(100 * count_if(f.result = 'win') /
                       nullif(count_if(f.result in ('win', 'lose', 'tie')), 0), 2) as win_rate,
                   round(100 * sum(f.attacks_used) filter (where f.attacks_available > 0) /
                       nullif(sum(f.attacks_available) filter (where f.attacks_available > 0 and f.attacks_used is not null), 0), 2) as usage
            from fct_war_results f
            join dim_cwl_group g using (id_group)
            join dim_division d using (id_division)
            where f.war_type = 'cwl' and f.month_start_date = cast(? as date) and d.division_id = ?
            group by f.id_clan
        ), ranked as (
            select *, {sample_col} as sample, rank() over (order by {order_metric} desc) as position
            from observed
            where {sample_col} >= ?
        )
        select position, c.badge_url, c.clan_name, c.clan_tag, sample, win_rate, usage
        from ranked r join dim_clan c using (id_clan)
        order by position, sample desc, c.clan_tag
        limit 100
    """, [month, division, minimum]).to_pandas()


def matchup_levels(snapshot, month, war_type, division, minimum, metric):
    return [(row["attacker_th"], row["defender_th"]) for row in query(snapshot, """
        with per_player as (
            select a.attacker_th, a.defender_th, a.id_attacker, count(*) as sample
            from fct_war_attacks a
            left join dim_cwl_group g using (id_group)
            left join dim_division d using (id_division)
            where a.month_start_date = cast(? as date) and a.war_type = ?
                  and (? is null or d.division_id = ?)
                  and a.attacker_th is not null and a.defender_th is not null and a.stars is not null
                  and (? <> 'destruction' or a.destruction_pct is not null)
            group by all
            having count(*) >= ?
        )
        select attacker_th, defender_th
        from per_player
        group by all
        order by count(*) desc, sum(sample) desc, attacker_th desc, defender_th desc
    """, [month, war_type, division, division, metric, minimum]).to_pylist()]
