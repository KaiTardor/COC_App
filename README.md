# ClanReport

Aplicación independiente de análisis histórico de clanes y jugadores de Clash of Clans. Streamlit y DuckDB consultan **snapshots Parquet locales**. El buscador está en **Inicio**. **Cobertura de datos** reúne la información sobre qué observaciones se han recuperado y **Sobre el proyecto** explica la metodología y sus límites.

## Arranque local

En Linux o WSL, desde la raíz de `COC_App` y con Python 3.11 o posterior:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

Inyecta las credenciales de Databricks solo en el entorno del sincronizador. El SDK admite un perfil local de autenticación unificada (`DATABRICKS_CONFIG_PROFILE`) o, para un proceso desatendido, OAuth M2M con `DATABRICKS_HOST` (URL del workspace), `DATABRICKS_CLIENT_ID` y `DATABRICKS_CLIENT_SECRET`. No copies credenciales a `.streamlit/config.toml` ni las subas al repositorio.

```bash
# Terminal 1: sincroniza al arrancar y después cada 5 minutos.
python -m serving.sync_snapshot

# Terminal 2: sirve la interfaz en http://localhost:8501.
python -m streamlit run app/home.py --server.address=127.0.0.1
```

Para una comprobación puntual o un planificador externo, usa `python -m serving.sync_snapshot --once`. Devuelve código 1 si falla la comprobación y 0 si se activa, no hay cambios o ya hay otra instancia sincronizando. En el primer ciclo, si ya existe un snapshot local de una descarga anterior, se valida y adopta antes de contactar con Gold. Sin datos validados, la aplicación muestra un estado de espera. No hace falta arrancar de nuevo Streamlit para utilizar una publicación que llegue después.

| Variable | Por defecto | Uso |
|---|---|---|
| `COC_SNAPSHOT_CATALOG` | `pro_coc` | Catálogo de origen y validación. Usa `dev_coc` solo en la instancia privada y su sincronizador. |
| `COC_SNAPSHOT_DIR` | `data/snapshots/` en producción; `data/snapshots-dev/` en DEV | Directorio compartido entre Streamlit y su sincronizador. No compartas el mismo directorio entre catálogos. Usa una ruta absoluta en despliegue. |
| `COC_SYNC_INTERVAL_SECONDS` | `300` | Tiempo entre ciclos remotos; configura el mismo valor en Streamlit para que su aviso de publicaciones pendientes sea preciso. |
| `COC_REFRESH_INTERVAL_SECONDS` | `300` | Frecuencia con que una sesión activa de Streamlit comprueba el estado **local**. |
| `COC_PUBLIC_URL` | Sin configurar | URL base pública de ClanReport (por ejemplo, `http://localhost:8501`). En la instancia privada, «Compartir esta vista» usa esa URL para generar un enlace a la misma selección pública. |
| `COC_SNAPSHOT_RETENTION` | `2` | Total de versiones activadas a conservar (mínimo 2). |

## Serving y despliegue

[`COC_ingesta`](https://github.com/KaiTardor/COC_ingesta) alimenta el pipeline de [`COC_Medallion`](https://github.com/KaiTardor/COC_Medallion). El job de Databricks publica `latest.json` en el volumen de serving después de exportar Gold. `serving/sync_snapshot.py` lo lee con el SDK y, si detecta un ID nuevo, descarga a un temporal del mismo filesystem. Se comprueban manifiesto, nombres, tamaños, SHA-256, esquemas, recuentos e integridad referencial. El directorio definitivo se renombra después de validar; un reemplazo atómico de la referencia local activa la versión. Un fallo remoto o de validación conserva la referencia anterior. La fecha de última sincronización correcta también se actualiza cuando la comprobación remota confirma que no hay cambios.

Cada ejecución de Streamlit mantiene fija una versión para el buscador y la página. La retención protege todas las ejecuciones en curso y aplaza la limpieza hasta un ciclo posterior si hay lectores. Solo se gestionan automáticamente las versiones del historial de activaciones. `st.fragment` comprueba la referencia local en sesiones conectadas; si detecta un ID distinto, solicita una ejecución completa. No actualiza sesiones desconectadas ni descarga datos. Los filtros y las visitas nuevas leen inmediatamente la última versión local; las sesiones inactivas conectadas pueden tardar hasta el intervalo de refresco en reflejar un cambio.

Para publicar la app:

- Ejecuta un sincronizador supervisado por almacén compartido. Usa el bucle del sincronizador o un planificador, no ambos. Ejecuta ambos procesos con el mismo usuario del sistema y sobre el mismo directorio en un filesystem POSIX que respete `flock` y renombres atómicos. En WSL se recomienda un directorio de datos en el filesystem Linux. Un hosting con réplicas aisladas o que solo ejecute Streamlit requiere otro esquema de despliegue.
- Usa un principal de servicio con `USE CATALOG` en `pro_coc`, `USE SCHEMA` en `pro_coc.serving` y `READ VOLUME` en `pro_coc.serving.snapshots`. Streamlit no necesita credenciales, permisos sobre el SQL Warehouse ni acceso a Databricks.
- Reserva espacio para la retención más un snapshot temporal. Con dos versiones de unos 77 MiB, el mínimo operativo ronda los 231 MiB más margen, especialmente si se aplazan limpiezas. En un volumen efímero, un reemplazo o reinicio del alojamiento puede perder la versión anterior; el sincronizador la repoblará desde Gold cuando vuelva a estar disponible. Para mantener servicio durante caídas simultáneas del alojamiento y Databricks, usa un volumen persistente. Los Parquet, estado local y credenciales están excluidos de Git.
- Revisa los logs del sincronizador para diagnóstico. La interfaz solo muestra estado, fechas y antigüedad, sin información técnica de fallos.

### Instancia pública en Render

Crea un Web Service Python en la raíz del repositorio. Usa Python 3.12 (por ejemplo, `PYTHON_VERSION=3.12.16`) y configura estos comandos.

| Campo | Valor |
|---|---|
| Build Command | `python -m pip install -r requirements-render.txt` |
| Start Command | `bash serving/start_render.sh` |

Guarda en Render `DATABRICKS_HOST`, `DATABRICKS_CLIENT_ID` y `DATABRICKS_CLIENT_SECRET` para el principal de servicio de solo lectura. El script arranca el sincronizador y Streamlit en la misma instancia. Streamlit recibe una lista explícita de variables y usa los snapshots locales de `pro_coc`. Configura `COC_PUBLIC_URL` con la URL HTTPS pública para los enlaces compartidos.

## Qué mide cada vista

| Vista | Fuente en Gold | Alcance |
|---|---|---|
| Inicio y cobertura de datos | `dim_clan`, `dim_player`, `fct_war_results`, `fct_war_attacks`, `town_hall_matchups` | Búsqueda y cobertura; guerras deduplicadas por modalidad e ID. El antiguo enlace `/guerras` redirige aquí. |
| Perfil del clan | `fct_war_results` (resultado, estrellas, destrucción, ataques), `fct_war_player_participation` (ofensiva, uso, defensa por guerra), `fct_war_attacks` (TH, estrellas y destrucción), `cwl_round_performance`, `dim_cwl_group`, `dim_division` | Resultados, comparativa por división y temporada, ranking interno y cruces. La regularidad es la desviación de las estrellas medias por guerra con un mínimo de tres observaciones. |
| Perfil del jugador | `dim_player`, `dim_clan`, `fct_war_player_participation`, `player_war_performance`, `fct_war_attacks`, `dim_cwl_group` | Evolución, uso, defensa y clanes históricos. La referencia de triples se pondera por los cruces reales que pudo emparejar el jugador. |
| Ligas CWL y rankings | `cwl_round_performance`, `dim_cwl_group`, `dim_division`, hechos de guerra, participación y ataque, `town_hall_matchups` | Grupos y clanes observados; rankings de jugadores por cruce TH y de clanes por temporada y división CWL. La métrica visible, redondeada a dos decimales, determina la posición compartida; muestra y tag solo ordenan filas empatadas. Mínimo ajustable desde cinco observaciones. |

Un nombre, insignia o nivel registrado puede no ser el actual; una guerra sin detalle no equivale a cero ataques. No se puede reconstruir una clasificación oficial de grupo CWL sin un listado autoritativo de sus clanes y el calendario y resultados completos necesarios para aplicar sus reglas de puntuación y desempate. Se muestran rondas y resultados observados. Buscar un tag desconocido no inicia una ingesta.

### Atributos visuales de Gold

| Recurso | Disponible hoy | Campo pendiente para Data Engineering |
|---|---|---|
| Escudo del clan y del rival | `dim_clan.badge_url`; el rival se enlaza por `fct_war_results.id_opponent_clan`. Se reutiliza en perfiles, búsquedas e historiales. | Ninguno para el escudo de catálogo. Si se quisiera mostrar el escudo exacto de la fecha de la guerra, habría que conservar la URL junto con la fecha de captura de cada bando. |
| Insignia de la división CWL | `dim_division.division_id` y `division_name`, enlazados a través de `dim_cwl_group`. Por ahora se muestra el nombre registrado junto a un trofeo genérico. | `dim_division.badge_url` o `badge_asset_key`, opcional y vinculado al `division_id` oficial. Haría falta confirmar la fuente y el permiso de uso antes de incorporarlo. |
| Nivel de ayuntamiento | `dim_player.town_hall_level`, `fct_war_player_participation.town_hall_level` y `fct_war_attacks.attacker_th` / `defender_th`. Se muestra el nivel con un icono genérico de castillo. | Un catálogo autorizado `town_hall_level → asset_key` o `asset_url`, con procedencia y licencia. Puede mantenerse como recurso estático de la app; el nivel ya está disponible en Gold. |
| Liga individual del jugador | Gold no conserva este atributo. | ID de liga de origen, nombre, momento de observación y URL o clave de insignia autorizada. Mantener el atributo como histórico y distinguirlo de la división CWL del clan. |

Los escudos usan `badge_url` directamente como origen en el CDN público de Clash of Clans. La app valida y limita esas descargas de imágenes, las guarda temporalmente en caché y muestra un escudo neutral propio si la descarga falla. El [catálogo visual](app/visual_assets.py) usa Material Symbols (Apache 2.0) para las etiquetas por nivel e ID de división hasta disponer de imágenes autorizadas con correspondencias verificadas. No se asignan avatares ni ligas individuales, ni se consulta la API del juego para completar atributos. El pie y Sobre el proyecto enlazan a la [política de contenido de fans de Supercell](https://supercell.com/en/fan-content-policy/es/).

### Requisitos de datos para una fase posterior

- **Cierre y cobertura de temporadas:** estado de cierre de la competición y ventana real de captura por temporada, modalidad y división. Un mes sin etiqueta de «en curso» ha terminado en el calendario, pero su histórico puede ser parcial.
- **Descubrimiento:** conservar la pertenencia a la selección inicial (por ejecución, temporada y división) por separado de los participantes observados durante la recuperación de grupos.
- **Clasificación de grupos:** listado autoritativo de miembros, calendario y resultados completos, junto a la información requerida por las reglas de puntuación y desempate. Hasta entonces se listan clanes observados, no se les asigna un puesto de grupo.
- **Atributos visuales:** mantener las procedencias e IDs del catálogo anterior; no se necesita ningún cambio de Gold para utilizar los escudos de clanes disponibles.

### Decisiones de la auditoría de interfaz

| Decisión | Aplicación |
|---|---|
| Conservar | Perfiles, enlaces cruzados, historiales de enfrentamientos y participación, análisis de ataque y defensa, y sincronización. |
| Rediseñar | Portada y buscadores con ejemplos reales; filtros agrupados; pestañas de perfil; métricas por ronda y muestra en CWL; rankings con posiciones compartidas. Las tablas de resultados y participantes se mantienen porque permiten consultar casos concretos. Los desgloses que acompañan una gráfica quedan en desplegables. |
| Reubicar | Cobertura de guerras normales y métricas globales en Cobertura de datos; navegación y metodología en Sobre el proyecto; estado técnico de sincronización en logs. |
| Eliminar por redundancia | Entrada principal de Guerras, buscador duplicado en los exploradores y datos que repetían la comparativa del resumen del clan. |
| Posponer | Clasificación oficial de grupo, liga individual, insignias de juego sin correspondencia verificada e ingesta bajo demanda. |

## Verificación

### Seguimiento de clanes en DEV

La acción del perfil de clan solo se habilita con `COC_ACTIVATION_DEV=1`. Para probarla en una instancia separada, configura `.streamlit/secrets.dev.toml` (ignorado por Git):

```toml
COC_ACTIVATION_URL = "https://coc-activation-dev.clanreport.workers.dev/activate"
COC_ACTIVATION_TOKEN = "<token DEV>"
```

```bash
# Terminal DEV 1
COC_SNAPSHOT_CATALOG=dev_coc python -m serving.sync_snapshot

# Terminal DEV 2
COC_SNAPSHOT_CATALOG=dev_coc COC_ACTIVATION_DEV=1 python -m streamlit run app/home.py \
  --server.address=127.0.0.1 --server.port=8502 \
  --secrets.files .streamlit/secrets.dev.toml
```

El sincronizador privado lee `/Volumes/dev_coc/serving/snapshots/latest.json`. El ID activo aparece en la barra lateral de la instancia privada. Abre [Dark Warriors en la instancia de pruebas](http://localhost:8502/clanes?tag=%232002CYRY8) y pulsa **Activar seguimiento**. El clan ya está activo en DEV y la repetición debe confirmarlo. El Worker escribe en `dev_coc`; la confirmación no cambia los snapshots públicos de `pro_coc`. Las guerras y métricas se publican en el siguiente ciclo de ingesta correspondiente.

La búsqueda pública solo lista clanes con guerras publicadas. Una URL directa de un clan conocido sin guerras muestra su ficha básica. El estado de activación y el vencimiento se reservan para la instancia privada; el vencimiento se muestra únicamente si el Worker lo devuelve como `tracking_until`.

Para probar seguimiento en producción desde el puerto privado, usa `.streamlit/secrets.pro.toml` (ignorado por Git) con la URL `https://coc-activation-pro.clanreport.workers.dev/activate` y el token de PRO. Ambos puertos pueden compartir el almacén local de producción, servido por el mismo sincronizador. El puerto 8501 sigue sin controles de seguimiento.

La instancia con activación debe quedar en `127.0.0.1` o detrás de un proxy autenticado: el control de acceso a esa instancia no lo realiza Streamlit. El cliente de activación solo envía el token a un endpoint HTTPS y no sigue redirecciones.

```bash
COC_SNAPSHOT_CATALOG=pro_coc COC_ACTIVATION_DEV=1 COC_ACTIVATION_TARGET=pro \
  python -m streamlit run app/home.py --server.address=127.0.0.1 --server.port=8502 \
  --secrets.files .streamlit/secrets.pro.toml
```

### Pruebas automatizadas

```bash
python -m unittest discover -s tests -v

# Opcional: validación analítica de un directorio concreto.
python -m serving.validate_snapshot --root /ruta/al/snapshot
```

Las pruebas usan Parquet de prueba y un volumen simulado. Cubren primer arranque, nuevas versiones, comprobación repetida, manifiestos inválidos, descarga interrumpida, corrupción, recuentos y referencias incorrectos, caída remota, consultas concurrentes, activación y retención.

Validación de esta fase: se activó una publicación real de Gold con 13 tablas y 2.763.003 registros, conservando la anterior. La comprobación siguiente detectó el mismo ID sin descargar los Parquet. En Chromium se verificó que una sesión activa pasó de no tener datos a mostrar dos versiones consecutivas mediante el fragmento, sin recargar la página ni reiniciar Streamlit.
