"""Names used for competition and season filters throughout ClanReport."""

from datetime import datetime, timezone

from app.i18n import t


MONTHS = (
    "Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio",
    "Julio", "Agosto", "Septiembre", "Octubre", "Noviembre", "Diciembre",
)
CHART_MONTHS = ("JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC")
DIVISIONS = {
    "Bronze": "Bronce", "Silver": "Plata", "Gold": "Oro", "Crystal": "Cristal",
    "Master": "Maestros", "Champion": "Campeones", "Titan": "Titanes",
}


def current_season():
    return datetime.now(timezone.utc).strftime("%Y-%m")


def season_label(value):
    if value is None:
        return t("Todo el histórico")
    year, month = value.split("-")
    label = f"{t(MONTHS[int(month) - 1])} {year}"
    return f"{label} · {t('en curso')}" if value == current_season() else label


def short_season_label(value):
    year, month = value.split("-")
    return f"{CHART_MONTHS[int(month) - 1]}-{year[-2:]}"


def preferred_season(months, *, well_sampled=()):
    """Prefer a past month with useful coverage; a past month can still be partial."""
    for candidates in (well_sampled, months):
        for month in candidates:
            if month < current_season():
                return month
    return months[0] if months else None


def division_label(value):
    if value is None:
        return t("Todas")
    if value == "Legend League":
        return t("Liga de Leyendas")
    name, separator, tier = value.partition(" League ")
    if separator and name in DIVISIONS:
        return t("Liga de {division} {tier}", division=t(DIVISIONS[name]), tier=tier)
    return value
