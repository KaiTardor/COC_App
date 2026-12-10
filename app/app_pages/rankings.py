"""Published rankings for comparable cohorts, with shared positions."""

import streamlit as st

from app.filter_labels import division_label, preferred_season
from app.i18n import t
from app.queries.analysis import MIN_RANKED_ATTACKS, attack_seasons, divisions, matchup_levels, ranked_clans, ranked_players, seasons
from app.ui import (
    analysis_tabs, current_season_notice, heading, load, metrics, number, percent, profile_table, remember_filter,
    remembered_filter, season_filter, select_filter, selection_note, set_filter, snapshot_context,
)
from app.view_links import RANK_PARAMS, new_view_link, query_integer, share_button


PLAYER_METRICS = {"triples": "Tasa de triples", "avg_stars": "Estrellas por ataque", "destruction": "Destrucción media"}
CLAN_METRICS = {"wins": "Tasa de victorias", "usage": "Uso de ataques"}


def render_ranking(snapshot, war_type, share, *, use_link=False):
    panel = st.expander(t("Filtros"), expanded=True, type="compact")
    kind = "Jugadores"
    if war_type == "cwl":
        with panel:
            kind = select_filter("Comparar", ["Jugadores", "Clanes"], key="rank_type", width=160)
    is_player = kind == "Jugadores"
    key = f"rank_{war_type}_{kind}"
    if is_player:
        coverage = load(attack_seasons, snapshot, war_type)
        months = [row["season"] for row in coverage]
        preferred = preferred_season(months, well_sampled=[row["season"] for row in coverage if row["sample"] >= 100])
    else:
        months = load(seasons, snapshot, "cwl")
        preferred = preferred_season(months)
    if not months:
        share_button(share, "rankings", pestana=war_type, modalidad=war_type, tipo="jugadores" if is_player else "clanes")
        st.info(t("No hay observaciones suficientes para elegir temporada."))
        return

    definitions = PLAYER_METRICS if is_player else CLAN_METRICS
    if not use_link and st.session_state.get("rank_last_month") in months:
        preferred = st.session_state["rank_last_month"]
    with panel, st.container(horizontal=True, vertical_alignment="bottom", gap="small"):
        month = season_filter(months, f"{key}_month", historical=False, preferred=preferred)
        st.session_state["rank_last_month"] = month
        date = f"{month}-01"
        division = None
        if war_type == "cwl":
            names = {row["division_id"]: row["division_name"] for row in load(divisions, snapshot, date, is_player)}
            options = [None, *names] if is_player else list(names)
            division = select_filter("División", options, key=f"{key}_division", width=205,
                                     format_func=lambda value: division_label(names.get(value)), disabled=not options)
        metric = select_filter("Clasificar por", list(definitions), key=f"{key}_metric", format_func=definitions.get, width=205)
    current_season_notice(month)
    minimum_key = f"{key}_min"
    minimum = remembered_filter(minimum_key, MIN_RANKED_ATTACKS)
    attacker = defender = None
    if is_player:
        combinations = load(matchup_levels, snapshot, date, war_type, division, minimum, metric)
        if combinations:
            with panel, st.container(horizontal=True, vertical_alignment="bottom"):
                attackers = list(dict.fromkeys(attacker for attacker, _ in combinations))
                attacker = select_filter(
                    "Ayuntamiento atacante", attackers, key=f"{key}_attacker", width=220,
                    format_func=lambda level: f"TH {level}",
                )
                defenders = [defender for level, defender in combinations if level == attacker]
                defender = select_filter(
                    "Ayuntamiento defensor", defenders, key=f"{key}_defender", width=220,
                    format_func=lambda level: f"TH {level}",
                )
    with panel, st.expander(t("Filtros avanzados"), type="compact"):
        if st.session_state.get(minimum_key) != minimum:
            st.session_state[minimum_key] = minimum
        st.number_input(t("Mínimo de ataques" if is_player else "Mínimo de guerras"), min_value=MIN_RANKED_ATTACKS,
                        max_value=100, step=1, key=minimum_key, width=160, on_change=remember_filter, args=(minimum_key,))
        st.caption(t(
            "Solo cuentan los ataques que coinciden con la temporada, modalidad, división, cruce y métrica elegidos."
            if is_player else "Solo cuentan las guerras con los datos necesarios para la métrica elegida."
        ))
    share_button(
        share, "rankings", pestana=war_type, modalidad=war_type, temporada=month, tipo="jugadores" if is_player else "clanes",
        division=division or "todas", metrica=metric, minimo=minimum, ataque=attacker, defensa=defender,
    )
    if not is_player and not division:
        selection_note(month, war_type)
        st.info(t("No hay divisiones observadas para comparar clanes."))
        return
    if is_player:
        if not combinations:
            selection_note(month, war_type)
            st.info(t("No hay cruces con participantes que alcancen el mínimo en esta selección. Puede haber ataques publicados sin muestra suficiente para un ranking."))
            return
        ranking = load(ranked_players, snapshot, date, war_type, attacker, defender, division, minimum, metric)
    else:
        ranking = load(ranked_clans, snapshot, date, division, minimum, metric)
    parts = [t(kind), t(definitions[metric])]
    if war_type == "cwl":
        parts.append(division_label(names.get(division)))
    if is_player:
        parts.append(t("TH {attacker} contra TH {defender}", attacker=attacker, defender=defender))
    selection_note(month, war_type, " · ".join(parts))
    st.caption(t("Los empates comparten posición; la muestra no rompe el empate."))
    if war_type == "normal":
        st.caption(t("Las guerras normales tienen una cobertura individual mucho menor que CWL."))
    if ranking.empty:
        st.info(t("Ningún participante alcanza el mínimo en esta selección."))
        return
    metrics([
        ("Participantes mostrados", number(len(ranking)), "Hasta 100 participantes que alcanzan el mínimo de la selección."),
        ("Muestra del ranking", number(ranking["sample"].sum()), "Suma de ataques o guerras válidos de los participantes mostrados."),
    ])
    first = ranking.iloc[0]
    top_column = "win_rate" if metric == "wins" else metric
    top_value = number(first[top_column], 2) if metric == "avg_stars" else percent(first[top_column])
    st.caption(t("Mejor resultado: {value} · {metric}.", value=top_value, metric=t(definitions[metric]).lower()))
    if metric == "triples":
        st.caption(t("{name}: {triples} de {sample} ataques fueron triples.",
                     name=first["player"], triples=number(first["triple_count"]), sample=number(first["sample"])))
    if is_player:
        result_label = {"triples": "Triples (%)", "avg_stars": "Estrellas por ataque", "destruction": "Destrucción (%)"}[metric]
        profile_table(
            ranking[["position", "player", "tag", "sample", metric]].rename(columns={
                "position": "Posición", "player": "Jugador", "tag": "Tag", "sample": "Ataques", metric: result_label,
            }), page="app_pages/players.py", tag_column="Tag", key="player_ranking",
            query_params={"origen": "rankings"}, leading_columns=["Posición", "Jugador", "Ataques", result_label], show_tag=False,
            column_config={
                "Posición": st.column_config.NumberColumn(width=66),
                "Jugador": st.column_config.TextColumn(width=137),
                "Ataques": st.column_config.NumberColumn(width=78, help=t("Ataques en la muestra")),
            },
            alt="Posiciones compartidas de jugadores con su tamaño de muestra",
        )
    else:
        result_label = "Victorias (%)" if metric == "wins" else "Uso de ataques (%)"
        profile_table(
            ranking[["position", "badge_url", "clan_name", "clan_tag", "sample", top_column]].rename(columns={
                "position": "Posición", "badge_url": "Escudo", "clan_name": "Clan", "clan_tag": "Tag",
                "sample": "Guerras", top_column: result_label,
            }), page="app_pages/clans.py", tag_column="Tag", badge_column="Escudo", key="clan_ranking",
            leading_columns=["Posición", "Clan", result_label, "Guerras"], show_tag=False,
            alt="Posiciones compartidas de clanes observados de la división, con su tamaño de muestra",
        )


with st.container(horizontal=True, vertical_alignment="center"):
    with st.container(width="content"):
        heading("Rankings del histórico", "Compara resultados dentro de una misma selección, con la muestra a la vista.",
                ":material/leaderboard:")
    share = st.empty()
snapshot = snapshot_context()
views = {"cwl": "CWL", "normal": "Guerras normales"}
link = new_view_link("ranking", RANK_PARAMS, marker="pestana" if "pestana" in st.query_params else "modalidad")
if link:
    mode = link.get("pestana")
    if mode not in views:
        mode = link.get("modalidad")
    if mode not in views:
        mode = "cwl"
    kind = "Clanes" if mode == "cwl" and link.get("tipo") == "clanes" else "Jugadores"
    set_filter("rank_view", views[mode])
    set_filter("rank_type", kind)
    key = f"rank_{mode}_{kind}"
    minimum = query_integer(link.get("minimo"))
    if minimum is None or not MIN_RANKED_ATTACKS <= minimum <= 100:
        minimum = MIN_RANKED_ATTACKS
    for field, value in {
        "month": link.get("temporada"), "division": link.get("division"), "metric": link.get("metrica"),
        "attacker": query_integer(link.get("ataque")), "defender": query_integer(link.get("defensa")), "min": minimum,
    }.items():
        set_filter(f"{key}_{field}", value)
view, tab = analysis_tabs(list(views.values()), "rank_view")
with tab:
    render_ranking(snapshot, "cwl" if view == "CWL" else "normal", share, use_link=bool(link))
