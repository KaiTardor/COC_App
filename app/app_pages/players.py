"""Explore observed player performance and compare like-for-like attacks."""

import pandas as pd
import plotly.express as px
import streamlit as st

from app.filter_labels import season_label, short_season_label
from app.i18n import t
from app.queries.analysis import MIN_PEER_ATTACKS, peer_triples
from app.queries.profiles import attack_breakdown, entity_profile, history_months, player_attack_history, player_defense, player_record
from app.ui import (
    ORANGE, WAR_TYPES, analysis_tabs, attacks_column, badge_table_data, chart, count_label, explorer_search,
    filters, heading, load, metrics, number, paired_counts, percent,
    comparison_periods, format_bars, profile_heading, profile_table, public_table, ratio, reset_profile_filters,
    select_filter, selected_tag, selection_note, set_filter, snapshot_context, stars_chart, war_chart,
)
from app.view_links import PLAYER_TABS, apply_profile_link, share_profile


def render_summary(history, record):
    totals = record.sum(numeric_only=True, min_count=1)
    usage = record.dropna(subset=["attacks_used", "attacks_available"])
    used = usage["attacks_used"].sum()
    available = usage["attacks_available"].sum()
    metrics([
        ("Ataques usados", percent(ratio(used, available, 100)),
         "Ataques utilizados entre los disponibles en las guerras registradas."),
        ("Estrellas por ataque", number(ratio(totals.attack_stars, totals.scored_attacks), 2),
         "Media de estrellas entre los ataques puntuados."),
        ("Triples", percent(ratio(totals.triples, totals.scored_attacks, 100)),
         "Ataques de tres estrellas entre los ataques puntuados."),
    ])
    if available > 0:
        st.caption(t("{used} de {available} ataques usados.", used=number(used), available=number(available)))
    if pd.notna(totals.scored_attacks) and totals.scored_attacks > 0:
        st.caption(t("{triples} de {sample} ataques fueron triples.", triples=number(totals.triples),
                     sample=number(totals.scored_attacks)))
    st.header(t("Evolución por temporada"), anchor=False)
    st.caption(t("Histórico de la modalidad seleccionada."))
    has_usage = history["attacks_used"].notna() & history["attacks_available"].notna()
    trend = history.assign(
        month=history["month"].astype(str).str[:7],
        used=history["attacks_used"].where(has_usage),
        available=history["attacks_available"].where(has_usage),
    ).groupby(["month", "war_type"], as_index=False)[
        ["scored_attacks", "attack_stars", "triples", "used", "available"]
    ].sum(min_count=1)
    trend = trend.assign(
        average=lambda frame: frame["attack_stars"] / frame["scored_attacks"].where(frame["scored_attacks"].gt(0)),
        rate=lambda frame: 100 * frame["triples"] / frame["scored_attacks"].where(frame["scored_attacks"].gt(0)),
        usage=lambda frame: 100 * frame["used"] / frame["available"].where(frame["available"].gt(0)),
    )
    if not trend["scored_attacks"].gt(0).any():
        st.info(t("No hay ataques puntuados para esta selección."))
    trend["period"] = trend["month"].map(season_label)
    with st.grid(columns=3, min_column_width=250, gap="medium"):
        for value, label, maximum, sample, hover in (
            ("average", "Estrellas por ataque", 3, ["scored_attacks"],
             "%{y:,.2f} estrellas por ataque · %{customdata[1]:,.0f} ataques"),
            ("rate", "Tasa de triples", 100, ["scored_attacks", "triples"],
             "%{customdata[2]:,.0f} de %{customdata[1]:,.0f} ataques fueron triples"),
            ("usage", "Uso de ataques", 100, ["used", "available"],
             "%{customdata[1]:,.0f} de %{customdata[2]:,.0f} ataques usados"),
        ):
            if not trend[value].notna().any():
                continue
            with st.container():
                st.subheader(t(label), anchor=False)
                fig = war_chart(trend, x="month", y=value, labels={"month": "Temporada", value: label}, kind="line")
                for trace in fig.data:
                    rows = trend[trend["war_type"].map(WAR_TYPES).eq(trace.name)]
                    trace.update(customdata=rows[["period", *sample]].to_numpy(),
                                 hovertemplate=f"{t(trace.name)} · %{{customdata[0]}}<br>{t(hover)}<extra></extra>")
                fig.update_yaxes(range=[0, maximum], ticksuffix="%" if maximum == 100 else "")
                chart(fig, t("Evolución de {metric} con tamaño de muestra", metric=t(label).lower()),
                      key=f"player_trend_{value}", height=245)
    with st.expander(t("Muestra y uso de ataques por temporada")):
        summary = pd.DataFrame({
            "Temporada": trend["month"].map(short_season_label),
            "Ataques": paired_counts(trend["used"], trend["available"]),
            "Estrellas por ataque": trend["average"], "Triples (%)": trend["rate"],
            "Ataques puntuados": trend["scored_attacks"],
        })
        if trend["war_type"].nunique() > 1:
            summary.insert(1, "Modalidad", trend["war_type"].map(WAR_TYPES))
        public_table(
            summary, column_config={"Ataques": attacks_column()},
            alt="Estrellas, triples, muestra y uso de ataques del jugador por temporada",
        )


def render_offense(attacks, key):
    st.header(t("Rendimiento frente a cada ayuntamiento"), anchor=False)
    rivals = attacks.dropna(subset=["attacker_th", "defender_th", "stars"]).assign(
        star_total=lambda frame: frame["stars"] * frame["attacks"],
        triples=lambda frame: frame["attacks"].where(frame["stars"].eq(3), 0),
    )
    if rivals.empty:
        st.info(t("No hay cruces con ambos ayuntamientos y estrellas registradas."))
        return
    own_levels = sorted(int(level) for level in rivals["attacker_th"].unique())
    level = select_filter("Ayuntamiento atacante observado", own_levels, key=f"{key}_th", default=own_levels[-1])
    rivals = rivals[rivals["attacker_th"].eq(level)].groupby("defender_th", as_index=False)[
        ["star_total", "attacks", "triples"]
    ].sum()
    rivals["average"] = rivals["star_total"] / rivals["attacks"]
    rivals["rate"] = 100 * rivals["triples"] / rivals["attacks"]
    rivals["defender_th"] = rivals["defender_th"].map(lambda value: f"TH {int(value)}")
    if len(rivals) == 1:
        rival = rivals.iloc[0]
        with st.container(border=True):
            st.markdown(f"**{t('Ayuntamiento rival')} · {rival['defender_th']}**")
            st.write(t(
                "{stars} estrellas por ataque · {rate} de triples · {attacks}",
                stars=number(rival["average"], 2), rate=percent(rival["rate"]),
                attacks=count_label(rival["attacks"], "ataque", "ataques"),
            ))
            st.caption(t("{triples} de {sample} ataques fueron triples.",
                         triples=number(rival["triples"]), sample=number(rival["attacks"])))
        return level
    fig = px.bar(
        rivals, x="average", y="defender_th", orientation="h", custom_data=["attacks", "triples"],
        labels={"defender_th": "Ayuntamiento rival", "average": "Estrellas por ataque"},
        color_discrete_sequence=[ORANGE],
    )
    fig.update_traces(
        hovertemplate="%{y} · %{x:,.2f} estrellas por ataque<br>%{customdata[1]:,.0f} de %{customdata[0]:,.0f} ataques fueron triples<extra></extra>",
    )
    fig.update_xaxes(range=[0, 3])
    fig.update_yaxes(autorange="reversed")
    chart(fig, "Estrellas medias del jugador por ayuntamiento rival para su nivel seleccionado",
          key="player_rivals", height=max(170, 90 + 28 * len(rivals)))
    public_table(
        rivals[["defender_th", "average", "rate", "attacks"]].rename(columns={
            "defender_th": "Ayuntamiento rival", "attacks": "Muestra",
            "average": "Estrellas por ataque", "rate": "Triples (%)",
        }), alt="Resultados y muestra por ayuntamiento defensor",
    )
    return level


def render_defense(snapshot, tag, date, war_type, record, totals):
    st.header(t("Defensa"), anchor=False)
    defended = record["max_stars_conceded"].notna()
    data = load(player_defense, snapshot, tag, date, war_type)
    if data.empty:
        if not record["recorded_defenses"].gt(0).any():
            st.info(t("No hay ataques defensivos capturados para esta selección."))
            return
        st.info(t("Hay defensas registradas, pero no se dispone del nivel del atacante."))
    else:
        st.subheader(t("¿Cuánto daño recibió según el nivel rival?"), anchor=False)
        data["th"] = data["attacker_th"].map(lambda level: f"TH {level}")
        with st.grid(columns=2, min_column_width=305, gap="medium"):
            for value, sample, label, maximum in (
                ("stars", "scored", "Estrellas recibidas", 3),
                ("destruction", "measured", "Destrucción recibida (%)", 100),
            ):
                with st.container():
                    st.subheader(t(label), anchor=False)
                    fig = px.bar(data, x="th", y=value, custom_data=[sample], color_discrete_sequence=[ORANGE],
                                 labels={"th": "Ayuntamiento atacante", value: label})
                    fig.update_traces(hovertemplate="%{x} · %{y:,.2f}<br>%{customdata[0]:,.0f} defensas con dato<extra></extra>")
                    fig.update_yaxes(range=[0, maximum], ticksuffix="%" if maximum == 100 else "")
                    chart(fig, t("{metric} y muestra por ayuntamiento atacante", metric=t(label)), key=f"player_defense_{value}", height=245)
    metrics([
        ("Ataques recibidos", number(totals.recorded_defenses), "Ataques rivales con captura individual."),
        ("Triples concedidos", number(totals.triples_conceded), "Triples registrados en las defensas."),
        ("Peor defensa media", number(record["max_stars_conceded"].mean(), 2), "Media del máximo de estrellas concedidas en cada guerra con defensa puntuada."),
        ("Guerras puntuadas", number(defended.sum()), "Guerras con al menos una defensa con estrellas registradas."),
    ])
    defense = record.assign(
        month=record["month"].astype(str).str[:7], war_type=record["war_type"].map(WAR_TYPES),
    ).groupby(["month", "war_type"], as_index=False).agg(
        sample=("max_stars_conceded", "count"), average=("max_stars_conceded", "mean"),
        defenses=("recorded_defenses", "sum"), triples=("triples_conceded", "sum"),
    )
    public_table(
        defense.assign(month=defense["month"].map(short_season_label)).drop(
            columns="war_type" if war_type else [],
        ).rename(columns={
            "month": "Temporada", "war_type": "Modalidad", "sample": "Guerras con defensa puntuada",
            "average": "Peor defensa media (estrellas)", "defenses": "Ataques recibidos", "triples": "Triples concedidos",
        }), alt="Defensa histórica del jugador y tamaño de muestra por temporada y modalidad",
    )


def render_comparison(snapshot, tag, date, record):
    st.header(t("CWL frente a guerras normales"), anchor=False)
    comparison_periods(record)
    rows = []
    samples = []
    for kind in WAR_TYPES:
        group = record[record["war_type"].eq(kind)]
        if group.empty:
            rows.append((kind, None, t("Sin participaciones capturadas en este formato.")))
            continue
        totals = group[["triples", "scored_attacks"]].sum(min_count=1)
        sample = totals["scored_attacks"]
        samples.append(sample)
        count = count_label(len(group), "guerra", "guerras")
        detail = (
            t("{triples} de {sample} ataques fueron triples.", triples=number(totals["triples"]), sample=number(sample))
            if pd.notna(sample) and sample > 0 else t("Sin ataques puntuados")
        )
        rows.append((kind, ratio(totals["triples"], sample, 100), f"{detail} · {count}"))
    format_bars(rows)
    if len(samples) < 2:
        st.caption(t("El jugador solo tiene participaciones registradas en una modalidad para esta selección."))
    elif any(pd.notna(sample) and sample < 10 for sample in samples):
        st.caption(t("Una de las muestras tiene menos de 10 ataques puntuados. La diferencia es descriptiva."))
    else:
        st.caption(t("Los cruces de ayuntamiento y la cobertura pueden variar entre modalidades."))
    st.caption(t("El histórico de guerras normales tiene mucho menos detalle individual que el de CWL."))

    st.header(t("Referencia de ataques equivalentes"), anchor=False)
    st.caption(t(
        "Mismo ayuntamiento atacante y defensor, modalidad, temporada y división registrada. "
        "Se excluye al jugador de la referencia y cada cruce necesita {count} ataques de al menos tres jugadores.",
        count=number(MIN_PEER_ATTACKS),
    ))
    with st.spinner(t("Buscando ataques comparables…")):
        benchmark = load(peer_triples, snapshot, tag, date, None)
    if not benchmark:
        st.info(t("No hay ataques del jugador con ambos ayuntamientos y estrellas registradas."))
        return
    comparison = []
    for row in benchmark:
        matched = row["matched"]
        comparison.append({
            "Modalidad": WAR_TYPES[row["war_type"]],
            "Ataques comparables": f"{number(matched)}/{number(row['total'])}", "Ataques de referencia": row["peers"],
            "Triples del jugador (%)": ratio(row["own_triples"], matched, 100) if matched >= 5 else None,
            "Triples de referencia (%)": ratio(row["peer_triples"], matched, 100) if matched >= 5 else None,
        })
    public_table(
        pd.DataFrame(comparison),
        column_config={"Ataques comparables": st.column_config.TextColumn(help=t("Ataques comparables / ataques del jugador."))},
        alt="Tasa de triples del jugador frente a una referencia ponderada por sus cruces, con muestras de ambos grupos",
    )
    st.caption(t("Las tasas reflejan solo los cruces emparejados y requieren al menos cinco ataques comparables del jugador."))


def render_history(snapshot, tag, date, war_type, record):
    st.header(t("Historial de participación"), anchor=False)
    clans = record.dropna(subset=["clan_tag"]).groupby(
        ["clan_badge", "clan", "clan_tag"], dropna=False,
    ).size().reset_index(name="Guerras")
    if not clans.empty:
        st.subheader(t("Clanes con los que participó"), anchor=False)
        profile_table(
            clans.rename(columns={"clan_badge": "Escudo", "clan": "Clan", "clan_tag": "Tag"}),
            page="app_pages/clans.py", tag_column="Tag", key="player_clans",
            alt="Clanes históricos del jugador, número de participaciones y acceso a sus perfiles",
            badge_column="Escudo", show_tag=False,
        )
    history = pd.DataFrame({
        "Escudo": record["clan_badge"], "Clan": record["clan"],
        "Temporada": record["month"].astype("string").str[:7].map(short_season_label, na_action="ignore"),
        "TH observado": record["th"], "Ataques": paired_counts(record["attacks_used"], record["attacks_available"]),
    })
    if war_type is None:
        history["Modalidad"] = record["war_type"].map(WAR_TYPES)
    if record["round_number"].notna().any():
        history["Ronda"] = record["round_number"]
    history, column_config = badge_table_data(history, "Escudo")
    public_table(
        history, height=315, column_config={**column_config, "Ataques": attacks_column()},
        alt="Participación por guerra, con escudo del clan, ayuntamiento y uso de ataques",
    )
    detail = st.expander(t("Ataques individuales capturados"), on_change="rerun", key="player_attack_history")
    if detail.open:
        with detail:
            attacks = load(player_attack_history, snapshot, tag, date, war_type)
            if attacks.empty:
                st.info(t("No se capturaron ataques individuales para esta selección."))
            else:
                individual = attacks.assign(
                    month=attacks["month"].map(short_season_label), war_type=attacks["war_type"].map(WAR_TYPES),
                ).drop(columns="war_type" if war_type else []).rename(columns={
                    "month": "Temporada", "war_type": "Modalidad", "attacker_th": "TH propio",
                    "defender_th": "TH rival", "rival": "Rival", "stars": "Estrellas", "destruction_pct": "Destrucción (%)",
                })
                public_table(individual, alt="Hasta 250 ataques individuales del jugador con rival, estrellas y destrucción", height=315)


snapshot = snapshot_context()
tag = selected_tag()
if not tag:
    heading("Explorador de jugadores", "Busca un jugador para revisar sus ataques, defensas y clanes registrados.", ":material/person_search:")
    explorer_search(snapshot, "player", "app_pages/players.py", key="player_search")
    st.stop()

profiles = load(entity_profile, snapshot, "player", tag)
if not profiles:
    st.warning(t("Este tag no aparece en el histórico de jugadores."))
    explorer_search(snapshot, "player", "app_pages/players.py", key="player_retry_search")
    st.stop()

profile = profiles[0]
if st.query_params.get("origen") == "rankings":
    st.page_link("app_pages/rankings.py", label=t("Volver a Rankings"), icon=":material/arrow_back:")
share = profile_heading(snapshot, "player", profile["player_name"] or tag, tag, level=profile["town_hall_level"])
months = load(history_months, snapshot, "player", tag)
if months:
    st.caption(t("Último mes observado: {month}", month=season_label(months[0])))
section_key = f"player_section_{tag}"
filter_key = f"player_filters_{tag}"
apply_profile_link(section_key, filter_key, PLAYER_TABS)
section, tab = analysis_tabs(list(PLAYER_TABS.values()), section_key)
with tab:
    month, war_type = filters(months, filter_key, fixed="all" if section == "Comparativas" else None, collapsible=True)
    date = f"{month}-01" if month else None
    if section != "Ataque":
        share_profile(share, "jugadores", tag, section, month, war_type)
    with st.spinner(t("Cargando la participación del jugador…")):
        record = load(player_record, snapshot, tag, date, war_type)

    selection_note(month, war_type, count_label(len(record), "guerra", "guerras"))
    if record.empty:
        if section == "Ataque":
            share_profile(share, "jugadores", tag, section, month, war_type)
        st.info(t("No hay participaciones registradas para este jugador en la selección."))
        reset_profile_filters(filter_key, "empty")
        st.stop()

    if section == "Resumen":
        history = load(player_record, snapshot, tag, None, war_type) if date else record
        render_summary(history, record)
        st.subheader(t("Distribución de ataques de 0 a 3 estrellas"), anchor=False)
        stars_chart(load(attack_breakdown, snapshot, "player", tag, date, war_type), "player_stars")
        st.button(t("Ver detalle de ataque"), on_click=set_filter, args=(section_key, "Ataque"))
    elif section == "Ataque":
        with st.spinner(t("Cargando los enfrentamientos individuales…")):
            level = render_offense(load(attack_breakdown, snapshot, "player", tag, date, war_type), filter_key)
        share_profile(share, "jugadores", tag, section, month, war_type, ataque=level)
    elif section == "Defensa":
        render_defense(snapshot, tag, date, war_type, record, record.sum(numeric_only=True, min_count=1))
    elif section == "Comparativas":
        render_comparison(snapshot, tag, date, record)
    else:
        render_history(snapshot, tag, date, war_type, record)
