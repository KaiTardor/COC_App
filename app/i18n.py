"""Presentation locale and message lookup. Data keys and URLs stay language-neutral."""

import json
from functools import lru_cache
from pathlib import Path
from typing import NamedTuple

import streamlit as st
from streamlit.runtime.scriptrunner import get_script_run_ctx


class Locale(NamedTuple):
    date_pattern: str
    separators: str


LOCALES = {
    "ES": Locale("%d/%m/%Y · %H:%M UTC", ",."),
    "EN": Locale("%m/%d/%Y · %I:%M %p UTC", ".,"),
}
LANGUAGES = tuple(LOCALES)


def language():
    if get_script_run_ctx(suppress_warning=True) is None:
        return "ES"
    return st.session_state.get("report_locale", "ES")


@lru_cache(maxsize=len(LANGUAGES))
def catalog(locale):
    if locale == "ES":
        return {}
    return json.loads(Path(__file__).with_name(f"messages.{locale.lower()}.json").read_text(encoding="utf-8"))


def t(message, **values):
    translated = catalog(language()).get(message, message)
    return translated.format(**values) if values else translated


def publication_date(value):
    return value.strftime(LOCALES[language()].date_pattern)


def number_separators():
    return LOCALES[language()].separators


def formatted_number(value, digits):
    return f"{value:,.{digits}f}".translate(str.maketrans(".,", number_separators()))
