"""Primary entry point: find a clan or player in the historical data."""

import streamlit as st

from app.browser_preferences import saved_favorites
from app.filter_labels import season_label
from app.i18n import publication_date, t
from app.queries.analysis import MIN_RANKED_ATTACKS, attack_seasons, matchup_levels, ranked_players
from app.ui import heading, load, public_table, search_panel, snapshot_context
from serving.snapshot_store import read_json, utc_timestamp


heading(
    "Consulta tus guerras",
    "Busca un clan o jugador para revisar su historial, comparar modalidades y estudiar sus ataques.",
    None,
)
snapshot = snapshot_context()
search_panel(snapshot, {"clan": "app_pages/clans.py", "player": "app_pages/players.py"}, key="home_search")
saved_favorites()

st.subheader(t("Explora el histórico"), anchor=False)
with st.container(key="report_shortcuts"):
    with st.grid(columns=2, min_column_width=150, gap="small", key="report_main_menu"):
        st.page_link("app_pages/clans.py", label=t("Clanes"), width="stretch")
        st.page_link("app_pages/players.py", label=t("Jugadores"), width="stretch")
        st.page_link("app_pages/leagues.py", label=t("Ligas CWL"), width="stretch")
        st.page_link("app_pages/rankings.py", label=t("Rankings"), width="stretch")

published = utc_timestamp(read_json(snapshot / "manifest.json")["created_at_utc"])
st.caption(t("Datos publicados el {date}", date=publication_date(published)))

st.subheader(t("En el radar · Ranking CWL"), anchor=False)
seasons = load(attack_seasons, snapshot, "cwl")
for season in seasons:
    month = season["season"]
    date = f"{month}-01"
    crossings = load(matchup_levels, snapshot, date, "cwl", None, MIN_RANKED_ATTACKS, "triples")
    if crossings:
        attacker, defender = crossings[0]
        preview = load(ranked_players, snapshot, date, "cwl", attacker, defender, None, MIN_RANKED_ATTACKS, "triples")
        st.caption(t(
            "{season} · TH {attacker} contra TH {defender} · líderes por tasa de triples; los empates comparten posición.",
            season=season_label(month), attacker=attacker, defender=defender,
        ))
        public_table(
            preview.head(5).rename(columns={
                "position": "Posición", "player": "Jugador", "sample": "Ataques", "triples": "Triples (%)",
            })[["Posición", "Jugador", "Triples (%)", "Ataques"]],
            alt="Vista previa del ranking CWL por tasa de triples con número de ataques",
        )
        st.page_link("app_pages/rankings.py", label=t("Ver ranking completo"), icon=":material/arrow_forward:",
                     query_params={"modalidad": "cwl", "temporada": month, "ataque": str(attacker), "defensa": str(defender)})
        if month != seasons[0]["season"]:
            st.caption(t("La temporada más reciente aún no reúne la muestra mínima; se muestra la última con un cruce clasificable."))
        break
else:
    st.caption(t("Aún no hay cruces de CWL con la muestra mínima para el ranking."))
st.markdown(t(
    "[Cobertura](./estadisticas) · [Metodología](./proyecto#metodologia) · "
    "[Limitaciones](./proyecto#limitaciones) · [Aviso legal](./proyecto#aviso-legal)"
))
