# ClanReport · publicación web DEV/PRO

## Arquitectura

Python y DuckDB validan dos snapshots Gold, generan las vistas públicas y las empaquetan con el frontend React y TypeScript. Cloudflare Static Assets sirve el resultado en un Worker aislado por entorno (`dev`, `app`). El navegador lee `/current.json`, verifica el hash de `/versions/<snapshot>.json` y utiliza ese manifiesto durante la sesión. `/blobs/<sha256>.json` y `/assets/` contienen archivos inmutables. La fecha del manifiesto es la creación del Gold; los tiempos de generación y despliegue quedan en informes operativos fuera del sitio.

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

**web-publication-pro** publica `pro_coc` en `app` (`https://app.clanreport.workers.dev`) solo desde `main`. `publish` usa `cloudflare-pro-publish`; `bootstrap`, `rollback-restore`, `observe` y `preflight` siguen en `cloudflare-pro`, con aprobación. No modifica ingestión, modelos Gold, Render ni Streamlit.

| Operación | Resultado esperado |
|---|---|
| `preflight` | Descarga el snapshot PRO solicitado y su predecesor, construye el release, verifica integridad numérica y reensamblado determinista, mide rutas/tamaño/capacidad y guarda evidencia. No usa credenciales de escritura de Cloudflare ni requiere Worker existente. No despliega. |
| `observe` | Verifica en modo lectura la versión activa al 100 %, la anotación de identidad, el puntero, el manifiesto y su blob global. Guarda `active-after.json` y el registro en `pro-evidence`. No usa Gold ni despliega. |
| `bootstrap` | Primera publicación PRO. Requiere aprobación de `cloudflare-pro`. No usa rollback previo; si falla antes de activar, no hay release PRO activo. |
| `publish` | Publica un snapshot exacto solo si la identidad cambia y el snapshot no es anterior al activo. Usa la misma verificación hospedada que DEV. |
| `rollback-restore` | Rollback y restauración protegidos con versión, snapshot y hash de manifiesto capturados. |

### Publicación después de exportar Gold

El job de Databricks **`COC_PRO_DBT`** (`877081649475150`) usa `COC_Medallion@main`. La tarea `export_gold` publica el manifiesto y el puntero Gold y entrega su `snapshot_id` como valor de tarea. `dispatch_pro_publication` lee ese valor de la misma ejecución y llama a `POST /repos/KaiTardor/COC_App/actions/workflows/web-publication-pro.yml/dispatches` con:

```json
{"ref":"main","inputs":{"environment":"pro","operation":"publish","source":"<snapshot_id exacto>"}}
```

La tarea no consulta `latest.json`. GitHub valida el snapshot, impide reemplazar un snapshot activo por uno anterior y omite releases idénticos. El workflow serializa las operaciones PRO. La aceptación del dispatch solo indica que GitHub recibió la solicitud: revisa el enlace de Actions del notebook y el resultado final (`deployed` o `skipped_unchanged`) en `pro-evidence`. En un timeout la solicitud puede haber llegado; antes de reparar, busca en Actions el run identificado por el `snapshot_id`. Una repetición usa el mismo ID, no el Gold más reciente.

### Configuración manual requerida (propietario)

1. Crear el entorno GitHub `cloudflare-pro` con revisores obligatorios, ramas de despliegue permitidas solo `main` y **no** habilitar “Prevent self-review” mientras el único revisor sea el propietario. Mantener `cloudflare-dev` aislado.
2. Crear/confirmar el Worker `app` en la cuenta Cloudflare de producción. Crear un token API dedicado de mínimos privilegios (Workers Scripts: Edit; Account Workers Scripts: Read; sin permisos de zona/DNS innecesarios). Guardarlo como `CLOUDFLARE_API_TOKEN` y `CLOUDFLARE_ACCOUNT_ID` en `cloudflare-pro`, separados de DEV.
3. Guardar credenciales Databricks de solo lectura para `pro_coc` (`DATABRICKS_HOST`, `DATABRICKS_TOKEN`) en `cloudflare-pro`.
4. El preflight inicial y el despliegue de bootstrap ya se ejecutaron. Para verificar la versión existente, ejecuta **web-publication-pro** en `main` con `operation=observe` y aprueba el entorno. Revisa `active_release` en `pro-evidence`; no vuelvas a ejecutar `bootstrap`.
5. Si un cambio futuro requiere otro preflight, ejecútalo en un runner de GitHub Actions sin credenciales de escritura de Cloudflare. Revisa `pro-evidence`: rutas, bytes gzip, activo mayor y margen frente a 20.000 archivos / 25 MiB por activo, integridad numérica y reensamblado determinista.
6. Para automatizar, en GitHub abre **Settings → Developer settings → Personal access tokens → Fine-grained tokens → Generate new token**. Selecciona el propietario `KaiTardor`, acceso a repositorios **Only select repositories → COC_App** y **Repository permissions → Actions: Read and write**. Deja **Contents** sin acceso y el resto sin permisos (GitHub añade Metadata de solo lectura). Elige una expiración (por ejemplo, 90 días) y registra responsable y fecha de renovación.
7. Con el CLI autenticado en el workspace PRO, crea el scope y escribe el valor en el prompt interactivo. Si `Run as` es otra identidad, dale `READ` (email del usuario o application ID del service principal), sin conceder acceso a todos los usuarios:

   ```bash
   databricks secrets create-scope clanreport-pro-publication
   databricks secrets put-secret clanreport-pro-publication github-actions-token
   databricks secrets put-acl clanreport-pro-publication '<principal Run as>' READ
   ```

8. Tras revisar y fusionar ambos PRs, abre **Jobs & Pipelines → COC_PRO_DBT → Tasks → Add task**. Propón `dispatch_pro_publication` de tipo **Notebook**, fuente **Git**, ruta `notebooks/dispatch_pro_publication`, compute **Serverless** (entorno `Default` del job), dependencia `export_gold`, condición **All succeeded**, parámetro `snapshot_id` = `{{tasks.export_gold.values.snapshot_id}}`, timeout **120 s** y **0 reintentos de tarea** (el notebook ya aplica reintentos acotados). Revisa el cambio antes de guardarlo. No cambies `dbt_build`, `export_gold`, la concurrencia ni los disparadores de ingesta.
9. Antes de activar la publicación desatendida, comprueba el primer `publish` disparado por Databricks con el gate de `cloudflare-pro`: mismo ID que `export_gold`, verificación alojada correcta, versión activa esperada y registro operativo sin errores.

### Activación desatendida

1. En **Settings → Environments → New environment**, crea `cloudflare-pro-publish`. En **Deployment branches and tags**, selecciona **Selected branches and tags** y añade solo la regla de tipo **Branch** `main`; no añadas tags. Deja **Required reviewers**, **Wait timer** y las reglas de protección personalizadas desactivados para este entorno.
2. En **Environment secrets** de `cloudflare-pro-publish`, configura `CLOUDFLARE_ACCOUNT_ID` y un `CLOUDFLARE_API_TOKEN` dedicado a publicaciones rutinarias, limitado a la cuenta PRO y con **Workers Scripts: Edit**. Configura `DATABRICKS_HOST` y `DATABRICKS_TOKEN` para un principal de solo lectura con `USE CATALOG` en `pro_coc`, `USE SCHEMA` en `serving` y `READ VOLUME` en `pro_coc.serving.snapshots`. Mantén las credenciales separadas de DEV y de las operaciones excepcionales. No pongas esos secretos ni la variable del paso siguiente en el repositorio ni en la organización.
3. En **Environment variables** de `cloudflare-pro-publish`, añade `PRO_PUBLICATION_ENABLED` con valor `true` cuando se haya validado el primer `publish` aprobado. Si falta o tiene otro valor, el workflow falla antes de descargar o desplegar. Para pausar publicaciones rutinarias ponla en `false`; revisa y cancela cualquier run que ya haya superado ese control si también quieres detenerlo. El disparador de Databricks no cambia.
4. Conserva **solo `main`** y **Required reviewers** en `cloudflare-pro`. Si el propietario es el único revisor, deja desactivado **Prevent self-review**. No cambies `cloudflare-dev`. El siguiente export natural es la comprobación de funcionamiento del nuevo entorno; una fusión por sí sola no inicia publicación.

### Seguimiento y transición pública

- Habilita **On failure** en las notificaciones de la tarea de dispatch de Databricks. En la cuenta propietaria del PAT que dispara Actions, activa **Settings → Notifications → Actions → Email → Only notify for failed workflows**. Un dispatch rechazado falla la tarea final sin deshacer Gold; tras corregirlo, repara solo `dispatch_pro_publication` o despacha el mismo ID si no se creó ya un run. Un dispatch aceptado que posteriormente falla se investiga en Actions y `pro-evidence`. No reejecutes dbt ni la exportación para corregir un fallo de dispatch.
- Después de cada exportación esperada, contrasta el ID con el registro del workflow y con `/current.json`; investiga si al cabo de dos horas sigue pendiente, fallido o atrasado. Revisa `capacity` en `pro-evidence`: alerta al 80 %, revisión prioritaria al 90 %, límite duro de 20.000 rutas o 25 MiB por recurso.
- Renueva el PAT antes de que expire (aviso al propietario 14 días antes); ejecuta `put-secret` de nuevo sobre la misma clave, comprueba el siguiente dispatch natural y revoca el PAT anterior. Revisa también la expiración de las credenciales de despliegue de Cloudflare y lectura de Databricks de `cloudflare-pro`.
- Para la prueba pública comparte primero `https://app.clanreport.workers.dev` con los usuarios. Mantén Render accesible como alternativa y conserva sus enlaces mientras se valida el flujo automático. Si hay una incidencia, vuelve a dirigir usuarios a Render; cualquier reversión de versión Cloudflare requiere aprobación. No cambies DNS, Streamlit ni los Workers de activación durante esta prueba.

### Capacidad y fallback

Los límites guardados son 20.000 rutas por versión y 25 MiB por archivo (Cloudflare Static Assets). El preflight informa estado `ok/warning/critical` y falla si supera el límite. Si PRO se acerca al límite, primero reducir payloads/retención de compatibilidad antes de considerar un Worker de lectura o infraestructura de pago. La reversión usa la versión anterior verificada y la verificación hospedada.

Los informes históricos y capturas anteriores se conservan en Git (`git show bd9b85c:web/PHASE7B.md`). Consulta los [límites de Static Assets](https://developers.cloudflare.com/workers/platform/limits/#static-assets) al revisar el presupuesto.

## SEO e indexación pública

La publicación PRO genera HTML inicial específico para siete páginas principales y un
`sitemap.xml` determinista, con URLs canónicas en `https://app.clanreport.workers.dev`.
DEV y local-pro conservan el bloqueo de rastreo e indexación. Las rutas dinámicas
de perfiles y grupos utilizan un fallback noindex hasta disponer de una estrategia
selectiva de cobertura y contenido; los filtros comparten la URL canónica de la
sección. No se generan miles de nuevos assets ni se cambia Gold.

Antes de publicar: `python -m unittest web.test_seo`. Después de la publicación
PRO autorizada, comprobar el HTML y cabeceras HTTP de cada URL del sitemap,
los perfiles y el robots.txt de ambos entornos. Registrar una propiedad de
prefijo URL en Google Search Console, verificarla usando un método de propiedad
disponible y enviar `sitemap.xml`. Si se adopta un dominio propio, actualizar
`ORIGIN` y verificar/redirigir el host anterior antes de enviar el nuevo sitemap.
