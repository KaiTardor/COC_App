"""Browser-only favorites and language preference."""

import json
from html import escape
from pathlib import Path

import streamlit as st

from app.i18n import language, t


SCRIPT = Path(__file__).with_name("static").joinpath("browser-preferences.js").read_text(encoding="utf-8")
LANGUAGE_COOKIE = "clanreport_language"


def data_value(value):
    return escape(json.dumps(value, ensure_ascii=False), quote=True)


def favorite_button(kind, name, tag):
    entry = data_value({"path": "clanes" if kind == "clan" else "jugadores", "name": name, "tag": tag})
    add = escape(t("Añadir a favoritos"), quote=True)
    remove = escape(t("Quitar de favoritos"), quote=True)
    error = escape(t("Este navegador no permite guardar favoritos."), quote=True)
    st.html(
        f'<div class="report-favorite"><button type="button" data-report-favorite="{entry}"'
        f' data-add="{add}" data-remove="{remove}" aria-label="{add}" aria-pressed="false" title="{add}">☆</button>'
        f'<span role="status" data-error="{error}"></span></div><script>{SCRIPT}</script>',
        width="content", unsafe_allow_javascript=True,
    )


def saved_favorites():
    options = data_value({
        "base": st.get_option("server.baseUrlPath"), "lang": language().lower(),
        "clan": t("Clan"), "player": t("Jugador"), "remove": t("Quitar de favoritos: {name}"),
        "error": t("Este navegador no permite guardar favoritos."),
    })
    st.html(
        f'<section class="report-saved" data-report-saved="{options}" hidden>'
        f'<h2>{escape(t("Tus favoritos"))}</h2><ul></ul><p role="status"></p>'
        f'</section><script>{SCRIPT}</script>',
        unsafe_allow_javascript=True,
    )


def remember_language_in_browser(locale):
    settings = data_value({
        "name": LANGUAGE_COOKIE, "locale": locale,
        "base": st.get_option("server.baseUrlPath"),
    })
    st.html(f'<span class="report-preference-marker" data-report-language="{settings}" hidden></span>'
            f"<script>{SCRIPT}</script>", unsafe_allow_javascript=True)
