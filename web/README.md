# ClanReport · publicación web DEV/PRO

## Arquitectura

Python y DuckDB validan dos snapshots Gold, generan las vistas públicas y las empaquetan con el frontend React y TypeScript. Cloudflare Static Assets sirve el resultado en un Worker aislado por entorno (`clanreport-web-dev`, `clanreport-web`). El navegador lee `/current.json`, verifica el hash de `/versions/<snapshot>.json` y utiliza ese manifiesto durante la sesión. `/blobs/<sha256>.json` y `/assets/` contienen archivos inmutables. La fecha del manifiesto es la creación del Gold; los tiempos de generación y despliegue quedan en informes operativos fuera del sitio.

Los manifiestos se serializan con claves ordenadas y los arrays conservan su orden. La suma de la vista `peers` tiene un orden de reducción explícito; DuckDB sigue ejecutando en paralelo. Se conservan los blobs necesarios para manifiestos que ya tienen los navegadores de los dos snapshots retenidos y los bundles del frontend activo. Si cambia un blob, se publica con una dirección nueva.

## Preparación y validación local

Desde la raíz, con Python 3.12, Node.js 22 y un par de snapshots validados guardados **fuera** del checkout. Consulta las versiones de CI en los workflows.

```bash
python -m pip install -r web/ci/requirements.txt
npm ci --prefix web/frontend
npm run build --prefix web/frontend
python -m unittest discover -s tests
python -m unittest discover -s web -t .

# GOLD_ROOT, SNAPSHOT_ID y PREVIOUS_ID apuntan a los datos locales.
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

Para validar la compatibilidad con un release anterior del mismo snapshot, define `RETAIN_FRONTEND` con su sitio guardado antes de ensamblar. Define `CLAN_RETAINED_SITE` con esa misma ruta al ejecutar Playwright. `tests/hosted.spec.ts` comprueba rutas y cabeceras con `CLAN_LAB_URL`. Los informes y las capturas opcionales se guardan fuera del checkout. `web.benchmark`, `web.v3_validate` y `web.verify_public_views` sirven para comprobar paridad de datos; `web.capacity_review` y los ensayos del navegador miden capacidad y rendimiento.

## DEV

Ejecuta manualmente **web-publication-dev** en `experiment/web-serving-poc`, con `source=latest` o un ID fijado. Todas las operaciones requieren aprobación de `cloudflare-dev`. El workflow comprueba el catálogo y el Worker de DEV; un snapshot anterior al activo requiere una reversión.

| Operación | Resultado esperado |
|---|---|
| `validate` | Ejecuta los tests de Python y Playwright en el runner; regenera con el mismo Gold validado y comprueba el SHA-256 de todas las rutas y de la configuración de Wrangler. No despliega. |
| `fail-before` / `fail-stage` | Solicita un snapshot inexistente o impone un límite de un archivo. Solo pasa si se observa el fallo esperado y se confirma que el release activo no cambió. |
| `publish` / `no-op` | `publish` valida y publica solo si cambia el release; `no-op` comprueba que la identidad y el puntero coincidan sin activar un Worker. Para probar recuperación, ejecuta `publish` tras un fallo controlado. Selecciona `watch_browser` al avanzar a un snapshot nuevo para mantener una pestaña abierta durante la transición. |
| `rollback-restore` | Requiere la versión, el snapshot y el hash del manifiesto del objetivo capturado en un registro. La aprobación autoriza las dos transiciones DEV. Comprueba el objetivo activo al 100 %, restaura la versión original y verifica ambos resultados. Un rollback puede retirar archivos que se incorporaron después de la versión objetivo. |

El runner exige 7 GiB libres antes de preparar los paquetes, usa una carpeta desechable y borra los intermedios conforme avanza. `validate` elimina el primer sitio antes de regenerarlo; los datos Gold verificados se reutilizan solo en el mismo job. El paso final limpia los paquetes incluso si hay un fallo. El artefacto `dev-evidence` conserva informes, punteros y manifiestos públicos durante 14 días. Los datos y las credenciales se quedan fuera del repositorio y de los artefactos.

La validación se divide en tres niveles: las suites ligeras de Python y las specs funcionales (`serving`, `phase5`, `phase6a`, `phase6b`, `hosted`) son obligatorias en `validate`; la operación `validate` además actúa como validación de release (paridad numérica, reensamblado determinista y compatibilidad retenida); las sondas `.mjs` de laboratorio/visual, el benchmark con `CLAN_BROWSER_REPORT` y la prueba de geometría de gráficos (`CLAN_VISUAL_CHARTS=1`) son opcionales y no se ejecutan salvo petición expresa. Una publicación rutinaria no ejecuta ninguna suite histórica.

## PRO

**web-publication-pro** publica `pro_coc` en `clanreport-web` (`https://clanreport-web.clanreport.workers.dev`). El entorno de GitHub es `cloudflare-pro`. No modifica ingestión, modelos Gold, Render ni Streamlit.

| Operación | Resultado esperado |
|---|---|
| `preflight` | Descarga el snapshot PRO solicitado y su predecesor, construye el release, verifica integridad numérica y reensamblado determinista, mide rutas/tamaño/capacidad y guarda evidencia. No usa credenciales de escritura de Cloudflare ni requiere Worker existente. No despliega. |
| `bootstrap` | Primera publicación PRO. Requiere aprobación de `cloudflare-pro`. No usa rollback previo; si falla antes de activar, no hay release PRO activo. |
| `publish` | Publica un snapshot exacto solo si la identidad cambia y el snapshot no es anterior al activo. Usa la misma verificación hospedada que DEV. |
| `rollback-restore` | Rollback y restauración protegidos con versión, snapshot y hash de manifiesto capturados. |

### Disparador automático (objetivo final)

Usar la API REST `workflow_dispatch` de GitHub (no `repository_dispatch`). Al final de una exportación Gold PRO correcta, una tarea de Databricks llama a `POST /repos/KaiTardor/COC_App/actions/workflows/web-publication-pro.yml/dispatches` con `ref=main` y `inputs` que incluyan el `source` = snapshot ID exacto exportado y `operation=publish`. El token debe ser un fine-grained PAT limitado a `COC_App` con permiso **Actions: Read and write** únicamente (sin Contents). Guardarlo en secretos de Databricks; no usar PAT clásico ni token con Contents.

Mientras `cloudflare-pro` exija aprobadores, la activación seguirá requiriendo aprobación manual. La publicación automática desatendida solo se habilita cuando el propietario lo apruebe explícitamente y relaje la protección del entorno. El workflow valida el snapshot exacto, rechaza snapshots anteriores al activo, omite releases idénticos y usa concurrencia `web-publication-pro`.

### Configuración manual requerida (propietario)

1. Crear el entorno GitHub `cloudflare-pro` con revisores obligatorios, ramas de despliegue permitidas solo `main` y **no** habilitar “Prevent self-review” mientras el único revisor sea el propietario. Mantener `cloudflare-dev` aislado.
2. Crear/confirmar el Worker `clanreport-web` en la cuenta Cloudflare de producción. Crear un token API dedicado de mínimos privilegios (Workers Scripts: Edit; Account Workers Scripts: Read; sin permisos de zona/DNS innecesarios). Guardarlo como `CLOUDFLARE_API_TOKEN` y `CLOUDFLARE_ACCOUNT_ID` en `cloudflare-pro`, separados de DEV.
3. Guardar credenciales Databricks de solo lectura para `pro_coc` (`DATABRICKS_HOST`, `DATABRICKS_TOKEN`) en `cloudflare-pro`.
4. Ejecutar **web-publication-pro** con `operation=preflight` y `source=latest` en un runner de GitHub Actions (sin credenciales de escritura Cloudflare). Revisar `pro-evidence`: rutas, bytes gzip, activo mayor y margen frente a 20.000 archivos / 25 MiB por activo, integridad numérica y reensamblado determinista.
5. Solo tras aprobar el preflight: ejecutar `bootstrap` manualmente. Si ya existe un Worker placeholder, el bootstrap lo despliega como primera versión gestionada (sin rollback previo); si falla la verificación hospedada, no se considera corte y Render sigue activo.
6. Para automatizar: añadir al job de Databricks la llamada `workflow_dispatch` autenticada con el snapshot ID exacto; mantener aprobadores hasta la aprobación explícita de publicación desatendida.

### Capacidad y fallback

Los límites guardados son 20.000 rutas por versión y 25 MiB por archivo (Cloudflare Static Assets). El preflight informa estado `ok/warning/critical` y falla si supera el límite. Si PRO se acerca al límite, primero reducir payloads/retención de compatibilidad antes de considerar un Worker de lectura o infraestructura de pago. La reversión usa la versión anterior verificada y la verificación hospedada.

Los informes históricos y capturas anteriores se conservan en Git (`git show bd9b85c:web/PHASE7B.md`). Consulta los [límites de Static Assets](https://developers.cloudflare.com/workers/platform/limits/#static-assets) al revisar el presupuesto.
