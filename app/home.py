"""Entrypoint: python -m streamlit run app/home.py."""

from pathlib import Path

import streamlit as st

from app.ui import search_panel, snapshot_context


st.set_page_config(page_icon=":material/shield:", layout="wide")
st.logo(str(Path(__file__).with_name("static") / "coc-analytics.svg"), size="large")

clans = st.Page(
    "app_pages/clans.py", title="Explorador de clanes", url_path="clanes",
    icon=":material/shield:", help="Busca un clan y revisa sus guerras y jugadores.",
)
players = st.Page(
    "app_pages/players.py", title="Explorador de jugadores", url_path="jugadores",
    icon=":material/person_search:", help="Consulta el historial de ataque y defensa de un jugador.",
)
page = st.navigation([
    st.Page(
        "app_pages/overview.py", title="Visión general", default=True,
        icon=":material/monitoring:", help="Consulta la actividad y el rendimiento de las guerras registradas.",
    ),
    clans,
    players,
])

with st.sidebar:
    snapshot, manifest = snapshot_context()
    st.subheader("Buscador global", anchor=False)
    search_panel(snapshot, {"clan": clans, "player": players}, key="global_search")
    st.divider()
    st.badge("Datos disponibles", icon=":material/database:", color="orange")
    published = manifest["created_at_utc"][:16].replace("T", " ")
    st.caption(f"Última publicación: {published} UTC")

page.run()
