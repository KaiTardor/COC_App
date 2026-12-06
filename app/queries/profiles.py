"""Consultas de búsqueda y perfiles sobre el snapshot."""

from app.services.database import query


ENTITIES = {
    "clan": ("dim_clan", "clan_tag", "clan_name"),
    "player": ("dim_player", "player_tag", "player_name"),
}


def explorer_examples(snapshot, kind):
    dimension, tag, name = ENTITIES[kind]
    source = {"clan": "fct_war_results", "player": "fct_war_player_participation"}[kind]
    return query(snapshot, f"""
        select d.{tag} as tag, coalesce(d.{name}, d.{tag}) as name, count(*) as wars
        from {source} f join {dimension} d using (id_{kind})
        where d.{tag} is not null
        group by all
        order by wars desc, tag
        limit 2
    """).to_pylist()


def search_entities(snapshot, kind, term, include_candidates=False):
    table, tag, name = ENTITIES[kind]
    source = {"clan": "fct_war_results", "player": "fct_war_player_participation"}[kind]
    visual_fields = {
        "clan": "badge_url, clan_level as level",
        "player": "null::varchar as badge_url, town_hall_level as level",
    }
    normalized_tag = "#" + term.lstrip("#").upper()
    published_only = """
        and exists (
            select 1 from fct_war_results w where w.id_clan = entity.id_clan
        )
    """ if kind == "clan" and not include_candidates else ""
    return query(snapshot, f"""
        with matches as (
            select id_{kind}, {tag} as tag, coalesce({name}, {tag}) as name, {visual_fields[kind]},
                   row_number() over (
                       order by ({tag} = ?) desc, (lower({name}) = lower(?)) desc,
                                lower({name}) nulls last, {tag}
                   ) as position
            from {table} entity
            where ({tag} = ? or (? and contains(lower({name}), lower(?))))
                  {published_only}
            order by position
            limit 15
        )
        select m.tag, m.name, m.badge_url, m.level, count(f.id_{kind}) as wars
        from matches m
        left join {source} f using (id_{kind})
        group by m.tag, m.name, m.badge_url, m.level, m.position
        order by m.position
    """, [normalized_tag, term, normalized_tag, not term.startswith("#"), term]).to_pylist()


def entity_profile(snapshot, kind, tag):
    table, tag_column, _ = ENTITIES[kind]
    columns = {
        "clan": """clan_tag, clan_name, clan_level, badge_url,
            exists (select 1 from fct_war_results w where w.id_clan = entity.id_clan) as has_published_wars""",
        # Gold selects the latest dated observation with a known level.
        "player": "player_tag, player_name, town_hall_level",
    }
    return query(snapshot, f"""
        select {columns[kind]}
        from {table} entity
        where {tag_column} = ?
    """, [tag]).to_pylist()


def history_months(snapshot, kind, tag, war_type=None):
    if kind == "clan":
        source = "fct_war_results join dim_clan using (id_clan)"
        tag_column = "clan_tag"
    else:
        source = "player_war_performance join dim_player using (id_player)"
        tag_column = "player_tag"
    return [row["month"] for row in query(snapshot, f"""
        select distinct strftime(month_start_date, '%Y-%m') as month
        from {source} where {tag_column} = ? and month_start_date is not null
          and (? is null or war_type = ?)
        order by month desc
    """, [tag, war_type, war_type]).to_pylist()]


def clan_record(snapshot, tag, month, war_type, include_attack_detail=False):
    attack_detail = """
        , case when w.war_type = 'normal' and w.result is not null then
            exists (select 1 from fct_war_attacks a
                    where a.war_type = 'normal' and a.id_normal_war = w.id_normal_war
                      and a.id_attacker_clan = w.id_clan)
        end as with_attack_detail
    """ if include_attack_detail else ""
    return query(snapshot, f"""
        select w.month_start_date as month, w.war_type, w.round_number,
               o.clan_name as opponent, o.clan_tag as opponent_tag, o.badge_url as opponent_badge,
               w.result, w.stars, w.destruction_pct, w.attacks_used, w.attacks_available
               {attack_detail}
        from fct_war_results w
        join dim_clan c on c.id_clan = w.id_clan
        left join dim_clan o on o.id_clan = w.id_opponent_clan
        where c.clan_tag = ? and (? is null or w.month_start_date = cast(? as date))
              and (? is null or w.war_type = ?)
        order by month desc, w.war_type, w.round_number desc, w.id_war_result
    """, [tag, month, month, war_type, war_type]).to_pandas()


def clan_players(snapshot, tag, month, war_type):
    return query(snapshot, """
        select coalesce(p.player_name, p.player_tag) as player, p.player_tag as tag,
               p.town_hall_level as observed_th,
               count(*) as wars,
               sum(w.scored_attacks)::bigint as sample, sum(w.attack_stars)::bigint as stars,
               sum(w.attack_stars) / nullif(sum(w.scored_attacks), 0) as avg_stars,
               100 * sum(w.triples) / nullif(sum(w.scored_attacks), 0) as triple_rate,
               sum(w.attacks_unused)::bigint as unused,
               count_if(w.scored_attacks > 0)::bigint as scored_wars,
               case when count_if(w.scored_attacks > 0) >= 3
                    then stddev_samp(w.attack_stars / nullif(w.scored_attacks, 0))
               end as variation,
               count(w.max_stars_conceded) as defended_wars,
               avg(w.max_stars_conceded) as defense
        from fct_war_player_participation w
        join dim_clan c on c.id_clan = w.id_clan
        join dim_player p on p.id_player = w.id_player
        where c.clan_tag = ? and (? is null or w.month_start_date = cast(? as date))
              and (? is null or w.war_type = ?)
        group by p.player_name, p.player_tag, p.town_hall_level
        order by sum(w.attack_stars) desc nulls last, sample desc, tag
        limit 100
    """, [tag, month, month, war_type, war_type]).to_pandas()


def clan_normal_coverage(snapshot, tag, month):
    return query(snapshot, """
        select count(*) as wars,
               count_if(exists (
                   select 1 from fct_war_attacks a
                   where a.war_type = 'normal' and a.id_normal_war = w.id_normal_war
                         and a.id_attacker_clan = w.id_clan
               ))::bigint as with_attacks,
               count_if(exists (
                   select 1 from fct_war_player_participation p
                   where p.war_type = 'normal' and p.id_normal_war = w.id_normal_war
                         and p.id_clan = w.id_clan
               ))::bigint as with_players
        from fct_war_results w
        join dim_clan c using (id_clan)
        where c.clan_tag = ? and w.war_type = 'normal'
              and (? is null or w.month_start_date = cast(? as date))
    """, [tag, month, month]).to_pylist()[0]


def player_record(snapshot, tag, month, war_type):
    return query(snapshot, """
        select w.month_start_date as month, w.war_type, w.round_number,
               c.clan_name as clan, c.clan_tag, c.badge_url as clan_badge, w.town_hall_level as th,
               w.attacks_available, w.attacks_used, w.attacks_unused, w.scored_attacks,
               w.attack_stars, w.attacks_with_destruction, w.destruction_sum, w.triples,
               w.recorded_defenses, w.max_stars_conceded, w.triples_conceded
        from fct_war_player_participation w
        join dim_player p on p.id_player = w.id_player
        left join dim_clan c on c.id_clan = w.id_clan
        where p.player_tag = ? and (? is null or w.month_start_date = cast(? as date))
              and (? is null or w.war_type = ?)
        order by month desc, w.war_type, w.round_number desc, w.id_participation
    """, [tag, month, month, war_type, war_type]).to_pandas()


def attack_breakdown(snapshot, kind, tag, month, war_type):
    """Aggregate before sending any rows to the interface."""
    table, tag_column, _ = ENTITIES[kind]
    join_column = {"clan": "id_attacker_clan", "player": "id_attacker"}
    return query(snapshot, f"""
        select a.attacker_th, a.defender_th, a.stars, a.war_type, count(*) as attacks,
               sum(a.destruction_pct) as destruction_sum,
               count(a.destruction_pct) as attacks_with_destruction
        from fct_war_attacks a
        join {table} e on e.id_{kind} = a.{join_column[kind]}
        where e.{tag_column} = ? and (? is null or a.month_start_date = cast(? as date))
              and (? is null or a.war_type = ?)
        group by all
        order by a.attacker_th, a.defender_th, a.stars, a.war_type
    """, [tag, month, month, war_type, war_type]).to_pandas()


def player_defense(snapshot, tag, month, war_type):
    return query(snapshot, """
        select a.attacker_th, count(*) as attacks, count(a.stars) as scored,
               avg(a.stars) as stars, count(a.destruction_pct) as measured,
               avg(a.destruction_pct) as destruction
        from fct_war_attacks a join dim_player p on a.id_defender = p.id_player
        where p.player_tag = ? and a.attacker_th is not null
              and (? is null or a.month_start_date = cast(? as date))
              and (? is null or a.war_type = ?)
        group by a.attacker_th
        order by a.attacker_th
    """, [tag, month, month, war_type, war_type]).to_pandas()


def player_attack_history(snapshot, tag, month, war_type):
    return query(snapshot, """
        select strftime(a.month_start_date, '%Y-%m') as month, a.war_type, a.attacker_th,
               a.defender_th, rival.player_name as rival, a.stars, a.destruction_pct
        from fct_war_attacks a
        join dim_player p on a.id_attacker = p.id_player
        left join dim_player rival on a.id_defender = rival.id_player
        where p.player_tag = ? and (? is null or a.month_start_date = cast(? as date))
              and (? is null or a.war_type = ?)
        order by a.month_start_date desc, a.id_war, a.attack_order, a.id_attack
        limit 250
    """, [tag, month, month, war_type, war_type]).to_pandas()
