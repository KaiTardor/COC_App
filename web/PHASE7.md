# Phase 7 · Production readiness, CI/CD and automated data publication

Branch: `experiment/web-serving-poc`. No production Cloudflare deployment or cutover was made. Render, private Streamlit, the administrative Workers, Databricks jobs, dbt models and Gold were not modified.

Verified facts, design proposals and unverified assumptions are labelled separately.

## 1. Audit and repository structure

### What exists

| Area | State | Dependency |
|---|---|---|
| `serving/` | Production: snapshot download/validation, atomic sync, retention and state locks | `databricks-sdk`, `duckdb` |
| `experiments/web_serving/publish.py` | Public v1 projection from Gold Parquet | `app.queries` via `duckdb` |
| `optimize.py`, `rank_layout.py`, `search.py` | Content-addressed v2 contract and ranking/search layouts | Python standard library |
| `public_views.py`, `verify_public_views.py` | Additive public views and DuckDB parity sampling | Gold Parquet, `app.queries` |
| `dev_release.py`, `contract.py` | Full-stage assembly, SHA graph, env marker, capacity and allowlist validation | Cloudflare Free path limit |
| `frontend/` | React/TypeScript/Vite/Tailwind/ECharts application and Playwright suite | Node 22, npm |
| `cloudflare/` | Static-asset Worker configuration, headers and SPA rewrites | Wrangler 4.173.1 |
| `benchmark.py`, `scale.py`, `pair.py`, `rankings.py`, `v3_oracle.py`, `v3_validate.py` | Reusable measurement and oracle utilities | Gold snapshots |
| `screenshots-phase{4,5,6a,6b}/`, phase reports | Evidence, not runtime code | — |
| `verify_public_views.py --compare-layout`, `--local-pro`, `--retain-frontend` | Reusable compatibility, local-only and retained-generation checks | Prior public packages |

All of these currently live under `experiments/` even though the serving path is deployed and repeatedly validated. That directory is the main structural debt.

### Proposed permanent structure

```text
serving/                     # existing production snapshot store (unchanged)
  snapshot_store.py  download_snapshot.py  sync_snapshot.py  validate_snapshot.py

web/                         # promoted from experiments/web_serving
  data/                       # contract.py publish.py optimize.py public_views.py
                              # verify_public_views.py dev_release.py ops.py
  frontend/                   # package.json src/ tests/ vite.config.ts
  deploy/                     # cloudflare/ wrangler.dev.jsonc wrangler.pro.jsonc (no secrets)
  ci/                         # workflow templates and thin scripts
  docs/                       # PHASE3-7 reports, consolidated README
  benchmarks/                 # benchmark.py scale.py and pinned fixtures
```

Justification: `serving/` is already production and must keep its import path for Render; moving it would touch the running service. `web/` groups the static application, its data contract and its CI. Python modules under `web/data` keep their existing names, so only import prefixes change (`web` → `web.data`). Historical outputs stay outside the repository. This is a proposal; no mass move was performed because it would rewrite every test and command immediately before a production decision.

## 2. Architecture

```text
 Databricks Gold (dev_coc / pro_coc)
          │  manifest.json + validated Parquet
          ▼
 serving/sync_snapshot.py ──► local pinned snapshot store (atomic, retained)
          │
          ▼
 web/data/publish.py ──► v1 public projection
          │
          ▼
 web/data/optimize.py ──► v2 content-addressed manifest
          │
          ▼
 web/data/public_views.py ──► additive public_views + roster aggregates
          │
          ▼
 web/data/dev_release.py ──► complete stage: both snapshots, retained frontend,
          │                  SHA graph, env marker, allowlist, capacity guard
          ▼
 Wrangler deploy ──► Cloudflare Static Assets (DEV only in this phase)
          │
          ▼
 Browser: current.json ──► pinned version manifest ──► immutable blobs/assets
```

GitHub Actions is the intended orchestrator. It holds no analytical data; it downloads a verified snapshot, runs the same commands, deploys one validated stage and records identifiers. The browser never queries Databricks or a dynamic Worker.

## 3. Workflows and responsibilities

Two workflows are defined as templates in `experiments/web_serving/ci/` (proposed location `web/ci/`). They are **not activated**: that requires approval, repository secrets and a protected `cloudflare-dev` environment.

**Web data publication** (`web-publication.yml`):

1. Explicit environment guard (`ops check-env dev --catalog dev_coc --worker clanreport-web-dev`).
2. Resolve the newest Gold snapshot and retained local predecessor (`resolve_snapshot.py`).
3. Skip if the snapshot is already recorded as published; otherwise download and verify it through `serving`.
4. Build v1/v2/public views, reusing content-addressed blobs (`stage_dev.sh`).
5. Assemble the complete DEV stage and reject over-limit or invalid packages.
6. Deploy only that stage (`deploy_dev.sh`), then poll the entry asset and pointer (`verify_dev.sh`).
7. Write an operational record and GitHub Actions summary (`summarize.py`).

Triggers: a repository dispatch after Gold export, manual dispatch, and a six-hour reconciliation cron. `concurrency: web-publication-dev` prevents overlapping publications.

**Frontend CI/CD**: the same workflow builds the React app, runs TypeScript/Vite and the Playwright suite before staging. A frontend-only change reuses the current data stage; a data-only change reuses the current frontend bundle. `dev_release.py --retain-frontend` keeps the previous generation's entry and chart chunks. Compatibility is checked by the manifest `format_version` (2) plus optional additive fields; the client falls back when an optional view is absent. A frontend that requires a new mandatory field must bump the contract instead.

**Reuse measured, not assumed:** content-addressed blobs are deduplicated automatically. In the Phase 6B PINNED PRO pair, 238 data hashes were shared; in the newer pair only 40, even with the same layout. Search and history repackaging are not incremental and were recomputed each time. Downloading a new Gold snapshot and generating views are not reusable across snapshots; only identical content is.

## 4. Integration with COC_ingesta / COC_Medallion / COC_App

Safest integration point: **after Gold snapshot publication**, at the existing `serving` boundary (`/Volumes/<catalog>/serving/snapshots/latest.json`), not inside ingestion or dbt.

Alternatives compared:

| Option | Recoverability | Change required | Decision |
|---|---|---|---|
| Databricks job triggers GitHub repository dispatch after export | Failed web deploy does not rerun extraction/dbt; event-driven | Small post-export task change in the data repo | Preferred, pending approval |
| GitHub Actions polls `latest.json` every six hours | Same recoverability, up to six-hour delay; no job change | None in Databricks | Implement as reconciliation |
| Cloudflare Worker cron | Would need a dynamic Worker and tokens to Databricks | New infrastructure | Rejected (dynamic Worker, credentials) |
| Build inside the Databricks job | Couples web availability to compute; hard to recover independently | Large job change | Rejected |

No workflow in another repository was modified. Publication is independently recoverable because it reads an immutable snapshot and can be re-run from step 3 without extraction, Bronze ingestion or dbt.

**DEV snapshot export gap:** the DEV catalog currently has pinned snapshots but no equivalent automated `export_gold` task. Until one exists, the DEV publication can only consume snapshots already present in `data/snapshots-dev`; it cannot produce new ones. The fix is a DEV export/publish task mirroring PRO, and its impact (job runtime, storage, credentials) must be documented and approved in the Databricks repository first. This phase does not change jobs.

## 5. DEV/PRO strategy and secrets

| Environment | Catalog | Branch | Worker | Approval |
|---|---|---|---|---|
| DEV | `dev_coc` | `develop` / experiment branch | `clanreport-web-dev` | none beyond repository access |
| PRO | `pro_coc` | `main` | future `clanreport-web` | explicit protected-environment approval |

`ops.check_env` rejects any mixed combination. DEV cannot reach PRO because it uses a separate Worker, token scope, catalog and protected environment. Production promotion remains manual.

Required secrets (values never recorded):

- `DATABRICKS_HOST`, `DATABRICKS_TOKEN`: read-only access to the serving Volumes.
- `CLOUDFLARE_API_TOKEN`, `CLOUDFLARE_ACCOUNT_ID`: Workers Scripts edit and account read, scoped to one environment/Worker.
- Optional browser test credentials only if hosted checks require authenticated data.

PRO must use a separate Cloudflare token and a protected GitHub environment requiring reviewer approval. DEV secrets must not be available to the PRO environment.

## 6. Rollout failure investigation

Observed entry-script HTTP 404s (Phase 6A final correction, reproduced in the record):

- The dry run read all staged files, so the entry module was present in the package.
- Immediately after deployment, three desktop flows failed before search with **HTTP 404** for the newly hashed entry JS, not a transport error.
- The same hashed URL later returned **200**, and a fresh pass completed **44/44** flows with no first-party errors.
- A later pass in Phase 6B completed **33 passed / 1 skipped** hosted checks with no 404s.

**Assessment (supported):** the failures occurred in a short post-deployment availability/propagation window. Cached HTML pointing at a missing asset is not supported: the HTML and asset belong to the same validated stage and the asset appeared later at the same URL. Missing assets from the previous generation are ruled out by the retained-frontend check. Transport failure is ruled out by the HTTP status. **Not conclusively proven:** whether the edge served an incomplete asset set while a new version propagated, or cache revalidation served the new HTML slightly before the new asset. Cloudflare's internal edge logs were not available.

Mitigations implemented or proposed:

- `verify_dev.sh` polls the deployed entry asset for up to two minutes before declaring success.
- The static entry keeps a visible reload link if the entry module fails.
- The previous version remains deployable (`wrangler rollback <version>`); Phase 6B's rollback target is `5945c4ed-c60a-4e15-ad3d-40e6f4482d29`.
- A pointer is written only after the whole stage validates; it cannot reference an incomplete dataset.
- Concurrent publications are serialized by the Actions concurrency group and by comparing snapshot IDs before deployment.
- Bounded retries already cover idempotent JSON GETs, not document/module loads.

Do not treat the successful rerun as proof that the original failure is resolved. Repeated rollout tests with browser visits during transitions are still required.

## 7. Capacity

`dev_release.py` is the single guard for complete stages: configurable `--limit` (default and validated maximum 20,000), `--warn 80`, `--critical 90`; it hard-fails above the limit and counts both snapshots, manifests, retained frontend generations and every deployable asset. Each stage report records paths, raw and gzip estimates and the largest asset. `ops.py trend` summarizes successive records.

| Stage | Paths | Share | Headroom |
|---|---:|---:|---:|
| Phase 5 PRO pair (reference) | 17,516 | 87.58% | 2,484 |
| Phase 6B pinned PRO pair | 15,782 | 78.91% | 4,218 |
| Phase 6B newer PRO pair | 15,935 | 79.67% | 4,065 |
| Phase 6B DEV (two snapshots + compatibility bridge) | 10,056 | 50.28% | 9,944 |

Trend: the view compaction reduced the PRO pair by about 1,580 paths from Phase 5, more than the roster/aggregate fields added back. The newer pair remains within 65 paths of the warning threshold. If a future publication approaches 90%, report it and evaluate: tighter projections, adaptive partitions for the remaining fixed families, or a different retention policy. Do not activate paid storage or additional infrastructure automatically.

## 8. Monitoring and operations

An operational record (`ops.py record`) contains environment, snapshot and publication dates, deployment version, asset count, gzip size, reused assets, generation/deployment durations, validation result and failure reason. It contains no credentials or private diagnostics. The GitHub summary uses the public-safe subset.

Alerts to configure in GitHub/Databricks:
- failed publication or deployment;
- post-deployment verification failure (entry or pointer);
- snapshot older than the agreed freshness window;
- invalid or mismatched manifest/hash;
- capacity warning at 80% and critical at 90%;
- hosted browser failure rate above the agreed threshold.

Recovery: the static site serves the last valid snapshot while Databricks or Actions is unavailable. Re-run the publication from the immutable snapshot; if Cloudflare deployment fails, roll back to the previous version. No extraction or dbt rerun is needed.

## 9. Automated DEV publication evidence

Verified locally and in DEV during this phase:

- Complete DEV stage assembly and validation (9,821 then 10,056 paths as the compatibility layers changed).
- Deployment to `clanreport-web-dev` (Phase 6B version `06645edf-48ec-45cd-90f2-01afb8f846a4`), followed by hosted verification.
- Idempotent snapshot handling through the content-addressed store and existing `current.json` checks.
- Rollback availability of the prior Phase 6A version.
- Environment guard accepts only the matching DEV catalog/Worker and rejects a mixed PRO catalog.
- Capacity rejection is covered by the existing `test_dev_release` boundary tests.
- Workflow YAML parses; shell scripts pass `bash -n`; `resolve_snapshot.py`, `summarize.py` and `ops.py` compile.

**Not yet verified:** an actual GitHub Actions run. The repository has no protected `cloudflare-dev` environment or confirmed Actions secrets, and no workflow was pushed. The templates also depend on a DEV Gold export for new snapshots. This is a planned improvement, not a completed automation claim.

## 10. Test results

| Suite | Result |
|---|---|
| Repository Python tests | 23 passed |
| Serving/edge/release tests | 8 passed |
| Hosted Playwright (Phase 6B DEV) | 33 passed, 1 skipped (optional benchmark) |
| Local Playwright (complete DEV stage) | 32 passed on the full run; the mobile chart click passed after scrolling into view; benchmark skipped |
| DuckDB expanded-view parity | DEV 76/73; pinned PRO 86/103; newer PRO 103 |
| Layout compatibility | All five packages compared field-by-field with the prior layout |
| Node search/ranking fixture | 56 search lists, 2 histories, 52 ranking/selector cases |
| TypeScript/Vite | Passed; lazy ECharts chunk above the 500 kB advisory |
| Workflow YAML and CI scripts | Parsed and syntax-checked; `ops` guard and record/trend covered by 3 new unit tests |

Representative Phase 6B hosted measurements: cold mobile home LCP median **1.74 s** (max 1.77 s); cold mobile search median **1.11 s** (max 2.58 s); cold desktop `Clash` **199 ms** and cold mobile `Clash` **597 ms**, each one search-data request. Eight samples per group; these are not p95 claims.

## 11. Production deployment runbook

1. Freeze or approve a Gold `pro_coc` snapshot; record its ID and publication time.
2. Confirm the DEV release of the same frontend passed hosted checks, cross-filtering tests, update and rollback tests.
3. Build the complete PRO stage locally (`--local-pro`); verify hash graph, allowlist, environment marker, both retained snapshots, retained frontend and capacity (currently 78.91–79.67%).
4. Obtain explicit owner approval for the cutover and for creating/using the protected PRO environment and separate Cloudflare token.
5. Deploy the validated stage to the future production Worker; do not overwrite DEV.
6. Poll the entry asset and `current.json`; run hosted desktop/mobile smoke and functional suites.
7. Record version, snapshot, paths, size and validation in the operational record.
8. If any check fails, `wrangler rollback` to the last known valid version and keep the previous deployment.
9. Cut over DNS/custom domain only after a stable verification window; keep the prior version and Render service available.
10. Reconcile any new Gold snapshot through the same idempotent workflow.

## 12. Remaining risks

- GitHub Actions publication is designed and scripted but not activated or executed; secrets/environment approval is outstanding.
- DEV has no automatic Gold export task, so true DEV automation cannot yet be demonstrated end-to-end.
- The post-deployment 404 propagation cause is not conclusively identified; readiness polling helps but does not prove prevention.
- PRO capacity is near the 80% guardrail and grows with new snapshots; retention policy may need review.
- The hosted test environment is one workstation/network; default-protocol transport has shown intermittent `ERR_NETWORK_CHANGED`.
- The experimental directory structure is still in place; promotion to `web/` is proposed but not performed.
- Final manual UI acceptance is pending.

## 13. Go/no-go

**No-go for production cutover.** The application is functionally validated in DEV, but the automation trial is not complete: Actions is not active, DEV lacks an automated Gold export, and the rollout 404 cause is unresolved. PRO path capacity is a warning, not a blocker, but needs a retention decision before sustained production growth.

**Go for continued DEV operations and Phase 8-style automation approval:** activate the protected DEV environment and secrets, add a DEV Gold export with data-team approval, run repeated rollout/idempotence/rollback trials, then reassess. No production deployment or merge to `main`/`develop` should happen until the owner accepts the DEV evidence.
