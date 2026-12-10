"""Explore observed CWL seasons and divisions."""

import plotly.express as px
import streamlit as st

from app.filter_labels import division_label
from app.i18n import t
from app.queries.analysis import divisions, league_division_coverage, league_rounds, league_summary, seasons
from app.ui import (
    ORANGE, analysis_tabs, attacks_column, chart, count_label, current_season_notice, heading, load, metrics, number,
    paired_counts, public_table,
    season_filter, select_filter, selection_note, set_filter, snapshot_context,
)


def round_charts(rounds):
    if rounds.empty:
        st.info(t("No hay rondas registradas para la selección."))
        return
    with st.grid(columns=2, min_column_width=305, gap="medium"):
        with st.container():
            st.subheader(t("Estrellas por ataque"), anchor=False)
            fig = px.line(
                rounds, x="round_number", y="avg_stars", markers=True, custom_data=["sample"],
                labels={"round_number": "Ronda", "avg_stars": "Estrellas por ataque"}, color_discrete_sequence=[ORANGE],
            )
            fig.update_traces(
                hovertemplate="Ronda %{x:.0f} · %{y:,.2f} estrellas<br>%{customdata[0]:,.0f} ataques puntuados<extra></extra>",
            )
            fig.update_xaxes(tickvals=rounds["round_number"])
            fig.update_yaxes(range=[0, 3])
            chart(fig, "Estrellas por ataque y muestra por ronda CWL", key="league_round_stars", height=245)
        with st.container():
            st.subheader(t("Ataques usados frente a disponibles"), anchor=False)
            fig = px.bar(
                rounds, x="round_number", y=["available", "used"], barmode="group",
                labels={"round_number": "Ronda", "value": "Ataques"}, color_discrete_sequence=["#7CA9D3", ORANGE],
            )
            for trace in fig.data:
                trace.name = {"available": "Disponibles", "used": "Usados"}[trace.name]
                trace.hovertemplate = f"{t('Ronda')} %{{x:.0f}} · {t(trace.name)}: %{{y:,.0f}}<extra></extra>"
            fig.update_xaxes(tickvals=rounds["round_number"])
            chart(fig, "Ataques usados y disponibles por ronda CWL", key="league_round_usage", height=245)
    with st.expander(t("Muestra numérica por ronda")):
        public_table(
            rounds[["round_number", "avg_stars", "triples", "sample"]].rename(columns={
                "round_number": "Ronda", "avg_stars": "Estrellas por ataque",
                "triples": "Triples (%)", "sample": "Ataques puntuados",
            }).assign(Ataques=paired_counts(rounds["used"], rounds["available"])),
            column_config={"Ataques": attacks_column()}, alt="Muestras y rendimiento numérico por ronda de CWL",
        )


heading("Ligas CWL", "Explora la cobertura por temporada y el rendimiento por división.", ":material/emoji_events:")
snapshot = snapshot_context()
months = load(seasons, snapshot, "cwl")
if not months:
    st.info(t("Aún no hay temporadas de CWL registradas."))
    st.stop()

views = ["Resumen de temporada", "Divisiones"]
view, tab = analysis_tabs(views, "league_view")
with tab:
    with st.expander(t("Filtros"), expanded=True, type="compact"), st.container(horizontal=True, vertical_alignment="bottom"):
        month = season_filter(months, "league_month", historical=False)
        date = f"{month}-01"
        division = None
        if view == "Divisiones":
            names = {row["division_id"]: row["division_name"] for row in load(divisions, snapshot, date)}
            division = select_filter(
                "División", [None, *names], key="league_division", width=220,
                format_func=lambda value: division_label(names.get(value)), disabled=not names,
            )
    current_season_notice(month)
    if view == "Resumen de temporada":
        summary = load(league_summary, snapshot, date, None)
        coverage = load(league_division_coverage, snapshot, date)
        selection_note(month, "cwl", count_label(summary["wars"], "guerra", "guerras"))
        metrics([
            ("Grupos observados", number(coverage["groups"].sum()), "Grupos con alguna guerra registrada."),
            ("Clanes registrados", number(summary["clans"]), "Clanes distintos observados, incluidos los rivales."),
            ("Guerras únicas", number(summary["wars"]), "Cada enfrentamiento cuenta una vez."),
            ("Bandos observados", number(summary["participations"]), "Una guerra puede tener datos de uno o de ambos bandos."),
        ])
        st.subheader(t("Distribución de la muestra por división"), anchor=False)
        coverage["division"] = coverage["division_name"].map(
            lambda name: division_label(name) if name else t("Sin división registrada"),
        )
        fig = px.bar(
            coverage, x="wars", y="division", orientation="h", custom_data=["groups"],
            labels={"wars": "Guerras únicas", "division": "División"}, color_discrete_sequence=[ORANGE],
        )
        fig.update_traces(hovertemplate="%{y} · %{x:,.0f} guerras en %{customdata[0]:,.0f} grupos<extra></extra>")
        fig.update_yaxes(autorange="reversed")
        chart(fig, "Guerras y grupos observados por división", key="league_coverage", height=max(245, 35 * len(coverage)))
        st.caption(t("La muestra procede de una selección de clanes y no representa a toda la liga."))
        st.button(t("Ver detalle por división"), on_click=set_filter, args=("league_view", "Divisiones"))
    else:
        selection_note(month, "cwl", division_label(names.get(division)))
        st.subheader(t("Rendimiento por ronda"), anchor=False)
        round_charts(load(league_rounds, snapshot, date, division))
