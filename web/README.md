# ClanReport · Fase 2: publicador analítico local

Este experimento consume snapshots Gold **ya presentes en disco**. No lee `latest.json`, no contacta con Databricks ni Cloudflare y no requiere credenciales. Rama local: `experiment/web-serving-poc`.

Las mediciones y la recomendación de arquitectura están en [RESULTADOS.md](RESULTADOS.md).

## Arquitectura

```text
snapshot Gold fijado por ID
  → validar catálogo, SHA-256, tamaño, esquemas, filas y referencias
  → Python + DuckDB: consultas actuales y proyecciones en lote
  → JSON versionado: agregados, búsqueda, fichas, historial y rankings
  → verificar inventario y reglas de publicación
  → carpeta inmutable por snapshot, más puntero local cuando se empaquetan dos
```

| Fichero | Funciones principales |
|---|---|
| `contract.py` | `pinned_snapshot`, `Writer`, `Reader`, `verify`: validación, formato, particiones e instrumentación local. |
| `publish.py` | `publish`, `aggregates`, `public_audit`: extrae, comprueba y publica de forma atómica en una carpeta nueva. |
| `search.py` | `dimensions`, `build`, `build_case_map`, `lookup`: tag, escaneo de léxico e índice de subcadenas. |
| `profiles.py` | `build_headers`, `batch_statement`, `build_history`, `history`: ficha directa e historial por lotes, a partir de las consultas de la app. |
| `rankings.py` | `player_candidates`, `clan_candidates`, `matchups`, `lookup`: poblaciones, candidatos, selectores y top 100 dinámico. |
| `benchmark.py` | `validate` y `fixture`: compara los derivados con las consultas de producción y ejercita casos sintéticos. |
| `test_edges.py` | Pruebas rápidas de prioridad de búsqueda, corrupción del paquete, nulos, ceros y empates. |
| `rank_layout.py` | `study`, `materialize`: mide el empaquetado alternativo para cohortes grandes, aplicando todos los mínimos antes del corte. |
| `pair.py` / `scale.py` | `assemble` y `model`: construyen un directorio con dos snapshots verificados y proyectan el crecimiento. |
| `measure.py` | `duplication` y `search_actions`: mide repetición de datos y suma las peticiones de una búsqueda conjunta. |

## Reproducir

Desde la raíz, con Python 3.12 y las dependencias de `requirements-render.txt` (o el entorno local de la app). Usa un destino de salida nuevo. Reserva unos **4 GB de disco** si vas a generar los tres paquetes y copiar ambos PRO al directorio de retención. Los informes quedan fuera de los archivos que se podrían servir.

```bash
PYTHON="$HOME/.venvs/coc-app/bin/python"
BASE=/tmp/opencode/clan-poc-repro
PRO=20261208T052129Z-fa47f3f0
PREV=20261208T021449Z-ea04aa91
DEV=20261206T175618Z-49a848df

"$PYTHON" -m web.publish --root data/snapshots \
  --snapshot-id "$PRO" --out "$BASE/pro"
"$PYTHON" -m web.publish --root data/snapshots-dev \
  --snapshot-id "$DEV" --out "$BASE/dev"
"$PYTHON" -m web.publish --root data/snapshots \
  --snapshot-id "$PREV" --out "$BASE/prev"

"$PYTHON" -m web.benchmark --root data/snapshots \
  --snapshot-id "$PRO" --out "$BASE/pro"
"$PYTHON" -m web.benchmark --root data/snapshots-dev \
  --snapshot-id "$DEV" --out "$BASE/dev"

"$PYTHON" -m web.pair --current "$BASE/pro" \
  --previous "$BASE/prev" --out "$BASE/staging/data"
"$PYTHON" -m web.scale "$BASE/pro/build-report.json"
"$PYTHON" -m web.rank_layout "$BASE/pro/$PRO" \
  --snapshot "data/snapshots/$PRO"
"$PYTHON" -m web.measure "$BASE/pro"
"$PYTHON" -m unittest web.test_edges -q
```

`build-report.json` incluye tiempos, tamaños exactos y número, media, p95 y máximo de archivos por familia. `parity.json` detalla cada consulta, orden y metadatos de medición. La comparación de formatos usa las mismas cohortes lógicas, comprimidas por separado; la distribución física empaqueta varias cohortes por archivo. No compares directamente el máximo lógico con el máximo físico.

## Contrato público v1

- **Arranque.** `data/current.json` identifica la versión activa y el hash de su manifiesto. `data/<snapshot_id>/manifest.json` fija el formato, ID, fecha UTC de publicación de **Gold** y los esquemas de columnas compactados. Ese archivo no tiene credenciales ni rutas fuente. Cargar inicialmente el manifiesto y `global.json`; el resto es bajo demanda. La fecha es la del dato, no la fecha de ensamblado. `inventory.json` contiene hashes SHA-256 y ambos tamaños de cada asset y se valida al construir o empaquetar; no es una dependencia de arranque del navegador.
- **Identidad y datos faltantes.** Tags e identificadores Gold de 20 dígitos se serializan como texto; los índices numéricos de los arrays solo son ordinales del snapshot. `null`, cero y `[]`/clave ausente son distintos. Un clan sin guerras puede abrirse por tag directo aunque no aparezca en la búsqueda pública. Fichas y detalles solo proyectan campos públicos; no se copian Parquet completos, manifiestos Gold ni configuraciones. Los nombres se deben representar como texto de usuario. Los identificadores Gold están en la ficha experimental para comprobar transporte; el frontend puede prescindir de ellos si usa tags.
- **Derivados.** `coverage.json` incluye series, conteos de ataques puntuados y medidos, sumas de estrellas y destrucción, distribución, cruces TH y cobertura normal. `history/*` tiene la ficha de guerra de clan, participaciones de jugador y detalle de ataque del jugador, en el orden de las consultas actuales, con filtro por mes y modalidad. Las filas de historial de ataque que no podrían aparecer en ninguna selección por el límite vigente de 250 se excluyen antes de publicar. No se han migrado todas las pestañas de perfiles, comparables o defensa.
- **Búsqueda.** El acceso por tag usa SHA‑256 de la clave UTF‑8 (primeros cuatro bytes, big-endian, módulo número de particiones). El léxico conserva el orden DuckDB por nombre en minúsculas y tag. El cliente debe usar `search/case.json` por puntos de código, en vez de asumir equivalencia con `toLowerCase()`/`toUpperCase()` del navegador. Consultas de uno a tres caracteres usan listas ordenadas de verdad por subcadena; en consultas más largas se comprueba la subcadena completa sobre los nombres del primer trigrama. El resultado exacto por tag va primero, incluso sin `#`; `#` desactiva la búsqueda por nombre. Los nombres exactos preceden a las demás coincidencias, y se devuelven hasta 15 por tipo. La interfaz actual exige dos caracteres tras quitar `#`; el lector experimental también contrasta uno y vacío para no imponer un límite adicional a la consulta base. Vacío es un control de paridad, no un recorrido UI.
- **Rankings.** Por mes/modalidad/división/TH atacante y defensor se incluyen *todos* los candidatos que pueden cumplir el mínimo vigente de 5, sin top previo. La métrica de destrucción tiene su propia población: descarta ataques sin destrucción **antes** de computar también estrellas y triples. Se conservan sumas y conteos de estrellas, triples y destrucción; clanes conservan victorias/guerras con resultado y ataques usados/disponibles, además de la muestra de guerras aplicable. La posición usa la métrica redondeada por DuckDB; los empates se muestran por muestra y tag. Se filtra por el mínimo, se asignan las posiciones estilo `rank()` y se recorta a 100. Los histogramas de muestra permiten reconstruir los selectores de cruces TH.

## Entrega coherente y reversión

`pair` verifica ambas versiones y rechaza mezclar catálogos. El frontend debe fijar **un solo ID** durante la navegación, comprobar versión y tipo de contenido de la respuesta y usar URLs inmutables `/data/<snapshot_id>/…`. En fase 3, conservar también los bundles con hash que puedan pedir páginas anteriores, servir el puntero y el HTML con revalidación y usar caché larga solo para rutas versionadas. El presupuesto de pares reserva 200 archivos para esos bundles y demás recursos web.

La retención de dos snapshots cubre al cliente que va un snapshot por detrás, no a pestañas abiertas indefinidamente. Para un asset expirado, HTML de fallback o manifest incompatible, el cliente debe volver a leer el puntero y recargar la vista completa — conservando ruta y filtros — en vez de mezclar datos o interpretar HTML como JSON. Cloudflare documenta que durante la propagación el HTML y el asset pueden llegar de versiones diferentes; probar esa ventana y el rollback. Para revertir, preferir un despliegue que contenga ambas versiones y vuelva a señalar la anterior. DEV y PRO usarían proyectos y artefactos independientes. **Pendiente:** automatización equivalente de `export_gold` para DEV; esta fase no modifica jobs.

Referencias: [límites de Workers y Static Assets](https://developers.cloudflare.com/workers/platform/limits/#static-assets), [facturación de Static Assets](https://developers.cloudflare.com/workers/static-assets/billing-and-limitations/), [desfase de versiones](https://developers.cloudflare.com/workers/versions-and-deployments/version-skew/).
