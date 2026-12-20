"""Compact observed attack and defense cohorts for the static dashboard."""

STARS = range(4)

# One cohort row per participant. Subtract their own counts before computing
# the reference. Measured destruction has its own counts and peer eligibility.
# Weight each reference by the subject's eligible observations in that cohort.
REFERENCE = f"""
    with own as (
        select a.month_start_date, a.war_type, g.id_division, a.attacker_th, a.defender_th,
               subject.role, subject.player_id, count(*) as scored,
               {", ".join(f"count_if(a.stars = {i})::bigint as s{i}" for i in STARS)},
               count(a.destruction_pct) as measured,
               sum(a.destruction_pct::decimal(18, 8)) as damage
        from fct_war_attacks a
        left join dim_cwl_group g using (id_group)
        cross join lateral (values ('attack', a.id_attacker), ('defense', a.id_defender)) subject(role, player_id)
        where a.stars is not null and a.month_start_date is not null
          and a.attacker_th is not null and a.defender_th is not null and subject.player_id is not null
        group by all
    ), stats as (
        select *, sum(scored) over cohort - scored as peer_scored,
               count(*) over cohort - 1 as peer_players,
               {", ".join(f"sum(s{i}) over cohort - s{i} as p{i}" for i in STARS)},
               sum(measured) over cohort - measured as peer_measured,
               count_if(measured > 0) over cohort - (measured > 0)::int as measured_players,
               sum(coalesce(damage, 0)) over cohort - coalesce(damage, 0) as peer_damage
        from own
        window cohort as (partition by month_start_date, war_type, id_division, attacker_th, defender_th, role)
    ), eligible as (
        select *, peer_scored >= 30 and peer_players >= 3 as comparable,
               measured > 0 and peer_measured >= 30 and measured_players >= 3 as damage_comparable
        from stats
    )
    select p.player_tag, strftime(e.month_start_date, '%Y-%m') as month, e.war_type, e.role,
           case when e.role = 'attack' then e.defender_th else e.attacker_th end as opponent_th,
           sum(scored)::bigint as total,
           coalesce(sum(scored) filter (where comparable), 0)::bigint as matched,
           coalesce(sum(peer_scored) filter (where comparable), 0)::bigint as peers,
           {", ".join(f"sum(s{i}) filter (where comparable)::bigint as own_s{i}" for i in STARS)},
           {", ".join(f'''sum(scored * (p{i} / nullif(peer_scored, 0))
               order by id_division nulls first, attacker_th, defender_th)
               filter (where comparable) as peer_s{i}''' for i in STARS)},
           sum(measured)::bigint as measured_total,
           coalesce(sum(measured) filter (where damage_comparable), 0)::bigint as measured_matched,
           coalesce(sum(peer_measured) filter (where damage_comparable), 0)::bigint as measured_peers,
           sum(damage) filter (where damage_comparable)::double as own_damage,
           sum(measured * (peer_damage / nullif(peer_measured, 0))
               order by id_division nulls first, attacker_th, defender_th)
               filter (where damage_comparable) as reference_damage
    from eligible e join dim_player p on p.id_player = e.player_id
    where p.player_tag is not null
    group by 1, 2, 3, 4, 5 order by 1, 2, 3, 4, 5
"""
