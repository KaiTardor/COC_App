"""Shared presentation and Streamlit cache for the COC Analytics pages."""

import logging
import re
from pathlib import Path

import duckdb
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from app.queries.profiles import search_entities
from app.services.database import latest_snapshot, read_manifest


LOGGER = logging.getLogger(__name__)
WAR_TYPES = {"cwl": "CWL", "normal": "Normal"}
COLORS = {"CWL": "#F58A3A", "Normal": "#7CA9D3"}
ORANGE = "#F58A3A"


def snapshot_context():
    try:
        snapshot = latest_snapshot()
        return snapshot, read_manifest(snapshot)
    except FileNotFoundError:
        st.error("No hay datos analíticos disponibles. Vuelve a intentarlo cuando se publique un snapshot.")
        st.stop()
    except (OSError, ValueError, KeyError):
        LOGGER.exception("No se pudo leer el manifiesto del snapshot")
        st.error("No se pudo leer la publicación de datos.")
        st.stop()


def load(loader, snapshot, *args):
    try:
        return st.cache_data(show_spinner=False, max_entries=64)(loader)(snapshot, *args)
    except (duckdb.Error, OSError):
        LOGGER.exception("Error al consultar %s", loader.__name__)
        st.error("No se pudieron consultar los datos de esta vista. Inténtalo de nuevo más tarde.")
        st.stop()


def number(value, digits=0):
    if pd.isna(value):
        return "—"
    return f"{value:,.{digits}f}".translate(str.maketrans(",.", ".,"))


def percent(value):
    return "—" if pd.isna(value) else f"{number(value, 1)} %"


def ratio(numerator, denominator, scale=1):
    return numerator * scale / denominator if pd.notna(denominator) and denominator > 0 else None


def heading(title, description, icon):
    st.title(title, icon=icon, anchor=False)
    st.caption(description)


def plain_markdown(text):
    return re.sub(r"([\\`*_{}\[\]()#+\-.!<>:$|~])", r"\\\1", text)


def metrics(items):
    with st.grid(columns="auto", min_column_width=155, gap="small"):
        for label, value, help_text in items:
            st.metric(label, value, help=help_text, border=True)


def filters(months, key):
    with st.container(horizontal=True, vertical_alignment="bottom"):
        month = st.selectbox(
            "Temporada", [None, *months], key=f"{key}_month", width=205,
            format_func=lambda value: value or "Todo el histórico",
        )
        war_type = st.segmented_control(
            "Modalidad", ["all", *WAR_TYPES], default="all", required=True,
            key=f"{key}_format", format_func=lambda value: WAR_TYPES.get(value, "Todas"),
        )
    return month, None if war_type == "all" else war_type


def chart(fig, alt, *, key, height=310):
    fig.update_layout(
        template="plotly_dark",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font={"color": "#F6EEE8"},
        separators=",.",
        margin={"l": 8, "r": 8, "t": 12, "b": 8},
        legend={"title_text": "", "orientation": "h", "y": -0.22, "itemclick": False,
                "itemdoubleclick": False},
    )
    fig.update_xaxes(gridcolor="#302722", automargin=True)
    fig.update_yaxes(gridcolor="#302722", automargin=True)
    st.plotly_chart(
        fig, key=key, height=height, theme=None,
        config={"displayModeBar": False}, alt=alt,
    )


def war_chart(frame, *, x, y, labels, kind="bar"):
    data = frame.assign(war_type=frame["war_type"].map(WAR_TYPES))
    options = dict(x=x, y=y, color="war_type", color_discrete_map=COLORS, labels=labels,
                   category_orders={"war_type": list(COLORS)})
    if kind == "line":
        fig = px.line(data, **options, markers=True)
        fig.for_each_trace(lambda trace: trace.update(
            line_dash="dash" if trace.name == "Normal" else "solid",
            marker_symbol="diamond" if trace.name == "Normal" else "circle",
        ))
    else:
        fig = px.bar(
            data, **options, barmode="group", pattern_shape="war_type",
            pattern_shape_map={"CWL": "", "Normal": "/"},
        )
    if x == "month":
        fig.update_xaxes(type="category", categoryorder="array",
                         categoryarray=sorted(data["month"].dropna().unique()))
    return fig


def heatmap(frame, value, label, key):
    if frame.empty:
        st.info("No hay ataques con ambos niveles de ayuntamiento registrados.")
        return
    levels = sorted({int(th) for th in [*frame["attacker_th"], *frame["defender_th"]]})
    matrix = frame.pivot(index="attacker_th", columns="defender_th", values=value)
    samples = frame.pivot(index="attacker_th", columns="defender_th", values="attacks")
    matrix = matrix.reindex(index=levels, columns=levels)
    samples = samples.reindex(index=levels, columns=levels)
    names = [f"TH {level}" for level in levels]
    fig = go.Figure(go.Heatmap(
        x=names, y=names, z=matrix.to_numpy(), customdata=samples.to_numpy(),
        colorscale=[[0, "#36221A"], [0.5, "#B75316"], [1, "#FFD09A"]],
        colorbar={"title": label}, xgap=2, ygap=2,
        hovertemplate=(
            "Atacante: %{y}<br>Defensor: %{x}<br>"
            f"{label}: %{{z:,.1f}}<br>Muestra: %{{customdata:,.0f}} ataques<extra></extra>"
        ),
    ))
    fig.update_xaxes(title_text="Ayuntamiento defensor", type="category", showgrid=False)
    fig.update_yaxes(title_text="Ayuntamiento atacante", type="category", showgrid=False)
    chart(fig, f"{label} por nivel de ayuntamiento atacante y defensor", key=key, height=370)


def stars_chart(attacks, key):
    stars = attacks.dropna(subset=["stars"]).groupby(
        ["stars", "war_type"], as_index=False,
    )["attacks"].sum()
    if stars.empty:
        st.info("No hay ataques con estrellas registradas.")
        return
    fig = war_chart(stars, x="stars", y="attacks", labels={"stars": "Estrellas", "attacks": "Ataques"})
    fig.update_xaxes(dtick=1, range=[-0.5, 3.5])
    chart(fig, "Distribución de estrellas en los ataques registrados", key=key)


def search_panel(snapshot: Path, pages, *, key):
    """Offer up to 15 matches per entity type; tags deep-link to profiles."""
    with st.form(f"{key}_form", border=False):
        term = st.text_input("Nombre o tag", placeholder="Ej. #2YLGR8P88", max_chars=80, key=f"{key}_term")
        submitted = st.form_submit_button("Buscar", icon=":material/search:", width="stretch")
    if submitted:
        st.session_state[f"{key}_submitted"] = term.strip()
    term = st.session_state.get(f"{key}_submitted")
    if term is None:
        return
    if len(term.lstrip("#")) < 2:
        st.info("Escribe al menos dos caracteres o un tag completo.")
        return
    with st.spinner("Buscando en el histórico…"):
        matches = [
            (kind, row)
            for kind in pages
            for row in load(search_entities, snapshot, kind, term)
        ]
    if not matches:
        st.info("No hay coincidencias. Comprueba el tag o prueba con otro nombre.")
        return
    options = [(kind, row["tag"]) for kind, row in matches]
    labels = {
        (kind, row["tag"]): f"{row['name']} · {row['tag']}"
        + (f" · {'Clan' if kind == 'clan' else 'Jugador'}" if len(pages) > 1 else "")
        + f" · {number(row['wars'])} {'guerra' if row['wars'] == 1 else 'guerras'}"
        for kind, row in matches
    }
    kind, tag = st.selectbox(
        "Resultados", options, format_func=labels.__getitem__, key=f"{key}_result",
    )
    if st.button("Abrir perfil", icon=":material/arrow_forward:", key=f"{key}_open"):
        st.switch_page(pages[kind], query_params={"tag": tag})


def selected_tag():
    value = st.query_params.get("tag", "").strip()
    return f"#{value.lstrip('#').upper()}" if value else None
