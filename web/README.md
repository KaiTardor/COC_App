# ClanReport · publicación web DEV

## Arquitectura

Python y DuckDB validan dos snapshots Gold de DEV, generan las vistas públicas y las empaquetan con el frontend React y TypeScript. Cloudflare Static Assets sirve el resultado en `clanreport-web-dev`. El navegador lee `/current.json`, verifica el hash de `/versions/<snapshot>.json` y utiliza ese manifiesto durante la sesión. `/blobs/<sha256>.json` y `/assets/` contienen archivos inmutables. La fecha del manifiesto es la creación del Gold; los tiempos de generación y despliegue quedan en informes operativos fuera del sitio.

Los manifiestos se serializan con claves ordenadas y los arrays conservan su orden. La suma de la vista `peers` tiene un orden de reducción explícito; DuckDB sigue ejecutando en paralelo. Se conservan los blobs necesarios para manifiestos que ya tienen los navegadores de los dos snapshots retenidos y los bundles del frontend activo. Si cambia un blob, se publica con una dirección nueva.

## Preparación y validación local

Desde la raíz, con Python 3.12, Node.js 22 y un par de snapshots DEV verificados guardados **fuera** del checkout. Consulta las versiones de CI en el [workflow](../.github/workflows/web-publication-dev.yml).

```bash
python -m pip install -r web/ci/requirements.txt
npm ci --prefix web/frontend
npm run build --prefix web/frontend
python -m unittest discover -s tests
python -m unittest discover -s web -t .

# GOLD_ROOT, SNAPSHOT_ID y PREVIOUS_ID apuntan a los datos DEV locales.
export BASE_ROOT="$(mktemp -d)"
export DEV_STAGE="$BASE_ROOT/site"
GOLD_ROOT="$GOLD_ROOT" SNAPSHOT_ID="$SNAPSHOT_ID" PREVIOUS_ID="$PREVIOUS_ID" bash web/ci/stage_dev.sh
python -m web.capacity_review "$BASE_ROOT/v6-$SNAPSHOT_ID" "$BASE_ROOT/v6-$PREVIOUS_ID"
python -m web.v3_oracle "$GOLD_ROOT/$SNAPSHOT_ID" "$BASE_ROOT/rankings.json"
python -m web.verify_public_views "$GOLD_ROOT/$SNAPSHOT_ID" "$BASE_ROOT/v6-$SNAPSHOT_ID" "$BASE_ROOT/views.json"
python -m web.lab_server --site "$DEV_STAGE" --dist "$DEV_STAGE" --port 4173
```

En otra terminal, instala Chromium con `npx playwright install chromium` desde `web/frontend`, o define `CLAN_CHROMIUM` con la ruta al ejecutable. Ejecuta las pruebas con:

```bash
CLAN_SITE="$DEV_STAGE" CLAN_ORACLE="$BASE_ROOT/rankings.json" \
  CLAN_VIEWS_ORACLE="$BASE_ROOT/views.json" CLAN_BROWSER_REPORT="$BASE_ROOT/browser.json" \
  npm test --prefix web/frontend
```

Para validar la compatibilidad con un release anterior del mismo snapshot, define `RETAIN_FRONTEND` con su sitio guardado antes de ensamblar. Define `CLAN_RETAINED_SITE` con esa misma ruta al ejecutar Playwright. `tests/hosted.spec.ts` comprueba rutas y cabeceras en DEV con `CLAN_LAB_URL=https://clanreport-web-dev.clanreport.workers.dev`. Los informes y las capturas opcionales se guardan fuera del checkout. `web.benchmark`, `web.v3_validate` y `web.verify_public_views` sirven para comprobar paridad de datos; `web.capacity_review` y los ensayos del navegador miden capacidad y rendimiento.

## Publicación y reversión

Ejecuta manualmente **web-publication-dev** en `experiment/web-serving-poc`, con `source=latest` o un ID fijado. Todas las operaciones requieren aprobación de `cloudflare-dev`. El workflow comprueba el catálogo y el Worker de DEV; un snapshot anterior al activo requiere una reversión.

| Operación | Resultado esperado |
|---|---|
| `validate` | Ejecuta los tests de Python y Playwright en el runner; regenera con el mismo Gold validado y comprueba el SHA-256 de todas las rutas y de la configuración de Wrangler. No despliega. |
| `fail-before` / `fail-stage` | Solicita un snapshot inexistente o impone un límite de un archivo. Solo pasa si se observa el fallo esperado y se confirma que el release activo no cambió. |
| `publish` / `no-op` | `publish` valida y publica solo si cambia el release; `no-op` comprueba que la identidad y el puntero coincidan sin activar un Worker. Para probar recuperación, ejecuta `publish` tras un fallo controlado. Selecciona `watch_browser` al avanzar a un snapshot nuevo para mantener una pestaña abierta durante la transición. |
| `rollback-restore` | Requiere la versión, el snapshot y el hash del manifiesto del objetivo capturado en un registro. La aprobación autoriza las dos transiciones DEV. Comprueba el objetivo activo al 100 %, restaura la versión original y verifica ambos resultados. Un rollback puede retirar archivos que se incorporaron después de la versión objetivo. |

El runner exige 7 GiB libres antes de preparar los paquetes, usa una carpeta desechable y borra los intermedios conforme avanza. `validate` elimina el primer sitio antes de regenerarlo; los datos Gold verificados se reutilizan solo en el mismo job. El paso final limpia los paquetes incluso si hay un fallo. El artefacto `dev-evidence` conserva informes, punteros y manifiestos públicos durante 14 días. Los datos y las credenciales se quedan fuera del repositorio y de los artefactos.

La validación se divide en tres niveles: las suites ligeras de Python y las specs funcionales (`serving`, `phase5`, `phase6a`, `phase6b`, `hosted`) son obligatorias en `validate`; la operación `validate` además actúa como validación de release (paridad numérica, reensamblado determinista y compatibilidad retenida); las sondas `.mjs` de laboratorio/visual, el benchmark con `CLAN_BROWSER_REPORT` y la prueba de geometría de gráficos (`CLAN_VISUAL_CHARTS=1`) son opcionales y no se ejecutan salvo petición expresa. Una publicación rutinaria no ejecuta ninguna suite histórica.

Pendiente: confirmación manual del propietario sobre la revocación de la sesión OAuth local de Wrangler expuesta en el diagnóstico anterior. El workflow utiliza únicamente las credenciales del entorno DEV.

Los informes históricos y capturas anteriores se conservan en Git (`git show bd9b85c:web/PHASE7B.md`). Consulta los [límites de Static Assets](https://developers.cloudflare.com/workers/platform/limits/#static-assets) al revisar el presupuesto.
