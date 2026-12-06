"""Historical clan profile: collective results and detailed attack coverage."""

import plotly.express as px
import streamlit as st

from app.queries.profiles import attack_breakdown, clan_players, clan_record, entity_profile, history_months
from app.ui import (
    ORANGE, WAR_TYPES, chart, filters, heading, heatmap, load, metrics, number, percent,
    plain_markdown, ratio, search_panel, selected_tag, snapshot_context, stars_chart, war_chart,
)


RESULTS = {"win": "Victoria", "lose": "Derrota", "tie": "Empate"}
snapshot, _ = snapshot_context()
tag = selected_tag()
if not tag:
    heading("Explorador de clanes", "Busca un clan para consultar sus guerras y el rendimiento de sus jugadores.", ":material/shield:")
    search_panel(snapshot, {"clan": "app_pages/clans.py"}, key="clan_search")
    st.stop()

profiles = load(entity_profile, snapshot, "clan", tag)
if not profiles:
    st.warning("Este tag no aparece en el catálogo de clanes.")
    search_panel(snapshot, {"clan": "app_pages/clans.py"}, key="clan_retry_search")
    st.stop()

profile = profiles[0]
level = profile["clan_level"]
identity = f"{tag} · Nivel registrado: {level}" if level is not None else tag
heading(plain_markdown(profile["clan_name"] or tag), plain_markdown(identity), ":material/shield:")
with st.popover("Buscar otro clan", icon=":material/search:"):
    search_panel(snapshot, {"clan": "app_pages/clans.py"}, key="clan_profile_search")

months = load(history_months, snapshot, "clan", tag)
month, war_type = filters(months, "clan")
date = f"{month}-01" if month else None
with st.spinner("Cargando las guerras del clan…"):
    record = load(clan_record, snapshot, tag, date, war_type)

if record.empty:
    st.info("No hay guerras registradas para este clan en la selección.")
    st.stop()

decided = record["result"].isin(RESULTS)
wins = record["result"].eq("win")
usage = record.dropna(subset=["attacks_used", "attacks_available"])
metrics([
    ("Guerras disputadas", number(len(record)), "Guerras registradas desde la perspectiva del clan."),
    ("Victorias", number(wins.sum()), None),
    ("Derrotas", number(record["result"].eq("lose").sum()), None),
    ("Empates", number(record["result"].eq("tie").sum()), None),
    ("Tasa de victorias", percent(ratio(wins.sum(), decided.sum(), 100)), "Victorias sobre guerras con resultado conocido; incluye empates en el denominador."),
    ("Estrellas por guerra", number(record["stars"].mean(), 2), "Promedio de las estrellas colectivas del clan."),
    ("Destrucción media", percent(record["destruction_pct"].mean()), "Destrucción colectiva por guerra con dato."),
    ("Ataques utilizados", percent(ratio(usage["attacks_used"].sum(), usage["attacks_available"].sum(), 100)), "Ataques utilizados sobre disponibles en guerras con ambos datos."),
])

st.header("Rendimiento en guerra", divider="orange", anchor=False)
with st.grid(columns=2, min_column_width=330, gap="medium"):
    with st.container(border=True):
        st.subheader("Tasa de victorias por temporada", anchor=False)
        if not decided.any():
            st.info("No hay guerras con resultado conocido.")
        else:
            trend = record[decided].assign(
                month=lambda data: data["month"].astype(str).str[:7],
                rate=wins[decided].astype(float) * 100,
            ).groupby(["month", "war_type"], as_index=False)["rate"].mean()
            fig = war_chart(trend, x="month", y="rate", labels={"month": "Temporada", "rate": "Victorias (%)"}, kind="line")
            fig.update_yaxes(range=[0, 100], ticksuffix="%")
            chart(fig, "Proporción de victorias del clan por temporada y modalidad", key="clan_win_trend")
    with st.container(border=True):
        st.subheader("Balance por modalidad", anchor=False)
        balance = record[decided].groupby(["war_type", "result"], as_index=False).size()
        if balance.empty:
            st.info("No hay resultados para comparar.")
        else:
            balance["war_type"] = balance["war_type"].map(WAR_TYPES)
            balance["result"] = balance["result"].map(RESULTS)
            fig = px.bar(balance, x="war_type", y="size", color="result", barmode="stack",
                         labels={"war_type": "Modalidad", "size": "Guerras", "result": "Resultado"},
                         color_discrete_map={"Victoria": ORANGE, "Derrota": "#7CA9D3", "Empate": "#B6A1D8"},
                         pattern_shape="result", pattern_shape_map={"Victoria": "", "Derrota": "/", "Empate": "."})
            chart(fig, "Victorias, derrotas y empates por modalidad", key="clan_balance")

rounds = record.dropna(subset=["round_number"])
if not rounds.empty:
    st.subheader("Rondas de CWL", anchor=False)
    round_summary = rounds.assign(won=rounds["result"].eq("win")).groupby("round_number", as_index=False).agg(
        Guerras=("war_type", "size"), Victorias=("won", "sum"), Estrellas=("stars", "mean"),
        Destrucción=("destruction_pct", "mean"),
    ).rename(columns={"round_number": "Ronda"})
    st.dataframe(round_summary.round(2), hide_index=True, alt="Guerras, victorias, estrellas y destrucción por ronda de CWL")

st.subheader("Historial de enfrentamientos", anchor=False)
history = record.assign(
    month=record["month"].astype(str).str[:7],
    war_type=record["war_type"].map(WAR_TYPES),
    result=record["result"].map(RESULTS),
).rename(columns={
    "month": "Temporada", "war_type": "Modalidad", "round_number": "Ronda", "opponent": "Rival",
    "opponent_tag": "Tag rival", "result": "Resultado", "stars": "Estrellas", "destruction_pct": "Destrucción (%)",
    "attacks_used": "Usados", "attacks_available": "Disponibles",
})
st.dataframe(history.round(2), hide_index=True, height=315, alt="Historial de guerras registradas del clan y resultados frente a sus rivales")

st.header("Rendimiento individual", divider="orange", anchor=False)
st.caption("Estas estadísticas incluyen solo guerras con capturas detalladas de participantes o ataques.")
with st.spinner("Cargando jugadores y ataques del clan…"):
    ranking = load(clan_players, snapshot, tag, date, war_type)
    attacks = load(attack_breakdown, snapshot, "clan", tag, date, war_type)
if ranking.empty:
    st.info("No se registraron participantes en las guerras de esta selección.")
else:
    st.subheader("Ranking interno", anchor=False)
    st.caption("Hasta 100 jugadores, ordenados por estrellas totales registradas.")
    st.dataframe(ranking.round(2).rename(columns={
        "player": "Jugador", "tag": "Tag", "wars": "Guerras", "sample": "Ataques puntuados",
        "stars": "Estrellas totales", "avg_stars": "Estrellas por ataque", "triple_rate": "Triples (%)",
    }), hide_index=True, height=315, alt="Jugadores del clan ordenados por estrellas totales, con tamaño de muestra")

if not attacks.empty:
    with st.grid(columns=2, min_column_width=330, gap="medium"):
        with st.container(border=True):
            st.subheader("Estrellas por ataque", anchor=False)
            stars_chart(attacks, "clan_stars")
        with st.container(border=True):
            st.subheader("Cruces de ayuntamiento", anchor=False)
            matchups = attacks.dropna(subset=["attacker_th", "defender_th"])
            counts = matchups.groupby(["attacker_th", "defender_th"], as_index=False)["attacks"].sum()
            heatmap(counts, "attacks", "Ataques", "clan_matchups")
