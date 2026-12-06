"""Public methodology, limitations and fan-content notice."""

import streamlit as st

from app.i18n import t
from app.ui import heading


heading("Sobre ClanReport", "Consulta las guerras de tu clan, descubre cómo rinden sus jugadores y compara tus ataques con cruces similares.", ":material/info:")

st.header(t("Qué es y para qué sirve"), anchor=False)
st.markdown(t(
    "ClanReport es un proyecto independiente de Data Engineering y análisis de datos. "
    "Permite explorar el rendimiento histórico de clanes y jugadores de Clash of Clans: "
    "sus guerras, sus ataques y la dificultad de sus enfrentamientos. "
    "También es un proyecto formativo que recorre todo el proceso, desde la adquisición de datos hasta su publicación."
))

st.header(t("Origen y metodología"), anchor="metodologia")
st.markdown(t(
    "Los datos proceden de capturas de la API oficial de Clash of Clans. "
    "Representan las observaciones que el proyecto pudo recuperar y validar."
))
st.markdown(t("""
1. **Descubrimiento.** Se parte de una selección limitada de clanes por división de CWL (24 iniciales por división según la configuración comunicada). Al descubrir grupos se pueden incorporar otros clanes participantes.
2. **Capturas.** Se recuperan las guerras accesibles y se conserva el historial, incluidos los resultados colectivos cuando falta información individual.
3. **Procesamiento y validación.** Las observaciones se transforman, se deduplican y se comprueba su integridad antes de publicarlas.
4. **Publicación.** ClanReport lee la última publicación validada. Su fecha puede ser posterior a las capturas individuales que contiene.
"""))
with st.expander(t("Arquitectura y repositorios")):
    st.markdown(t(
        "**Python y GitHub Actions** → **Databricks y Delta Lake** → **dbt** → "
        "**Parquet y DuckDB** → **Streamlit**"
    ))
    st.markdown(
        "[COC_ingesta](https://github.com/KaiTardor/COC_ingesta) · "
        "[COC_Medallion](https://github.com/KaiTardor/COC_Medallion) · "
        "[COC_App](https://github.com/KaiTardor/COC_App)"
    )

st.header(t("Limitaciones"), anchor="limitaciones")
st.markdown(t("""
- El histórico no incluye a todos los clanes ni jugadores. La selección inicial es limitada y las muestras no son necesariamente representativas.
- Algunas guerras no son públicas o solo tienen resultados colectivos. Las guerras normales tienen mucho menos detalle de ataques que CWL.
- Las temporadas anteriores no se recuperan necesariamente completas. Los rankings corresponden a participantes del histórico y no son oficiales.
- Los perfiles y niveles observados pueden diferir del estado actual. La actualización es periódica y no equivale a una consulta en tiempo real.
- Las métricas dependen de la cobertura y de la muestra. **Sin dato** significa que no se pudo observar o calcular; no equivale a cero.
"""))

st.header(t("Aviso legal"), anchor="aviso-legal")
st.markdown(t(
    "ClanReport es un proyecto independiente y no oficial, creado con fines formativos y analíticos. "
    "No está afiliado, respaldado, patrocinado ni aprobado por Supercell. "
    "Los datos proceden de la API de Clash of Clans y representan únicamente las observaciones recopiladas por el proyecto. "
    "Consulta la [Política de contenido de fans de Supercell](https://supercell.com/en/fan-content-policy/es/)."
))
