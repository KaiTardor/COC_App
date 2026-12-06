"""Private follow-up action for a clan profile."""

import os

import streamlit as st

from app.i18n import publication_date, t
from app.services.activation import ActivationResult, activate_clan


def dev_activation_enabled():
    return os.environ.get("COC_ACTIVATION_DEV") == "1"


def activation_panel(clan_tag: str):
    environment = "PRO" if os.environ.get("COC_ACTIVATION_TARGET") == "pro" else "DEV"
    result_key = f"activation_result_{clan_tag}"
    if st.button(t("Activar seguimiento"), key=f"activate_clan_{clan_tag}", icon=":material/add_task:"):
        try:
            url = st.secrets["COC_ACTIVATION_URL"]
            token = st.secrets["COC_ACTIVATION_TOKEN"]
        except (KeyError, FileNotFoundError):
            st.session_state[result_key] = ActivationResult("retry")
        else:
            with st.spinner(t("Activando seguimiento en {environment}…", environment=environment)):
                st.session_state[result_key] = activate_clan(url, token, clan_tag)

    result = st.session_state.get(result_key)
    if result is None:
        return
    if result.status == "active":
        st.success(t("Seguimiento activo"))
        expiry = result.tracking_until
        st.caption(
            t("Vencimiento {environment}: {date}", environment=environment, date=publication_date(expiry))
            if expiry else t("Vencimiento {environment}: no disponible.", environment=environment)
        )
        st.caption(t(
            "El seguimiento está activo en {environment}. Las guerras y métricas se publican en el siguiente ciclo de ingesta correspondiente.",
            environment=environment,
        ))
    elif result.status == "not_found":
        st.warning(t("Clan no encontrado"))
    else:
        st.warning(t("No se pudo completar la activación. Inténtalo de nuevo"))
