"""Consultas analíticas de la página principal."""

from app.services.database import query


def global_metrics(snapshot):

    return query(snapshot, """
        with wars as (

            select
                count(distinct id_cwl_war) as cwl_wars,
                count(distinct id_normal_war) as normal_wars
            from fct_war_results

        )

        select
            (select count(*) from dim_clan) as clans,
            (select count(*) from dim_player) as players,
            cwl_wars,
            normal_wars,
            cwl_wars + normal_wars as total_wars,
            (select count(*) from fct_war_attacks) as attacks
        from wars
    """).to_pylist()[0]


def monthly_wars(snapshot):

    return query(snapshot, """
        select
            strftime(month_start_date, '%Y-%m') as month,
            war_type,
            count(
                distinct coalesce(
                    id_cwl_war,
                    id_normal_war
                )
            ) as wars
        from fct_war_results
        group by
            month_start_date,
            war_type
        order by
            month_start_date,
            war_type
    """)


def attack_distribution(snapshot):

    return query(snapshot, """
        select
            strftime(month_start_date, '%Y-%m') as month,
            war_type,
            stars,
            count(*) as attacks
        from fct_war_attacks
        group by all
        order by month, war_type, stars
    """)


def monthly_attacks(snapshot):

    return query(snapshot, """
        select
            strftime(month_start_date, '%Y-%m') as month,
            war_type,
            count(*) as attacks,
            count(stars) as scored,
            sum(stars) as attack_stars,
            count_if(stars = 3) as triples,
            count(destruction_pct) as measured,
            sum(destruction_pct) as destruction
        from fct_war_attacks
        group by
            month_start_date,
            war_type
        order by
            month_start_date,
            war_type
    """)


def town_hall_counts(snapshot):
    return query(snapshot, """
        select strftime(month_start_date, '%Y-%m') as month, war_type,
               attacker_th, defender_th, sum(attacks)::bigint as attacks,
               sum(scored_attacks)::bigint as scored,
               sum(triples)::bigint as triples
        from town_hall_matchups
        where attacker_th is not null and defender_th is not null
        group by all
        order by month, war_type, attacker_th, defender_th
    """)
