"""Explore a clan's results, roster performance and attack strategy."""

import pandas as pd
import plotly.express as px
import streamlit as st

from app.activation_ui import activation_panel, dev_activation_enabled
from app.i18n import t
from app.queries.analysis import clan_cwl_seasons, group_clans, league_groups
from app.queries.profiles import (
    attack_breakdown, clan_normal_coverage, clan_players, clan_record, entity_profile, history_months,
)
from app.filter_labels import division_label, season_label
from app.ui import (
    WAR_TYPES, badge_table_data, chart, count_label, division_badge, explorer_search, filters, heading, heatmap, load, number, percent,
    analysis_tabs, comparison_periods, format_bars, metrics, profile_heading, profile_table, public_table, ratio,
    remembered_filter, reset_profile_filters, select_filter, selected_tag, selection_note, set_filter, snapshot_context,
    stars_chart, war_chart,
)
from app.view_links import CLAN_METRIC_OPTIONS, CLAN_TABS, apply_profile_link, option_key, share_profile


RESULTS = {"win": "Victoria", "lose": "Derrota", "tie": "Empate"}
LABELS = {
    "month": "Temporada", "war_type": "Modalidad", "round_number": "Ronda", "opponent": "Rival",
    "opponent_tag": "Tag rival", "opponent_badge": "Escudo rival", "result": "Resultado",
    "stars": "Estrellas", "destruction_pct": "Destrucción (%)",
    "attacks_used": "Usados", "attacks_available": "Disponibles",
}


def war_summary(record):
    results = record["result"].value_counts()
    decided = record["result"].isin(RESULTS).sum()
    usage = record.dropna(subset=["attacks_used", "attacks_available"])
    return {
        "Guerras": len(record),
        "Victorias": results.get("win", 0),
        "Derrotas": results.get("lose", 0),
        "Empates": results.get("tie", 0),
        "Con resultado": decided,
        "Victorias (%)": ratio(results.get("win", 0), decided, 100),
        "Uso de ataques (%)": ratio(usage["attacks_used"].sum(), usage["attacks_available"].sum(), 100),
        "Usados": usage["attacks_used"].sum(),
        "Disponibles": usage["attacks_available"].sum(),
    }


def render_history(record):
    st.subheader(t("Historial de enfrentamientos"), anchor=False)
    st.caption(t("Los escudos proceden del catálogo histórico de clanes."))
    history = record.assign(
        month=record["month"].astype(str).str[:7].map(season_label),
        war_type=record["war_type"].map(WAR_TYPES),
        result=record["result"].map(RESULTS),
    ).rename(columns=LABELS)
    if "with_attack_detail" in record and record["with_attack_detail"].eq(False).fillna(False).any():
        history["Detalle de ataques"] = record["with_attack_detail"].map(
            {False: t("Solo resultado colectivo"), True: t("Con ataques registrados")},
        )
        st.caption(t("Algunas guerras tienen resultado colectivo, pero no se publicaron ataques del clan."))
    detail_columns = ["Detalle de ataques"] if "Detalle de ataques" in history else []
    history, column_config = badge_table_data(history, "Escudo rival")
    public_table(
        history, height=315, column_config=column_config,
        column_order=["Escudo rival", "Rival", "Resultado", "Temporada", "Modalidad", "Ronda",
                      *detail_columns, "Tag rival", "Estrellas", "Destrucción (%)", "Usados", "Disponibles"],
        alt="Historial del clan con escudos de sus rivales, modalidad, estrellas y resultado de cada guerra",
    )


def render_comparison(record):
    st.subheader(t("¿Cómo cambia el rendimiento según la modalidad?"), anchor=False)
    comparison_periods(record)
    rows = []
    samples = []
    for kind in WAR_TYPES:
        group = record[record["war_type"].eq(kind)]
        if group.empty:
            rows.append((kind, None, t("Sin guerras observadas")))
            continue
        summary = war_summary(group)
        sample = summary["Con resultado"]
        sample_label = (
            number(sample) if any(samples)
            else count_label(sample, "guerra con resultado", "guerras con resultado")
        )
        detail = (
            t("{wins} de {sample}", wins=number(summary["Victorias"]), sample=sample_label)
            if sample else t("Sin guerras con resultado")
        )
        samples.append(sample)
        rows.append((kind, summary["Victorias (%)"], detail))
    format_bars(rows)
    if len(samples) == 2 and 0 < min(samples) < 5:
        st.caption(t("Uno de los formatos tiene menos de cinco resultados; considera la diferencia orientativa."))


def render_trend(record):
    decided = record[record["result"].isin(RESULTS)].assign(
        month=lambda frame: frame["month"].astype(str).str[:7],
        win=lambda frame: frame["result"].eq("win").astype(int),
    )
    trend = decided.groupby(["month", "war_type"], as_index=False).agg(
        wins=("win", "sum"), sample=("win", "size"),
    )
    if trend.empty:
        st.info(t("No hay guerras con resultado conocido."))
        return
    trend["rate"] = 100 * trend["wins"] / trend["sample"]
    trend["period"] = trend["month"].map(season_label)
    fig = war_chart(trend, x="month", y="rate", labels={"month": "Temporada", "rate": "Victorias (%)"},
                    kind="line", hover_data={"sample": True})
    for trace in fig.data:
        rows = trend[trend["war_type"].map(WAR_TYPES).eq(trace.name)]
        trace.update(
            customdata=rows[["period", "wins", "sample"]].to_numpy(),
            hovertemplate=t(trace.name) + t(
                " · %{customdata[0]}<br>%{y:,.1f}% · %{customdata[1]:,.0f} de %{customdata[2]:,.0f} guerras ganadas<extra></extra>",
            ),
        )
    fig.update_yaxes(range=[0, 100], ticksuffix="%")
    chart(fig, "Tasa de victorias del clan por temporada y modalidad", key="clan_win_trend", height=270)
    with st.expander(t("Victorias y muestra por temporada")):
        public_table(
            trend.drop(columns="period").assign(war_type=trend["war_type"].map(WAR_TYPES), month=trend["month"].map(season_label)).rename(columns={
                "month": "Temporada", "war_type": "Modalidad", "wins": "Victorias",
                "sample": "Guerras con resultado", "rate": "Victorias (%)",
            }), alt="Victorias y muestra del clan para cada temporada y modalidad",
        )


def render_balance(record):
    results = record[record["result"].isin(RESULTS)].assign(
        Temporada=lambda frame: frame["month"].astype(str).str[:7],
        Resultado=lambda frame: frame["result"].map(RESULTS),
    )
    if results.empty:
        st.info(t("No hay resultados conocidos para construir el balance."))
        return
    counts = results.groupby(["Temporada", "Resultado"], as_index=False).size().rename(columns={"size": "Guerras"})
    counts["Periodo"] = counts["Temporada"].map(season_label)
    fig = px.bar(
        counts, x="Periodo", y="Guerras", color="Resultado", barmode="stack",
        category_orders={"Resultado": list(RESULTS.values()), "Periodo": counts["Periodo"].drop_duplicates().tolist()},
        color_discrete_map={"Victoria": "#F58A3A", "Derrota": "#7CA9D3", "Empate": "#B6A1D8"},
        pattern_shape="Resultado",
    )
    for trace in fig.data:
        trace.update(hovertemplate=f"{t(trace.name)} · %{{x}}<br>%{{y:,.0f}} {t('guerras')}<extra></extra>")
    chart(fig, "Balance apilado de victorias, derrotas y empates por temporada", key="clan_balance", height=270)


def render_cwl(snapshot, tag, date, record, link):
    groups = load(league_groups, snapshot, date, None, tag)
    group_key = f"show_cwl_group_{tag}_{date}"
    if link:
        linked_group = next((row for row in groups if row["group_key"] == link.get("grupo")), None)
        set_filter(group_key, linked_group is not None)
        if linked_group:
            set_filter(f"clan_group_{tag}", (linked_group["month"], linked_group["group_key"]))
    if groups and remembered_filter(group_key):
        st.button(t("Volver al perfil"), icon=":material/arrow_back:", on_click=set_filter, args=(group_key, False))
        st.subheader(t("Grupo CWL"), anchor=False)
        return render_groups(snapshot, tag, groups)
    if groups:
        st.button(t("Ver grupo CWL"), icon=":material/groups:", on_click=set_filter, args=(group_key, True))
    rounds = record.dropna(subset=["round_number"])
    if not rounds.empty:
        by_round = rounds.assign(won=rounds["result"].eq("win")).groupby("round_number", as_index=False).agg(
            Guerras=("war_type", "size"), Victorias=("won", "sum"), Estrellas=("stars", "mean"),
            puntuadas=("stars", "count"),
            Destrucción=("destruction_pct", "mean"),
        ).rename(columns={"round_number": "Ronda"})
        use = rounds.dropna(subset=["attacks_used", "attacks_available"]).groupby("round_number", as_index=False).agg(
            used=("attacks_used", "sum"), available=("attacks_available", "sum"),
        )
        by_round = by_round.merge(use, left_on="Ronda", right_on="round_number", how="left")
        by_round["Uso de ataques (%)"] = 100 * by_round["used"] / by_round["available"].where(by_round["available"].gt(0))
        st.subheader(t("¿Cómo rindió el clan en cada ronda?"), anchor=False)
        with st.grid(columns=2, min_column_width=310, gap="medium"):
            for value, label, custom, hover, axis in (
                ("Estrellas", "Estrellas por guerra", ["puntuadas"], "%{y:,.2f} estrellas · %{customdata[0]:,.0f} guerras", {}),
                ("Uso de ataques (%)", "Uso de ataques", ["used", "available"], "%{customdata[0]:,.0f} de %{customdata[1]:,.0f} ataques usados", {"range": [0, 100], "ticksuffix": "%"}),
            ):
                fig = px.line(by_round, x="Ronda", y=value, markers=True, custom_data=custom,
                              labels={value: label}, color_discrete_sequence=["#F58A3A"])
                fig.update_traces(hovertemplate=f"{t('Ronda')} %{{x:.0f}}<br>{t(hover)}<extra></extra>")
                fig.update_xaxes(tickvals=by_round["Ronda"])
                fig.update_yaxes(**axis)
                chart(fig, t("{metric} del clan por ronda de CWL", metric=t(label)), key=f"clan_round_{value}", height=245)
        with st.expander(t("Muestra y resultados por ronda")):
            public_table(
                by_round[["Ronda", "Guerras", "Victorias", "Estrellas", "Destrucción", "Uso de ataques (%)"]].rename(
                    columns={"Estrellas": "Estrellas por guerra", "Destrucción": "Destrucción (%)"}),
                alt="Resultados y uso de ataques del clan por ronda de CWL",
            )
    with st.spinner(t("Cargando divisiones y referencias comparables…")):
        seasons = load(clan_cwl_seasons, snapshot, tag, date)
    if not seasons.empty:
        st.subheader(t("Temporadas y división registrada"), anchor=False)
        known_divisions = seasons[["division_name", "division_id"]].dropna().drop_duplicates()
        if len(known_divisions) == 1:
            division_badge(*known_divisions.iloc[0])
        st.caption(t("Referencia: otros clanes de la misma división y temporada. Se muestra con al menos cinco resultados del clan, tres clanes comparables y 30 resultados de referencia."))
        public_table(
            seasons.assign(
                season=seasons["season"].map(season_label),
                division_name=seasons["division_name"].map(lambda name: division_label(name) if pd.notna(name) else None),
            ).drop(columns="division_id").rename(columns={
                "season": "Temporada", "division_name": "División", "wars": "Guerras",
                "with_result": "Con resultado", "win_rate": "Victorias del clan (%)", "usage": "Uso (%)",
                "peer_clans": "Otros clanes", "peer_wars": "Resultados de referencia",
                "peer_win_rate": "Victorias de referencia (%)",
            }),
            alt="Rendimiento del clan por temporada comparado con otros clanes de la misma división",
        )
    render_history(record)


def render_groups(snapshot, tag, groups):
    def group_division(row):
        return division_label(row["division_name"]) if row["division_name"] else t("Sin división registrada")

    names = {
        (row["month"], row["group_key"]): (
            f"{season_label(row['month'][:7])} · {group_division(row)} · "
            f"{' / '.join((row['names'] or [])[:2]) or t('Sin nombres registrados')}"
        )
        for row in groups
    }
    choice = select_filter("Grupo observado", list(names), key=f"clan_group_{tag}", format_func=names.get, width="stretch")
    group = next(row for row in groups if (row["month"], row["group_key"]) == choice)
    rounds = ", ".join(str(round_number) for round_number in group["rounds"] or [])
    st.caption(
        t("{season} · {division} · {clans} clanes · {wars} guerras. Rondas observadas: {rounds}.",
          season=season_label(group["month"][:7]), division=group_division(group),
          clans=number(group["clans"]), wars=number(group["wars"]), rounds=rounds or t("sin dato"))
    )
    clans = load(group_clans, snapshot, *choice)
    if not clans.empty:
        profile_table(
            clans.rename(columns={"badge_url": "Escudo", "clan_name": "Clan", "clan_tag": "Tag", "wars": "Guerras"}),
            page="app_pages/clans.py", tag_column="Tag", badge_column="Escudo", key=f"group_roster_{tag}",
            alt="Clanes observados en el grupo y guerras recuperadas",
        )
    st.caption(t("La clasificación oficial del grupo no está disponible en el histórico."))
    return group["group_key"]


def render_roster(snapshot, tag, date, war_type, *, key):
    with st.spinner(t("Cargando participantes registrados…")):
        ranking = load(clan_players, snapshot, tag, date, war_type)
    st.subheader(t("Rendimiento de los jugadores"), anchor=False)
    if ranking.empty:
        st.info(t("No se registraron participantes en las guerras de esta selección."))
        return
    st.caption(t(
        "Hasta 100 jugadores, ordenados por estrellas totales. La variación es la desviación de las estrellas medias "
        "por guerra y requiere al menos tres guerras puntuadas; un valor menor indica más regularidad. "
        "La defensa promedia el máximo de estrellas concedidas por guerra puntuada."
    ))
    profile_table(
        ranking.round(2).rename(columns={
            "player": "Jugador", "tag": "Tag", "observed_th": "Último TH observado", "wars": "Guerras", "sample": "Ataques puntuados",
            "stars": "Estrellas totales", "avg_stars": "Estrellas por ataque", "triple_rate": "Triples (%)",
            "unused": "Ataques no usados", "scored_wars": "Guerras con ataque puntuado",
            "variation": "Variación", "defended_wars": "Guerras con defensa puntuada", "defense": "Defensa (estrellas)",
        }),
        page="app_pages/players.py", tag_column="Tag", key=key,
        alt="Ranking histórico de jugadores del clan con muestra, uso de ataques, regularidad y defensa",
        leading_columns=["Jugador", "Último TH observado"],
        column_config={"Último TH observado": st.column_config.NumberColumn(
            help=t("Último ayuntamiento conocido del jugador en el histórico, independientemente de los filtros."),
        )},
    )


def render_strategy(snapshot, tag, date, war_type, key):
    with st.spinner(t("Cargando cruces y ataques registrados…")):
        attacks = load(attack_breakdown, snapshot, "clan", tag, date, war_type)
    matchups = attacks.dropna(subset=["attacker_th", "defender_th"]).assign(
        star_total=lambda frame: frame["stars"].fillna(0) * frame["attacks"],
        scored=lambda frame: frame["attacks"].where(frame["stars"].notna(), 0),
        triples=lambda frame: frame["attacks"].where(frame["stars"].eq(3), 0),
    ).groupby(["attacker_th", "defender_th"], as_index=False).sum(numeric_only=True)
    if matchups.empty:
        st.info(t("No hay ataques detallados con ambos ayuntamientos en esta selección."))
        return

    st.subheader(t("Cruces de ayuntamiento"), anchor=False)
    metric = select_filter(
        "Métrica", list(CLAN_METRIC_OPTIONS.values()), key=f"{key}_metric",
    )
    numerator, denominator, scale = {
        "Triples (%)": ("triples", "scored", 100),
        "Estrellas medias": ("star_total", "scored", 1),
        "Destrucción media (%)": ("destruction_sum", "attacks_with_destruction", 1),
        "Ataques": ("attacks", "attacks", 1),
    }[metric]
    matchups["sample"] = matchups[denominator]
    matchups["value"] = matchups[numerator]
    if metric != "Ataques":
        matchups["value"] = scale * matchups["value"] / matchups["sample"].where(matchups["sample"].gt(0))
    st.caption(t("Cada casilla indica su muestra. Los porcentajes y promedios solo incluyen ataques con el dato correspondiente."))
    if matchups["value"].notna().any():
        heatmap(matchups, "attacks" if metric == "Ataques" else "value", metric, "clan_matchups")
    else:
        st.info(t("No hay datos válidos para la métrica seleccionada."))

    if metric != "Ataques":
        eligible = matchups[matchups["sample"].ge(10)].sort_values("value", ascending=False)
        if len(eligible) >= 2:
            st.subheader(t("Cruces con mayor y menor rendimiento"), anchor=False)
            st.caption(t("Solo cruces con al menos 10 ataques válidos. Es una señal descriptiva, no un pronóstico."))
            extremes = pd.concat([eligible.head(1), eligible.tail(1)]).assign(Resultado=["Mayor", "Menor"])
            public_table(
                extremes[["Resultado", "attacker_th", "defender_th", "value", "sample"]].rename(columns={
                    "attacker_th": "TH atacante", "defender_th": "TH defensor", "value": metric, "sample": "Ataques válidos",
                }), alt="Cruces con mayor y menor rendimiento entre los que tienen muestra suficiente",
            )
        else:
            st.caption(t("No hay dos cruces con al menos 10 ataques válidos para destacar extremos."))
    st.subheader(t("Distribución de estrellas"), anchor=False)
    stars_chart(attacks, "clan_stars")
    return metric


snapshot = snapshot_context()
tag = selected_tag()
if not tag:
    heading("Explorador de clanes", "Busca tu clan para consultar sus guerras, jugadores y cruces de ayuntamiento.", ":material/shield:")
    explorer_search(snapshot, "clan", "app_pages/clans.py", key="clan_search")
    st.stop()

profiles = load(entity_profile, snapshot, "clan", tag)
if not profiles:
    st.warning(t("Este tag no aparece en el histórico de clanes."))
    explorer_search(snapshot, "clan", "app_pages/clans.py", key="clan_retry_search")
    st.stop()

profile = profiles[0]
share = profile_heading(snapshot, "clan", profile["clan_name"] or tag, tag,
                        level=profile["clan_level"], badge_url=profile["badge_url"])
if dev_activation_enabled():
    activation_panel(profile["clan_tag"])
if not profile["has_published_wars"]:
    share_profile(share, "clanes", tag, "Resumen", None, None)
    st.info(t("Aún no hay guerras publicadas"))
    st.stop()

months = load(history_months, snapshot, "clan", tag)
if months:
    st.caption(t("Último mes observado: {month}", month=season_label(months[0])))
section_key = f"clan_section_{tag}"
filter_key = f"clan_filters_{tag}"
link = apply_profile_link(section_key, filter_key, CLAN_TABS)
section, tab = analysis_tabs(list(CLAN_TABS.values()), section_key)
fixed = {"CWL": "cwl", "Guerras normales": "normal"}.get(section)
with tab:
    month, war_type = filters(months, filter_key, fixed=fixed, collapsible=True)
    date = f"{month}-01" if month else None
    if section not in ("CWL", "Análisis de ataques"):
        share_profile(share, "clanes", tag, section, month, war_type)
    if section == "Jugadores":
        selection_note(month, war_type)
        render_roster(snapshot, tag, date, war_type, key="clan_roster")
    elif section == "Análisis de ataques":
        selection_note(month, war_type)
        metric = render_strategy(snapshot, tag, date, war_type, filter_key)
        share_profile(share, "clanes", tag, section, month, war_type, metrica=option_key(CLAN_METRIC_OPTIONS, metric))
    else:
        with st.spinner(t("Cargando las guerras del clan…")):
            record = load(clan_record, snapshot, tag, date, war_type, True) if fixed == "normal" else load(
                clan_record, snapshot, tag, date, war_type,
            )
        selection_note(month, war_type, count_label(len(record), "guerra", "guerras"))
        if record.empty and section != "Resumen":
            if section == "CWL":
                share_profile(share, "clanes", tag, section, month, war_type)
            st.info(t("No hay guerras registradas para este clan en la selección."))
            reset_profile_filters(filter_key, "empty")
            st.stop()

        if section == "Resumen":
            summary = war_summary(record)
            if not record.empty:
                metrics([
                    ("Guerras observadas", number(summary["Guerras"]), "Guerras publicadas en esta selección."),
                    ("Tasa de victorias", percent(summary["Victorias (%)"]), "Solo cuenta guerras con resultado conocido."),
                    ("Uso de ataques", percent(summary["Uso de ataques (%)"]), "Solo cuenta guerras con ataques usados y disponibles."),
                ])
                if summary["Con resultado"]:
                    st.caption(t(
                        "{wins}, {losses} y {ties}.",
                        wins=count_label(summary["Victorias"], "victoria", "victorias"),
                        losses=count_label(summary["Derrotas"], "derrota", "derrotas"),
                        ties=count_label(summary["Empates"], "empate", "empates"),
                    ))
                else:
                    st.caption(t("No hay guerras con resultado conocido."))
                sample = number(summary["Con resultado"])
                if summary["Disponibles"]:
                    st.caption(t("{sample} guerras con resultado · {used} de {available} ataques usados.",
                                 sample=sample, used=number(summary["Usados"]), available=number(summary["Disponibles"])))
                else:
                    st.caption(t("{sample} guerras con resultado · sin muestra de uso de ataques.", sample=sample))
                history = load(clan_record, snapshot, tag, None, war_type) if date else record
                st.caption(t("Evolución y balance del histórico de la modalidad seleccionada."))
                with st.grid(columns=2, min_column_width=305, gap="medium"):
                    with st.container():
                        st.subheader(t("Evolución del clan"), anchor=False)
                        render_trend(history)
                    with st.container():
                        st.subheader(t("Balance de resultados"), anchor=False)
                        render_balance(history)
            else:
                st.info(t("No hay guerras registradas para este clan en la selección."))
                reset_profile_filters(filter_key, "empty")
            comparison = record if war_type is None else load(clan_record, snapshot, tag, date, None)
            if not comparison.empty:
                render_comparison(comparison)
            with st.container(horizontal=True):
                st.button(t("Ver detalle de CWL"), on_click=set_filter, args=(section_key, "CWL"))
                st.button(t("Ver análisis de ataques"), on_click=set_filter, args=(section_key, "Análisis de ataques"))
        elif section == "CWL":
            group = render_cwl(snapshot, tag, date, record, link)
            share_profile(share, "clanes", tag, section, month, war_type, grupo=group)
        else:
            coverage = load(clan_normal_coverage, snapshot, tag, date)
            st.caption(t(
                "Guerras normales registradas: {wars} · Con ataques propios: {attacks} · Con participantes: {players}.",
                wars=number(coverage["wars"]), attacks=number(coverage["with_attacks"]), players=number(coverage["with_players"]),
            ))
            st.caption(t("El detalle individual de guerras normales es mucho menor que el de CWL."))
            render_history(record)
