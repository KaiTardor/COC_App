"""Actividad global del histórico de guerras."""

import plotly.express as px
import streamlit as st

from app.queries.overview import (
    attack_distribution, global_metrics, monthly_attacks, monthly_wars, town_hall_counts,
)
from app.ui import (
    COLORS, WAR_TYPES, chart, filters, heading, heatmap, load, metrics, number,
    percent, ratio, snapshot_context, stars_chart, war_chart,
)


def select(frame, month, war_type):
    if month:
        frame = frame[frame["month"] == month]
    if war_type:
        frame = frame[frame["war_type"] == war_type]
    return frame


heading(
    "Visión general",
    "El pulso de las guerras de Clash of Clans: actividad, estrellas y enfrentamientos por ayuntamiento.",
    ":material/monitoring:",
)
snapshot, _ = snapshot_context()
with st.spinner("Cargando el histórico de guerras…"):
    catalog = load(global_metrics, snapshot)
    wars = load(monthly_wars, snapshot).to_pandas()
    attacks = load(monthly_attacks, snapshot).to_pandas()
months = sorted(set(wars["month"].dropna()) | set(attacks["month"].dropna()), reverse=True)
month, war_type = filters(months, "overview")
wars, attacks = select(wars, month, war_type), select(attacks, month, war_type)
war_count = wars["wars"].sum() if month else catalog[f"{war_type or 'total'}_wars"]

metrics([
    ("Clanes", number(catalog["clans"]), "Clanes registrados en el catálogo completo."),
    ("Jugadores", number(catalog["players"]), "Jugadores registrados en el catálogo completo."),
    ("Guerras únicas", number(war_count), "Cuenta cada guerra una vez, aunque se hayan capturado ambos bandos."),
    ("Ataques", number(attacks["attacks"].sum()), "Ataques detallados registrados dentro del filtro."),
    ("Temporadas", number(len(set(wars["month"].dropna()) | set(attacks["month"].dropna()))), "Meses con guerras o ataques en la selección."),
])
st.caption("Clanes y jugadores reflejan todo el catálogo. Las demás cifras responden a los filtros.")

st.header("Actividad de guerra", divider="orange", anchor=False)
if wars.empty:
    st.info("No hay guerras para la selección. Prueba otra temporada o modalidad.")
else:
    with st.grid(columns=2, min_column_width=330, gap="medium"):
        with st.container(border=True):
            st.subheader("Guerras por temporada", anchor=False)
            chart(war_chart(wars, x="month", y="wars", labels={"month": "Temporada", "wars": "Guerras"}),
                  "Guerras únicas por temporada y modalidad", key="overview_wars")
        with st.container(border=True):
            st.subheader("Distribución por modalidad", anchor=False)
            mix = wars.groupby("war_type", as_index=False)["wars"].sum()
            mix["Modalidad"] = mix["war_type"].map(WAR_TYPES)
            fig = px.pie(mix, names="Modalidad", values="wars", hole=0.62,
                         color="Modalidad", color_discrete_map=COLORS)
            fig.update_traces(textinfo="label+percent", insidetextorientation="horizontal")
            chart(fig, "Proporción de guerras registradas en CWL y guerras normales", key="overview_mix")

st.header("Rendimiento de ataque", divider="orange", anchor=False)
if attacks.empty:
    st.info("No hay ataques detallados para la selección. Algunas guerras solo tienen resultados colectivos.")
    st.stop()

totals = attacks[["attack_stars", "scored", "triples", "destruction", "measured"]].sum()
metrics([
    ("Estrellas por ataque", number(ratio(totals.attack_stars, totals.scored), 2), "Solo ataques con estrellas registradas."),
    ("Ataques de tres estrellas", percent(ratio(totals.triples, totals.scored, 100)), "Triples sobre ataques con estrellas registradas."),
    ("Destrucción media", percent(ratio(totals.destruction, totals.measured)), "Media de ataques con destrucción registrada."),
])
with st.spinner("Cargando distribución de estrellas y ayuntamientos…"):
    stars = select(load(attack_distribution, snapshot).to_pandas(), month, war_type)
    matchups = select(load(town_hall_counts, snapshot).to_pandas(), month, war_type)
with st.grid(columns=2, min_column_width=330, gap="medium"):
    with st.container(border=True):
        st.subheader("Ataques por temporada", anchor=False)
        chart(war_chart(attacks, x="month", y="attacks", labels={"month": "Temporada", "attacks": "Ataques"}, kind="line"),
              "Ataques detallados registrados cada temporada", key="overview_attacks")
    with st.container(border=True):
        st.subheader("De cero a tres estrellas", anchor=False)
        stars_chart(stars, "overview_stars")

with st.grid(columns=2, min_column_width=330, gap="medium"):
    with st.container(border=True):
        st.subheader("Estrellas medias por temporada", anchor=False)
        performance = attacks[attacks["scored"].gt(0)].assign(
            average=lambda data: data["attack_stars"] / data["scored"],
        )
        if performance.empty:
            st.info("No hay ataques puntuados para esta selección.")
        else:
            fig = war_chart(performance, x="month", y="average",
                            labels={"month": "Temporada", "average": "Estrellas por ataque"}, kind="line")
            fig.update_yaxes(range=[0, 3])
            chart(fig, "Evolución de estrellas por ataque para cada modalidad", key="overview_performance", height=370)
    with st.container(border=True):
        st.subheader("Cruces de ayuntamiento", anchor=False)
        counts = matchups.groupby(["attacker_th", "defender_th"], as_index=False)["attacks"].sum()
        heatmap(counts, "attacks", "Ataques", "overview_matchups")
st.caption("La cobertura de ataques detallados puede variar entre CWL y guerras normales.")
