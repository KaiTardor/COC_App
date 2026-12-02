"""Observed player participation, offense and defense."""

import plotly.express as px
import streamlit as st

from app.queries.profiles import attack_breakdown, entity_profile, history_months, player_record
from app.ui import (
    ORANGE, WAR_TYPES, chart, filters, heading, load, metrics, number, percent,
    plain_markdown, ratio, search_panel, selected_tag, snapshot_context, stars_chart, war_chart,
)


snapshot, _ = snapshot_context()
tag = selected_tag()
if not tag:
    heading("Explorador de jugadores", "Busca un jugador para revisar sus ataques, defensas y clanes registrados.", ":material/person_search:")
    search_panel(snapshot, {"player": "app_pages/players.py"}, key="player_search")
    st.stop()

profiles = load(entity_profile, snapshot, "player", tag)
if not profiles:
    st.warning("Este tag no aparece en el catálogo de jugadores.")
    search_panel(snapshot, {"player": "app_pages/players.py"}, key="player_retry_search")
    st.stop()

profile = profiles[0]
heading(plain_markdown(profile["player_name"] or tag), plain_markdown(f"{tag} · Perfil histórico"), ":material/person_search:")
st.caption("Los clanes y niveles de ayuntamiento proceden de capturas históricas; pueden haber cambiado desde entonces.")
with st.popover("Buscar otro jugador", icon=":material/search:"):
    search_panel(snapshot, {"player": "app_pages/players.py"}, key="player_profile_search")

months = load(history_months, snapshot, "player", tag)
month, war_type = filters(months, "player")
date = f"{month}-01" if month else None
with st.spinner("Cargando la participación del jugador…"):
    record = load(player_record, snapshot, tag, date, war_type)

if record.empty:
    st.info("No hay participaciones registradas para este jugador en la selección.")
    st.stop()

totals = record.select_dtypes("number").sum(min_count=1)
observed = sorted(int(level) for level in record["th"].dropna().unique())
metrics([
    ("Guerras disputadas", number(len(record)), "Participaciones individuales registradas."),
    ("Ataques disponibles", number(totals.attacks_available), None),
    ("Ataques utilizados", number(totals.attacks_used), None),
    ("Ataques no utilizados", number(totals.attacks_unused), None),
    ("Estrellas por ataque", number(ratio(totals.attack_stars, totals.scored_attacks), 2), "Solo ataques con estrellas registradas."),
    ("Triples", percent(ratio(totals.triples, totals.scored_attacks, 100)), "Sobre ataques con estrellas registradas."),
    ("Destrucción media", percent(ratio(totals.destruction_sum, totals.attacks_with_destruction)), "Solo ataques con destrucción registrada."),
    ("Ayuntamiento observado", ", ".join(map(str, observed)) or "—", "Niveles registrados en las guerras de la selección."),
])

st.header("Ataque", divider="orange", anchor=False)
with st.spinner("Cargando los enfrentamientos individuales…"):
    attacks = load(attack_breakdown, snapshot, "player", tag, date, war_type)
with st.grid(columns=2, min_column_width=330, gap="medium"):
    with st.container(border=True):
        st.subheader("Estrellas por temporada", anchor=False)
        trend = record.assign(
            month=record["month"].astype(str).str[:7],
        ).groupby(["month", "war_type"], as_index=False)[["scored_attacks", "attack_stars"]].sum(min_count=1)
        trend = trend[trend["scored_attacks"].gt(0)].assign(
            average=lambda data: data["attack_stars"] / data["scored_attacks"],
        )
        if trend.empty:
            st.info("No hay ataques puntuados para esta selección.")
        else:
            fig = war_chart(trend, x="month", y="average",
                            labels={"month": "Temporada", "average": "Estrellas por ataque"}, kind="line")
            fig.update_yaxes(range=[0, 3])
            chart(fig, "Evolución de estrellas por ataque del jugador en cada modalidad", key="player_trend")
    with st.container(border=True):
        st.subheader("Distribución de estrellas", anchor=False)
        stars_chart(attacks, "player_stars")

rivals = attacks.dropna(subset=["defender_th", "stars"]).assign(
    star_total=lambda data: data["stars"] * data["attacks"],
)
if not rivals.empty:
    st.subheader("Rendimiento frente a cada ayuntamiento", anchor=False)
    rivals = rivals.groupby("defender_th", as_index=False)[["star_total", "attacks"]].sum()
    rivals["average"] = rivals["star_total"] / rivals["attacks"]
    rivals["defender_th"] = rivals["defender_th"].map(lambda level: f"TH {int(level)}")
    fig = px.bar(
        rivals, x="defender_th", y="average", custom_data=["attacks"],
        labels={"defender_th": "Ayuntamiento rival", "average": "Estrellas por ataque"},
        color_discrete_sequence=[ORANGE],
    )
    fig.update_traces(hovertemplate="%{x}<br>Estrellas: %{y:.2f}<br>Ataques puntuados: %{customdata[0]}<extra></extra>")
    fig.update_yaxes(range=[0, 3])
    chart(fig, "Estrellas medias del jugador por nivel de ayuntamiento rival, con la muestra en cada barra", key="player_rivals")

st.header("Defensa", divider="orange", anchor=False)
defended = record["max_stars_conceded"].notna()
if not record["recorded_defenses"].gt(0).any():
    st.info("No hay ataques defensivos capturados para esta selección.")
else:
    metrics([
        ("Ataques recibidos", number(totals.recorded_defenses), "Ataques rivales con captura individual."),
        ("Triples concedidos", number(totals.triples_conceded), "Triples registrados en las defensas."),
        ("Peor defensa media", number(record["max_stars_conceded"].mean(), 2), "Media del máximo de estrellas concedidas en cada guerra con defensa puntuada."),
        ("Guerras con defensa puntuada", number(defended.sum()), None),
    ])

st.header("Historial de participación", divider="orange", anchor=False)
clans = record.dropna(subset=["clan_tag"]).groupby(["clan", "clan_tag"], dropna=False).size().reset_index(name="Guerras")
if not clans.empty:
    st.subheader("Clanes registrados", anchor=False)
    st.dataframe(clans.rename(columns={"clan": "Clan", "clan_tag": "Tag"}), hide_index=True,
                 alt="Clanes con los que se ha registrado al jugador y número de participaciones")
history = record[[
    "month", "war_type", "round_number", "clan", "clan_tag", "th", "attacks_available",
    "attacks_used", "attacks_unused", "recorded_defenses",
]].assign(
    month=record["month"].astype(str).str[:7], war_type=record["war_type"].map(WAR_TYPES),
).rename(columns={
    "month": "Temporada", "war_type": "Modalidad", "round_number": "Ronda", "clan": "Clan",
    "clan_tag": "Tag del clan", "th": "TH observado", "attacks_available": "Disponibles",
    "attacks_used": "Usados", "attacks_unused": "No usados", "recorded_defenses": "Ataques recibidos registrados",
})
st.dataframe(history, hide_index=True, height=315, alt="Participación del jugador por guerra, con ayuntamiento y uso de ataques")
