"""Public query parameters for shareable analysis views."""

import os
from html import escape
from pathlib import Path
from urllib.parse import urlencode, urlsplit, urlunsplit

import streamlit as st

from app.activation_ui import dev_activation_enabled
from app.i18n import language, t
from app.ui import set_filter


CLAN_TABS = {
    "resumen": "Resumen", "cwl": "CWL", "normal": "Guerras normales",
    "jugadores": "Jugadores", "ataques": "Análisis de ataques",
}
PLAYER_TABS = {
    "resumen": "Resumen", "ataque": "Ataque", "defensa": "Defensa", "comparativas": "Comparativas", "historial": "Historial",
}
CLAN_METRIC_OPTIONS = {
    "triples": "Triples (%)", "estrellas": "Estrellas medias", "destruccion": "Destrucción media (%)", "volumen": "Ataques",
}
PROFILE_PARAMS = ("pestana", "temporada", "modalidad", "metrica", "ataque", "grupo")
RANK_PARAMS = ("pestana", "temporada", "modalidad", "tipo", "division", "metrica", "minimo", "ataque", "defensa")
SHARE_SCRIPT = Path(__file__).with_name("static").joinpath("share-view.js").read_text(encoding="utf-8")


def new_view_link(key, fields, *, marker):
    """Apply a URL once, leaving subsequent widget edits in control."""
    state_key = f"view_link_{key}"
    if marker not in st.query_params:
        st.session_state.pop(state_key, None)
        return {}
    values = {field: st.query_params[field] for field in fields if field in st.query_params}
    previous = st.session_state.get(state_key)
    st.session_state[state_key] = values
    return values if values != previous else {}


def query_integer(value):
    if value and value.isascii() and value.isdecimal() and len(value) <= 3:
        return int(value)
    return None


def option_key(options, label):
    return next((key for key, value in options.items() if value == label), None)


def apply_profile_link(section_key, filter_key, tabs):
    link = new_view_link(section_key, PROFILE_PARAMS, marker="pestana")
    if link:
        set_filter(section_key, tabs.get(link["pestana"], "Resumen"))
        set_filter(f"{filter_key}_month", link.get("temporada"))
        set_filter(f"{filter_key}_format", link.get("modalidad"))
        set_filter(f"{filter_key}_metric", CLAN_METRIC_OPTIONS.get(link.get("metrica")))
        set_filter(f"{filter_key}_th", query_integer(link.get("ataque")))
    return link


def share_profile(slot, path, tag, section, month, war_type, **details):
    tabs = CLAN_TABS if path == "clanes" else PLAYER_TABS
    share_button(slot, path, tag=tag, pestana=option_key(tabs, section),
                 temporada=month or "historico", modalidad=war_type or "todas", **details)


def public_view_url(path):
    if not dev_activation_enabled():
        return ""
    try:
        base = urlsplit(os.environ.get("COC_PUBLIC_URL", "").strip())
        if base.scheme in {"http", "https"} and base.hostname and base.username is None and base.password is None:
            return urlunsplit((base.scheme, base.netloc, f"{base.path.rstrip('/')}/{path}", "", ""))
    except ValueError:
        pass
    return ""


def share_button(slot, path, **selection):
    fields = RANK_PARAMS if path == "rankings" else ("tag", *PROFILE_PARAMS)
    params = {name: selection[name] for name in fields if selection.get(name) is not None}
    params["lang"] = language().lower()
    query = escape(urlencode(params), quote=True)
    base = escape(public_view_url(path), quote=True)
    copied = escape(t("Enlace copiado"), quote=True)
    title = escape(t("Compartir esta vista"))
    fallback = escape(t("Copia este enlace"), quote=True)
    slot.html(
        f'<div class="report-share"><button type="button" data-report-share="{query}" data-public-url="{base}"'
        f' data-copied="{copied}">{title}</button><span role="status"></span>'
        f'<input aria-label="{fallback}" type="url" readonly hidden></div><script>{SHARE_SCRIPT}</script>',
        width="content", unsafe_allow_javascript=True,
    )
