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

1. Ejecuta manualmente **web-publication-dev** en `experiment/web-serving-poc`, con `source=latest` o un ID fijado. El entorno `cloudflare-dev` requiere aprobación. El workflow valida el release activo y selecciona su snapshot como predecesor cuando es anterior; para una repetición prefiere el predecesor que ya se sirve. Un ID anterior al que está activo requiere una reversión aprobada.
2. El SHA-256 del release cubre cada ruta y sus bytes, más la configuración de Wrangler. El workflow vuelve a comprobar la versión activa antes de operar. Si la identidad registrada en la versión activa y el puntero coinciden, verifica el sitio y registra `skipped_unchanged`. En otro caso, publica y comprueba la entrada, los manifiestos retenidos y sus blobs globales. El resumen distingue el release solicitado, el objetivo de reversión y el observado al terminar.
3. En una reversión aprobada, usa la versión de Worker capturada antes del despliegue y verifica que quede al 100 % y que el puntero y su hash coincidan con el registro. Guarda la versión más nueva antes de revertir para poder restaurarla con otra acción aprobada. Un rollback real puede retirar archivos que se incorporaron después de su versión objetivo; comprueba el alcance y las sesiones abiertas antes de la prueba. `web/frontend/tests/dev-lifecycle.mjs` solo observa la transición; no despliega.

Los informes históricos y capturas anteriores se conservan en Git (`git show bd9b85c:web/PHASE7B.md`). Consulta los [límites de Static Assets](https://developers.cloudflare.com/workers/platform/limits/#static-assets) al revisar el presupuesto.
