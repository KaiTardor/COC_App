"""Shared presentation and Streamlit cache for ClanReport."""

import logging
import re
from datetime import datetime, timezone
from html import escape
from math import ceil
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from app.activation_ui import dev_activation_enabled
from app.browser_preferences import favorite_button
from app.i18n import formatted_number, language, number_separators, publication_date, t
from app.queries.profiles import explorer_examples, search_entities
from app.filter_labels import current_season, division_label, preferred_season, season_label, short_season_label
from app.services.database import current_snapshot
from app.visual_assets import (
    DIVISION_ICONS, NEUTRAL_SHIELD, SHIELD_DATA, TOWN_HALL_ICONS, clan_badge_image, table_badges,
)
from serving.snapshot_store import read_state, setting, utc_timestamp


LOGGER = logging.getLogger(__name__)
WAR_TYPES = {"cwl": "CWL", "normal": "Normal"}
FORMAT_LABELS = {"cwl": "CWL", "normal": "Guerras normales"}
COLORS = {"CWL": "#F58A3A", "Normal": "#7CA9D3"}
ORANGE = "#F58A3A"
METRIC_ICONS = {
    "Victorias": ":material/emoji_events:",
    "Tasa de victorias": ":material/emoji_events:",
    "Estrellas por ataque": ":material/star:",
    "Estrellas por guerra": ":material/star:",
    "Triples": ":material/star:",
    "Ataques de tres estrellas": ":material/star:",
}


def snapshot_context():
    snapshot = current_snapshot()
    if snapshot is None:
        raise RuntimeError("Esta página requiere un snapshot fijado para la ejecución.")
    return snapshot


@st.fragment(run_every=setting("COC_REFRESH_INTERVAL_SECONDS", 300))
def snapshot_status(root, rendered_id, available, *, show_date=True):
    """Poll local metadata only; re-render the full page when its version changes."""
    try:
        state = read_state(root)
    except (OSError, ValueError):
        LOGGER.exception("No se pudo consultar el estado local de serving.")
        st.caption(t("No se pudo comprobar la fecha de publicación."))
        return

    if state.active_id != rendered_id:
        st.rerun()

    if not available:
        st.caption(t("Aún no hay una publicación disponible."))
        return
    published = utc_timestamp(state.published_at)
    if show_date:
        st.caption(t("Datos publicados el {date}", date=publication_date(published)))
    last_sync = utc_timestamp(state.last_sync_at) if state.last_sync_at else None
    interval = setting("COC_SYNC_INTERVAL_SECONDS", 300)
    overdue = last_sync and (datetime.now(timezone.utc) - last_sync).total_seconds() > 2 * interval
    if state.sync_failed or overdue:
        st.caption(t("No pudimos comprobar si hay datos más recientes. Mostramos la última publicación validada."))


def load(loader, snapshot, *args):
    try:
        return st.cache_data(show_spinner=False, max_entries=64)(loader)(snapshot, *args)
    except (duckdb.Error, OSError, ValueError, KeyError):
        LOGGER.exception("Error al consultar %s", loader.__name__)
        st.error(t("No se pudieron consultar los datos de esta vista. Inténtalo de nuevo más tarde."))
        st.stop()


def number(value, digits=0):
    if pd.isna(value):
        return "—"
    return formatted_number(value, digits)


def percent(value):
    return "—" if pd.isna(value) else t("{value} %", value=number(value, 1))


def count_label(count, singular, plural):
    return f"{number(count)} {t(singular if count == 1 else plural)}"


def ratio(numerator, denominator, scale=1):
    return numerator * scale / denominator if pd.notna(denominator) and denominator > 0 else None


def heading(title, description, icon):
    with st.container(key="report_heading"):
        st.title(t(title), icon=icon, anchor=False)
        st.caption(t(description))


def plain_markdown(text):
    return re.sub(r"([\\`*_{}\[\]()#+\-.!<>:$|~])", r"\\\1", text)


def clan_badge(name, url, *, width=48):
    image = clan_badge_image(url)
    alt = t("Escudo registrado de {name}", name=name) if image else t("Escudo de {name} no disponible", name=name)
    st.image(image or str(NEUTRAL_SHIELD), width=width, alt=alt)


def town_hall_badge(level, *, help=None):
    st.badge(f"TH {int(level)}", icon=TOWN_HALL_ICONS.get(int(level), ":material/home_work:"), color="orange",
             help=t(help) if help else None)


def division_badge(name, identifier=None):
    st.badge(plain_markdown(division_label(name)), icon=DIVISION_ICONS.get(identifier, ":material/emoji_events:"),
             color="orange", help=t("División registrada de CWL."))


def profile_heading(snapshot, kind, name, tag, *, level=None, badge_url=None):
    search_key = f"change_{kind}_{tag}"
    label = "Buscar otro clan" if kind == "clan" else "Buscar otro jugador"
    with st.container(key="report_profile", horizontal=True, vertical_alignment="center"):
        if kind == "clan":
            clan_badge(name, badge_url, width=48)
        details = [tag, t("Histórico")]
        if level is not None:
            details.append(t("Nivel {level}", level=number(level)) if kind == "clan" else f"TH {number(level)}")
        with st.container(width="content"):
            heading(plain_markdown(name), plain_markdown(" · ".join(details)),
                    None if kind == "clan" else ":material/person_search:")
        favorite_button(kind, name, tag)
        st.button(t(label), icon=":material/search:", key=f"{search_key}_show",
                  on_click=set_filter, args=(search_key, True))
        share = st.empty()
    profile_search(snapshot, kind, tag, search_key)
    return share


def profile_search(snapshot, kind, tag, key):
    if not remembered_filter(key):
        return
    page = f"app_pages/{'clans' if kind == 'clan' else 'players'}.py"

    def close():
        set_filter(key, False)
        st.session_state.pop(f"{key}_submitted", None)
        st.session_state.pop(f"{key}_term", None)

    def select(new_tag):
        close()
        if new_tag != tag:
            set_filter(f"{kind}_section_{new_tag}", "Resumen")
            clear_profile_filters(f"{kind}_filters_{new_tag}")
            st.query_params.from_dict({"tag": new_tag, **({"lang": language().lower()} if language() != "ES" else {})})

    with st.container(border=True):
        st.button(t("Cancelar búsqueda"), icon=":material/close:", key=f"{key}_cancel", on_click=close)
        search_panel(snapshot, {kind: page}, key=key, on_select=select)


def comparison_periods(record):
    periods = {
        kind: set(group["month"].dropna().astype(str).str[:7])
        for kind, group in record.groupby("war_type")
    }
    cwl, normal = periods.get("cwl", set()), periods.get("normal", set())
    shared = cwl & normal
    names = ", ".join(season_label(month) for month in sorted(shared))
    if not shared:
        st.caption(t("Las modalidades no comparten meses observados en esta selección."))
    elif cwl != normal:
        st.caption(t("Meses en común: {months}. Los totales también incluyen meses distintos.", months=names))
    else:
        st.caption(t("Periodo comparable: {months}.", months=names))
        return
    extra_periods = []
    for kind, label in FORMAT_LABELS.items():
        extra = periods.get(kind, set()) - shared
        if extra:
            extra_periods.append(f"{t(label)}: {', '.join(season_label(month) for month in sorted(extra))}")
    if extra_periods:
        st.caption(" · ".join(extra_periods))


def format_bars(rows):
    """Render two labelled proportions on a shared 0–100 scale."""
    markup = []
    for kind, rate, detail in rows:
        mode = t(FORMAT_LABELS[kind])
        label = f"{mode} · {percent(rate)} · {detail}" if pd.notna(rate) else f"{mode} · {detail}"
        bar = (
            f'<meter class="report-format-{kind}" min="0" max="100" value="{rate}" aria-label="{escape(label)}"></meter>'
            if pd.notna(rate) else '<div class="report-format-missing" aria-hidden="true"></div>'
        )
        markup.append(f"<div class='report-format-label'>{escape(label)}</div>{bar}")
    st.html(
        '<div class="report-format-bars">' + "".join(markup)
        + '<div class="report-format-axis" aria-hidden="true"><span>0%</span><span>50%</span><span>100%</span></div></div>',
    )


def metrics(items):
    # Keep pairs together so even-sized metric sets reflow as 4, 2 or 1 columns.
    with st.grid(columns=2, min_column_width=344, gap="small"):
        for index in range(0, len(items), 2):
            with st.container(height="stretch"):
                with st.grid(columns=2, min_column_width=145, gap="small"):
                    for label, value, help_text in items[index:index + 2]:
                        st.metric(t(label), value, help=t(help_text), border=True,
                                  icon=METRIC_ICONS.get(label), height="stretch")


def remembered_filter(key, default=None):
    return st.session_state.get(f"_remembered_{key}", default)


def remember_filter(key):
    set_filter(key, st.session_state[key])


def set_filter(key, value):
    st.session_state[f"_remembered_{key}"] = value


def analysis_tabs(labels, key, *, default=None):
    initial = remembered_filter(key) or default or labels[0]
    if initial not in labels:
        initial = default or labels[0]
    translations = {t(label): label for label in labels}
    if st.session_state.get(key) != t(initial):
        st.session_state[key] = t(initial)

    def remember_tab():
        set_filter(key, translations[st.session_state[key]])

    tabs = st.tabs(list(translations), key=key, default=t(initial), on_change=remember_tab)
    return next((label, tab) for label, tab in zip(labels, tabs) if tab.open)


def select_filter(label, options, *, key, format_func=str, default=None, width=200, disabled=False, help=None):
    index = options.index(default) if default in options else 0
    widget_options = ["" if option is None else option for option in options]
    default_value = widget_options[index] if widget_options else None
    value = remembered_filter(key, default_value)
    if value not in widget_options:
        value = default_value
    set_filter(key, value)
    # Streamlit serializes selectbox choices by display label, which changes with the locale.
    widget_key = f"{key}_widget_{language()}"
    if widget_options and widget_key not in st.session_state:
        index = widget_options.index(value)
    elif widget_key in st.session_state and st.session_state[widget_key] != value:
        st.session_state[widget_key] = value
        index = 0

    def remember_choice():
        set_filter(key, st.session_state[widget_key])

    result = st.selectbox(
        t(label), widget_options, index=index, key=widget_key, width=width,
        format_func=lambda value: t(format_func(None if value == "" else value)),
        disabled=disabled, help=t(help) if help else None, on_change=remember_choice,
    )
    return None if result == "" else result


def season_filter(months, key, *, historical=True, preferred=None):
    months = sorted(months, reverse=True)
    options = [None, *months] if historical or not months else months
    return select_filter(
        "Temporada", options, key=key, format_func=season_label, width=190,
        default=None if historical else preferred or preferred_season(months),
        disabled=not months,
        help="Meses observados. Elegir un mes pasado no garantiza que esté completo.",
    )


def reset_profile_filters(key, suffix="reset"):
    st.button(t("Restablecer filtros"), key=f"{key}_{suffix}", icon=":material/restart_alt:", type="tertiary",
              on_click=clear_profile_filters, args=(key,))


def clear_profile_filters(key):
    for field in ("month", "format", "metric", "th"):
        st.session_state.pop(f"_remembered_{key}_{field}", None)


def current_season_notice(month):
    if month == current_season():
        st.caption(t("Temporada en curso: los resultados y el volumen pueden cambiar con nuevas capturas."))


def selection_note(month, war_type, sample=None):
    mode = {"cwl": "CWL", "normal": "Guerras normales"}.get(war_type, "Todas las modalidades")
    st.caption(" · ".join(part for part in (season_label(month), t(mode), sample) if part))


def filters(months, key, *, fixed=None, collapsible=False):
    format_key = f"{key}_format"
    month_key = f"{key}_month"
    panel = st.expander(t("Filtros"), expanded=True, type="compact") if collapsible else st.container()
    with panel, st.container(horizontal=True, vertical_alignment="bottom"):
        month = season_filter(months, month_key)
        if fixed is None:
            war_type = select_filter(
                "Modalidad", [None, *WAR_TYPES], key=format_key, width=135,
                format_func=lambda value: WAR_TYPES.get(value, "Todas"),
            )
        else:
            war_type = None if fixed == "all" else fixed
        reset_profile_filters(key)
    current_season_notice(month)
    return month, war_type


def chart(fig, alt, *, key, height=310):
    for axis in (fig.layout.xaxis, fig.layout.yaxis):
        if axis.title.text:
            axis.title.text = t(axis.title.text)
    for trace in fig.data:
        if trace.name:
            trace.name = t(trace.name)
        if isinstance(trace.hovertemplate, str):
            trace.hovertemplate = t(trace.hovertemplate)
        if trace.type == "heatmap" and trace.colorbar.title.text:
            trace.colorbar.title.text = t(trace.colorbar.title.text)
    fig.update_layout(
        template="plotly_dark",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font={"family": "Source Sans, Arial, sans-serif", "color": "#F6EEE8", "size": 13},
        hoverlabel={"bgcolor": "#211a16", "bordercolor": "#78583e", "font": {"color": "#fff4ea", "size": 14}},
        separators=number_separators(),
        margin={"l": 8, "r": 8, "t": 12, "b": 8},
        legend={"title_text": "", "orientation": "h", "x": 0, "xanchor": "left", "y": 1.02, "yanchor": "bottom",
                "itemclick": False, "itemdoubleclick": False},
    )
    fig.update_xaxes(gridcolor="#302722", automargin=True)
    fig.update_yaxes(gridcolor="#302722", automargin=True)
    st.plotly_chart(
        fig, key=key, height=height, theme=None,
        config={"displayModeBar": False, "scrollZoom": False}, alt=t(alt),
    )


def season_axis(fig, values):
    months = sorted(set(values))
    # Keep the latest label and leave room for every visible tick on narrow plots.
    step = max(1, ceil((len(months) - 1) / 4))
    ticks = months[::-step][::-1]
    fig.update_xaxes(
        title_text=None, type="category", categoryorder="array", categoryarray=months,
        tickmode="array", tickvals=ticks, ticktext=[short_season_label(month) for month in ticks], tickangle=0,
    )


def war_chart(frame, *, x, y, labels, kind="bar", hover_data=None):
    data = frame.assign(war_type=frame["war_type"].map(WAR_TYPES))
    options = dict(x=x, y=y, color="war_type", color_discrete_map=COLORS, labels=labels, hover_data=hover_data,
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
        season_axis(fig, data["month"].dropna())
    return fig


def heatmap(frame, value, label, key):
    if frame.empty:
        st.info(t("No hay ataques con ambos niveles de ayuntamiento registrados."))
        return
    levels = sorted({int(th) for th in [*frame["attacker_th"], *frame["defender_th"]]})
    matrix = frame.pivot(index="attacker_th", columns="defender_th", values=value)
    samples = frame.pivot(index="attacker_th", columns="defender_th", values="attacks")
    matrix = matrix.reindex(index=levels, columns=levels)
    samples = samples.reindex(index=levels, columns=levels)
    if "sample" in frame and value != "attacks":
        eligible = frame.pivot(index="attacker_th", columns="defender_th", values="sample")
        eligible = eligible.reindex(index=levels, columns=levels)
        channels = [samples.to_numpy(), eligible.to_numpy()]
        if label == "Triples (%)" and "triples" in frame:
            triples = frame.pivot(index="attacker_th", columns="defender_th", values="triples")
            channels.append(triples.reindex(index=levels, columns=levels).to_numpy())
            sample_hover = "%{customdata[2]:,.0f} de %{customdata[1]:,.0f} ataques puntuados fueron triples"
        else:
            sample_hover = "Muestra: %{customdata[1]:,.0f} válidos de %{customdata[0]:,.0f} ataques"
        customdata = np.dstack(channels)
    else:
        customdata = samples.to_numpy()
        sample_hover = "Muestra: %{customdata:,.0f} ataques"
    names = [f"TH {level}" for level in levels]
    bounds = {"Triples (%)": 100, "Estrellas medias": 3, "Destrucción media (%)": 100}
    fixed_scale = dict(zmin=0, zmax=bounds[label]) if label in bounds else {}
    fig = go.Figure(go.Heatmap(
        x=names, y=names, z=matrix.to_numpy(), customdata=customdata,
        colorscale=[[0, "#36221A"], [0.5, "#B75316"], [1, "#FFD09A"]],
        colorbar={"title": label}, xgap=2, ygap=2,
        **fixed_scale,
        hovertemplate=(
            t("%{y} atacante contra %{x}<br>")
            + f"{t(label)}: %{{z:,.1f}}<br>{t(sample_hover)}<extra></extra>"
        ),
    ))
    fig.update_xaxes(title_text="Ayuntamiento defensor", type="category", showgrid=False)
    fig.update_yaxes(title_text="Ayuntamiento atacante", type="category", showgrid=False)
    chart(fig, t("{metric} por nivel de ayuntamiento atacante y defensor", metric=t(label)), key=key, height=370)


def stars_chart(attacks, key):
    stars = attacks.dropna(subset=["stars"]).groupby(
        ["stars", "war_type"], as_index=False,
    )["attacks"].sum()
    if stars.empty:
        st.info(t("No hay ataques con estrellas registradas."))
        return
    bins = pd.MultiIndex.from_product(
        [range(4), stars["war_type"].unique()], names=["stars", "war_type"],
    )
    stars = stars.set_index(["stars", "war_type"]).reindex(bins, fill_value=0).reset_index()
    stars["sample"] = stars.groupby("war_type")["attacks"].transform("sum")
    fig = war_chart(stars, x="stars", y="attacks", labels={"stars": "Estrellas", "attacks": "Ataques"})
    fig.for_each_trace(lambda trace: trace.update(
        customdata=stars.loc[stars["war_type"].map(WAR_TYPES).eq(trace.name), "sample"],
        text=["0" if count == 0 else "" for count in trace.y],
        textposition="outside",
        hovertemplate=t("%{{x}} estrellas · {mode}<br>%{{y:,.0f}} de %{{customdata:,.0f}} ataques puntuados<extra></extra>",
                        mode=t(trace.name))
    ))
    fig.update_xaxes(dtick=1, range=[-0.5, 3.5])
    chart(fig, "Distribución de estrellas en los ataques registrados", key=key)


def paired_counts(counts, totals):
    return [
        "—" if pd.isna(count) and pd.isna(total) else f"{number(count)}/{number(total)}"
        for count, total in zip(counts, totals)
    ]


def attacks_column():
    return st.column_config.TextColumn(help=t("Ataques usados / disponibles. «—» indica que no hay dato."),
                                       width=76, alignment="right")


def badge_table_data(frame, column):
    assets = table_badges(frame[column])
    data = frame.assign(**{column: frame[column].map(assets).fillna(SHIELD_DATA)})
    config = {column: st.column_config.ImageColumn(t(column), width=58, help=t("Escudo conservado en el catálogo de clanes."))}
    return data, config


def public_table(frame, *, alt, column_config=None, **options):
    numeric = frame.select_dtypes(include="number").columns
    formatter = {}
    config = dict(column_config or {})
    for column in numeric:
        decimals = 2 if (
            "(%)" in column or "media" in column.lower() or "por ataque" in column.lower()
            or "por guerra" in column.lower() or "Variación" in column or "Defensa (estrellas)" == column
        ) else 0
        formatter[t(column)] = lambda value, digits=decimals: number(value, digits)
        config.setdefault(column, st.column_config.NumberColumn(alignment="right"))
    if "column_order" in options:
        options["column_order"] = [t(column) for column in options["column_order"]]
    categories = [column for column in ("Modalidad", "Resultado") if column in frame]
    display = frame.assign(**{column: frame[column].map(t, na_action="ignore") for column in categories}).rename(columns=t)
    st.dataframe(
        display.style.format(formatter, na_rep="—"), hide_index=True, alt=t(alt),
        column_config={t(column): definition for column, definition in config.items()}, **options,
    )


def profile_table(frame, *, page, tag_column, key, alt, badge_column=None, query_params=None,
                  leading_columns=None, column_config=None, show_tag=True):
    tags = tuple(frame[tag_column])
    action_key = f"{key}_action"

    def open_profile():
        click = st.session_state[action_key]
        st.switch_page(page, query_params={"tag": tags[click.row], **(query_params or {})})

    visible = frame if show_tag else frame.drop(columns=tag_column)
    data = visible.assign(Perfil=t("Abrir"))
    column_config = dict(column_config or {})
    if badge_column:
        data, badge_config = badge_table_data(data, badge_column)
        column_config.update(badge_config)
    column_config["Perfil"] = st.column_config.ButtonColumn(
        t("Perfil"), on_click=open_profile, key=action_key, pinned=True, width=62,
    )
    identity_columns = 2 if badge_column else 1
    leading = list(leading_columns or visible.columns[:identity_columns])
    public_table(
        data, height=315 if len(data) > 8 else "auto", key=key, alt=alt,
        column_order=[*leading, "Perfil", *[column for column in visible if column not in leading]],
        column_config=column_config,
    )


def search_panel(snapshot: Path, pages, *, key, compact=False, on_select=None):
    """Offer up to 15 matches per entity type; tags deep-link to profiles."""
    with st.form(f"{key}_form", border=False):
        with st.container(horizontal=not compact, vertical_alignment="bottom"):
            term = st.text_input(t("Nombre o tag"), placeholder=t("Ej. #2YLGR8P88"), max_chars=80, key=f"{key}_term",
                                 width="stretch")
            submitted = st.form_submit_button(t("Buscar"), icon=":material/search:", width="stretch" if compact else "content")
    recent_key = f"{key}_recent"
    recent = st.session_state.get(recent_key, [])

    def retry(query):
        st.session_state[f"{key}_term"] = query
        st.session_state[f"{key}_submitted"] = query

    if submitted:
        st.session_state[f"{key}_submitted"] = term.strip()
    term = st.session_state.get(f"{key}_submitted")
    if on_select is None and not compact and recent:
        with st.container(horizontal=True, vertical_alignment="center"):
            st.caption(t("Búsquedas recientes"))
            for index, previous in enumerate(recent):
                st.button(plain_markdown(previous), key=f"{key}_recent_{index}", on_click=retry, args=(previous,))
    if term is None:
        return
    if len(term.lstrip("#")) < 2:
        st.info(t("Escribe al menos dos caracteres o un tag completo."))
        return
    with st.spinner(t("Buscando en el histórico…")):
        matches = [
            (kind, row)
            for kind in pages
            for row in load(search_entities, snapshot, kind, term, dev_activation_enabled())
        ]
    if not matches:
        st.info(t("No encontramos coincidencias en nuestro histórico. Revisa el tag o prueba con otro nombre."))
        st.caption(t("Un clan o jugador puede existir en el juego sin aparecer aquí. El catálogo crece con las próximas capturas."))
        return
    if on_select is not None:
        with st.container(height=248 if len(matches) > 4 else "content", border=False):
            for _, row in matches:
                st.button(f"{plain_markdown(row['name'])} · {plain_markdown(row['tag'])}",
                          key=f"{key}_select_{row['tag']}", on_click=on_select, args=(row["tag"],), width="stretch")
        return
    if not compact:
        st.session_state[recent_key] = [term, *[previous for previous in recent if previous != term]][:4]
    if not compact and len(matches) > 1:
        for kind, page in pages.items():
            rows = [row for entity_kind, row in matches if entity_kind == kind]
            if not rows:
                continue
            is_clan = kind == "clan"
            columns = ["badge_url", "name", "tag", "level", "wars"] if is_clan else ["name", "tag", "level", "wars"]
            data = pd.DataFrame(rows, columns=columns).rename(columns={
                "badge_url": "Escudo", "name": "Clan" if is_clan else "Jugador", "tag": "Tag",
                "level": "Nivel del clan" if is_clan else "TH registrado", "wars": "Guerras",
            })
            label = "Clanes encontrados" if is_clan else "Jugadores encontrados"
            st.subheader(t(label), anchor=False)
            profile_table(
                data, page=page, tag_column="Tag", key=f"{key}_{kind}_results",
                alt=t("{profiles}, con su tag, nivel y guerras registradas", profiles=t(label)),
                badge_column="Escudo" if is_clan else None,
            )
        return

    by_option = {(kind, row["tag"]): row for kind, row in matches}
    labels = {
        (kind, row["tag"]): f"{row['name']} · {row['tag']}"
        + (f" · {t('Clan' if kind == 'clan' else 'Jugador')}" if len(pages) > 1 else "")
        + f" · {count_label(row['wars'], 'guerra', 'guerras')}"
        for kind, row in matches
    }
    kind, tag = st.selectbox(
        t("Resultados"), list(by_option), format_func=labels.__getitem__, key=f"{key}_result",
    )
    selected = by_option[kind, tag]
    if kind == "clan":
        clan_badge(selected["name"], selected["badge_url"], width=44)
    elif kind == "player" and selected["level"] is not None:
        town_hall_badge(selected["level"], help="Nivel de ayuntamiento en el catálogo histórico.")
    if st.button(t("Abrir perfil"), icon=":material/arrow_forward:", key=f"{key}_open"):
        st.switch_page(pages[kind], query_params={"tag": tag})


def explorer_search(snapshot, kind, page, *, key):
    search_panel(snapshot, {kind: page}, key=key)
    if not st.session_state.get(f"{key}_submitted"):
        examples = load(explorer_examples, snapshot, kind)
        if examples:
            st.subheader(t("Prueba con un perfil del histórico"), anchor=False)
            with st.container(key="report_shortcuts"):
                with st.grid(columns=2, min_column_width=235, gap="small"):
                    for row in examples:
                        st.page_link(page, label=f"{plain_markdown(row['name'])} · {plain_markdown(row['tag'])}",
                                     icon=":material/arrow_forward:", width="stretch",
                                     query_params={"tag": row["tag"]})


def selected_tag():
    value = st.query_params.get("tag", "").strip()
    return f"#{value.lstrip('#').upper()}" if value else None
