"""Entrypoint: python -m streamlit run app/home.py."""

import logging
from contextlib import ExitStack
from pathlib import Path

import streamlit as st

from app.i18n import LANGUAGES, language, t
from app.browser_preferences import LANGUAGE_COOKIE, remember_language_in_browser
from app.queries.profiles import entity_profile
from app.activation_ui import dev_activation_enabled
from app.services.database import pin_active_snapshot
from app.ui import load, search_panel, selected_tag, snapshot_status
from serving.snapshot_store import snapshot_root


st.set_page_config(page_title="ClanReport", page_icon=":material/shield:", layout="wide")
assets = Path(__file__).with_name("static")
st.logo(str(assets / "coc-analytics.svg"), size="large")
st.html(assets / "clanreport.css")


def remember_language():
    st.session_state["report_locale"] = st.session_state["report_language"]
    st.session_state["browser_language_change"] = st.session_state["report_language"]


requested_language = st.query_params.get("lang", "").upper()
view_link = st.query_params.to_dict() if "pestana" in st.query_params else None
changed_language = st.session_state.pop("browser_language_change", None)
if "report_locale" not in st.session_state:
    saved_language = st.context.cookies.get(LANGUAGE_COOKIE)
    if requested_language in LANGUAGES:
        st.session_state["report_locale"] = requested_language
    else:
        st.session_state["report_locale"] = saved_language if saved_language in LANGUAGES else "ES"
elif (
    not changed_language
    and view_link
    and view_link != st.session_state.get("report_locale_link")
    and requested_language in LANGUAGES
):
    st.session_state["report_locale"] = requested_language
if st.session_state.get("report_language") != language():
    st.session_state["report_language"] = language()
st.sidebar.segmented_control(
    "Language / Idioma", LANGUAGES, required=True, key="report_language",
    label_visibility="collapsed", on_change=remember_language,
)
if changed_language:
    remember_language_in_browser(changed_language)

clans = st.Page(
    "app_pages/clans.py", title=t("Clanes"), url_path="clanes",
    icon=":material/shield:", help=t("Busca un clan y revisa sus guerras y jugadores."),
)
players = st.Page(
    "app_pages/players.py", title=t("Jugadores"), url_path="jugadores",
    icon=":material/person_search:", help=t("Consulta el historial de ataque y defensa de un jugador."),
)
page = st.navigation({
    t("Principal"): [
        st.Page("app_pages/start.py", title=t("Inicio"), default=True, icon=":material/home:"),
        clans,
        players,
    ],
    t("Explorar"): [
        st.Page("app_pages/leagues.py", title=t("Ligas CWL"), url_path="cwl", icon=":material/emoji_events:"),
        st.Page("app_pages/rankings.py", title="Rankings", url_path="rankings", icon=":material/leaderboard:"),
    ],
    t("Información"): [
        st.Page("app_pages/about.py", title=t("Sobre el proyecto"), url_path="proyecto", icon=":material/info:"),
        st.Page("app_pages/overview.py", title=t("Cobertura de datos"), url_path="estadisticas",
                icon=":material/monitoring:", help=t("Qué observaciones contiene el histórico y qué detalle está disponible.")),
        st.Page("app_pages/wars.py", title=t("Guerras normales"), url_path="guerras", visibility="hidden"),
    ],
}, expanded=True)

if page.url_path in {"clanes", "jugadores", "cwl", "rankings"}:
    section = page.url_path
    st.html(f"<style>:root {{ --section-accent: var(--{section}-accent); --section-tint: var(--{section}-tint); "
            "--section-heading-rule: 3px; --section-heading-inset: 0.75rem; }</style>")

if language() != "ES" or "lang" in st.query_params or "pestana" in st.query_params:
    if st.query_params.get("lang") != language().lower():
        st.query_params["lang"] = language().lower()
st.session_state["report_locale_link"] = st.query_params.to_dict() if view_link else None

root = snapshot_root()
with ExitStack() as run:
    try:
        state, snapshot = run.enter_context(pin_active_snapshot(root))
    except (OSError, ValueError):
        logging.getLogger(__name__).exception("No se pudo abrir la referencia local de serving.")
        st.info(t("Los datos no están disponibles en este momento."))
        st.stop()

    with st.sidebar:
        kind = {"clanes": "clan", "jugadores": "player"}.get(page.url_path)
        tag = selected_tag() if kind else None
        if kind and not tag and (saved_tag := st.session_state.get(f"last_{kind}_tag")):
            st.query_params["tag"] = saved_tag
            tag = saved_tag
        profile = load(entity_profile, snapshot, kind, tag) if snapshot is not None and tag else []
        if profile:
            st.session_state[f"last_{kind}_tag"] = tag
        if profile and (kind == "player" or profile[0]["has_published_wars"] or dev_activation_enabled()):
            search = st.popover(t("Buscar clan o jugador"), icon=":material/search:", width="stretch", on_change="rerun")
            if search.open:
                with search:
                    search_panel(snapshot, {"clan": clans, "player": players}, key="global_search", compact=True)
        snapshot_status(root, state.active_id, snapshot is not None, show_date=bool(page.url_path))
        if snapshot is not None and dev_activation_enabled():
            st.caption(f"Snapshot: `{state.active_id}`")

    try:
        if snapshot is None and page.url_path not in {"proyecto", "guerras"}:
            st.title(page.title, icon=page.icon, anchor=False)
            st.info(t("Aún no hay datos para consultar. Esta página se actualizará cuando haya una publicación validada."))
        else:
            page.run()
    finally:
        with st.container(key="report_footer"):
            st.markdown(t(
                "ClanReport es un proyecto independiente y no oficial; no está respaldado por Supercell. "
                "[Política de contenido de fans](https://supercell.com/en/fan-content-policy/es/)"
            ))
