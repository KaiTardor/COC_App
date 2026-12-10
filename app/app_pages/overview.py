"""What the historical sample contains and where it has attack detail."""

import streamlit as st

from app.filter_labels import current_season, season_label, short_season_label
from app.i18n import t
from app.queries.analysis import normal_war_coverage
from app.queries.overview import attack_distribution, global_metrics, monthly_attacks, monthly_wars, town_hall_counts
from app.ui import (
    chart, filters, heading, heatmap, load, metrics, number, percent, public_table,
    ratio, snapshot_context, stars_chart, war_chart,
)


def select(frame, month, war_type):
    if month:
        frame = frame[frame["month"] == month]
    if war_type:
        frame = frame[frame["war_type"] == war_type]
    return frame


heading(
    "Cobertura de datos",
    "Guerras, ataques y temporadas observados por el proyecto. El histórico no representa a todo Clash of Clans.",
    ":material/monitoring:",
)
snapshot = snapshot_context()
with st.spinner(t("Cargando la cobertura del histórico…")):
    catalog = load(global_metrics, snapshot)
    wars = load(monthly_wars, snapshot).to_pandas()
    attacks = load(monthly_attacks, snapshot).to_pandas()

available_months = sorted(set(wars["month"].dropna()) | set(attacks["month"].dropna()), reverse=True)
st.subheader(t("Catálogo histórico"), anchor=False)
with st.container(horizontal=True, gap="medium"):
    st.caption(t("**{clans}** clanes · **{players}** jugadores",
                 clans=number(catalog["clans"]), players=number(catalog["players"])))
    st.caption(t("**{wars}** guerras · **{attacks}** ataques",
                 wars=number(catalog["total_wars"]), attacks=number(catalog["attacks"])))
    st.caption(t("**{months}** meses observados", months=number(len(available_months))))
st.subheader(t("Cobertura de la selección"), anchor=False)
month, war_type = filters(available_months, "coverage")
wars, attacks = select(wars, month, war_type), select(attacks, month, war_type)
war_count = wars["wars"].sum() if month else catalog[f"{war_type or 'total'}_wars"]
metrics([
    ("Guerras observadas", number(war_count), "Cada guerra se cuenta una vez por modalidad."),
    ("Ataques con detalle", number(attacks["attacks"].sum()), "Ataques individuales recuperados dentro del filtro."),
])
if not month and current_season() in set(wars["month"].dropna()) | set(attacks["month"].dropna()):
    st.caption(t("{season}: el mes no ha terminado. Su volumen no es directamente comparable con meses anteriores.",
                 season=season_label(current_season())))

st.header(t("Evolución de la cobertura"), anchor=False)
with st.grid(columns=2, min_column_width=315, gap="medium"):
    for frame, column, label, key in (
        (wars, "wars", "Guerras registradas", "coverage_wars"),
        (attacks, "attacks", "Ataques individuales", "coverage_attacks"),
    ):
        with st.container(height="stretch"):
            st.subheader(t(label), anchor=False)
            if frame.empty:
                st.info(t("No hay observaciones para este filtro."))
                continue
            frame = frame.assign(period=frame["month"].map(season_label))
            fig = war_chart(frame, x="month", y=column, labels={"month": "Temporada", column: label})
            for trace in fig.data:
                traces = frame[frame["month"].isin(trace.x) & frame["war_type"].eq("cwl" if trace.name == "CWL" else "normal")]
                trace.update(customdata=traces[["period"]].to_numpy(),
                             hovertemplate=f"{t(trace.name)} · %{{customdata[0]}}<br>{t(label)}: %{{y:,.0f}}<extra></extra>")
            chart(fig, label, key=key, height=280)
st.caption(t("La diferencia entre modalidades refleja cómo se recopilaron los datos, no su frecuencia en todo el juego."))

if war_type != "cwl":
    st.header(t("Qué detalle tienen las guerras normales"), anchor=False)
    coverage = load(normal_war_coverage, snapshot, f"{month}-01" if month else None)
    if coverage.empty:
        st.info(t("No hay guerras normales observadas para la selección."))
    else:
        totals = coverage.sum(numeric_only=True)
        st.markdown(t(
            "Solo **{detailed} de {wars}** guerras normales tienen ataques individuales registrados. Incluso en esas guerras las capturas pueden ser parciales.",
            detailed=number(totals["with_attacks"]), wars=number(totals["wars"]),
        ))
        with st.expander(t("Detalle por temporada")):
            public_table(
                coverage.assign(season=coverage["season"].map(short_season_label)).rename(columns={
                    "season": "Temporada", "wars": "Guerras", "with_attacks": "Con ataques",
                    "with_players": "Con participantes", "collective_only": "Solo resultados de clan",
                }), alt="Cobertura de ataques y participantes de guerras normales por temporada",
            )

if war_type != "normal":
    st.page_link("app_pages/leagues.py", label=t("Explorar temporadas y divisiones de CWL"), icon=":material/emoji_events:")

detail = st.expander(t("Detalle de rendimiento de la muestra"), on_change="rerun", key="coverage_detail")
if detail.open:
    with detail:
        if attacks.empty:
            st.info(t("No hay ataques detallados para la selección."))
        else:
            totals = attacks[["attack_stars", "scored", "triples", "destruction", "measured"]].sum()
            st.caption(t(
                "Estrellas por ataque: {stars} · Triples: {triples} · Destrucción media: {destruction}.",
                stars=number(ratio(totals.attack_stars, totals.scored), 2),
                triples=percent(ratio(totals.triples, totals.scored, 100)),
                destruction=percent(ratio(totals.destruction, totals.measured)),
            ))
            stars = select(load(attack_distribution, snapshot).to_pandas(), month, war_type)
            matchups = select(load(town_hall_counts, snapshot).to_pandas(), month, war_type)
            with st.grid(columns=2, min_column_width=315, gap="medium"):
                with st.container(height="stretch"):
                    st.subheader(t("Distribución de estrellas"), anchor=False)
                    stars_chart(stars, "coverage_stars")
                with st.container(height="stretch"):
                    st.subheader(t("Estrellas medias por temporada"), anchor=False)
                    trend = attacks[attacks["scored"].gt(0)].assign(
                        average=lambda data: data["attack_stars"] / data["scored"],
                    )
                    if not trend.empty:
                        chart(
                            war_chart(trend, x="month", y="average",
                                      labels={"month": "Temporada", "average": "Estrellas por ataque"}, kind="line"),
                            "Estrellas medias por ataque observado de cada modalidad", key="coverage_performance",
                        )
            counts = matchups.groupby(["attacker_th", "defender_th"], as_index=False)["attacks"].sum()
            heatmap(counts, "attacks", "Ataques", "coverage_matchups")
