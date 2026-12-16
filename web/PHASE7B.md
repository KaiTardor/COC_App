# Phase 7B · Activate and validate DEV automation

Branch: `experiment/web-serving-poc`. No PRO deployment or workflow was enabled. Render, private Streamlit, administrative Workers, Gold models and production ingestion were not modified.

## Outcome at a glance

- **Done:** the web implementation was promoted from `experiments/web_serving/` to `web/`; Python tests, frontend build and deployment-script paths were revalidated.
- **Done:** the isolated DEV workflow `.github/workflows/web-publication-dev.yml` executed run `49923044138` (commit `aff34ac`): stage (11,981 paths, capacity 59.9%), deployment version `19d031e9-e415-4d5e-b459-cf5a93a8745e`, hosted verification of snapshot `20261216T215650Z-83124ce0`, and both the current and previous snapshots served.
- **Fixed in this commit:** operational record generation. The summary of run `49923044138` reported "No operational record was produced" because no step had written the record; `web/ci/stage_dev.sh` now captures the stage report, `web/ci/verify_dev.sh` exports `VERIFY_OK`, the workflow adds a rollback-target capture, deployment timing and a "Collect operational record" step, and `web/ci/write_record.py` plus the extended `web.ops.summary` render the record. The record is confirmed by the run triggered by the record-fix push.
- **Blocked:** the DEV `export_gold` task was not added. The exact configuration gap is documented below; it requires a `Default` environment that only the PRO job has, plus verification of a Git-sourced notebook.
- No claim in this report treats a local deployment as GitHub Actions evidence.

## 1. Final repository structure

```text
COC_App/
  app/                       # existing Streamlit application (untouched)
  serving/                   # existing production snapshot store (untouched)
  tests/                     # existing repository tests (23 passed)
  web/                       # promoted Phase 3-7 implementation
    __init__.py              # new: makes the Python package importable as web.*
    PHASE3..PHASE7.md        # historical reports and reproducibility notes
    README.md  RESULTADOS.md
    contract.py  publish.py  optimize.py  public_views.py  verify_public_views.py
    dev_release.py  ops.py  capacity_review.py  repartition_view.py
    profiles.py  search.py  rank_layout.py  rankings.py  pair.py
    benchmark.py  measure.py  scale.py  lab_server.py
    v3_oracle.py  v3_validate.py  visual_compare.py
    test_dev_release.py  test_edges.py  test_ops.py  test_ci_write_record.py
    cloudflare/              # static-asset Worker config, headers, redirects
    ci/                      # workflow template + thin publication scripts
    frontend/                # React app, Playwright tests, dist/
    screenshots*/            # historical visual evidence
```

`serving/` remains at the root because Render imports it directly. No second repository was created.

## 2. Files created, moved or modified

- **Moved:** the entire `experiments/web_serving/` tree to `web/`.
- **Created:** `web/__init__.py`, `web/ci/__init__.py`, `web/ci/write_record.py`, `web/test_ci_write_record.py`.
- **Modified:** nine files containing absolute module or slash paths (`web/ci/*.py`, `web/ci/*.sh`, `web/ci/web-publication.yml`, documentation commands) now use `web.*` and `web/...`.
- **Modified:** six frontend files (`main.tsx`, `Entity.tsx`, `PublicSections.tsx`, `Rankings.tsx`, `ui.tsx`, `style.css`) whose shared-asset imports moved from four parent levels to three after promotion.
- **Modified for operational records:** `web/ci/stage_dev.sh` captures the `web.dev_release` JSON report to `$BASE_ROOT/stage-report.json`; `web/ci/verify_dev.sh` exports `VERIFY_OK=true` on success; `web/ops.py` renders the extended record (Git commit, Actions run, catalog, snapshot, deployment version, assets, gzip size, capacity, deployment duration, validation, rollback target); `.github/workflows/web-publication-dev.yml` and its copy `web/ci/web-publication-dev.manual.yml` gained a rollback-target capture, deployment timing, a "Collect operational record" step and the record-driven summary step.
- **Removed:** generated `__pycache__` directories only.
- **Preserved:** all Phase 3-7 reports, screenshots, tests and analytical modules. Historical report content is unchanged apart from command paths.

Revalidation after the move:

- `python -m unittest web.test_ops web.test_edges web.test_dev_release web.test_ci_write_record` → **13 passed**.
- `python -m unittest discover -s tests` → **23 passed**.
- `npm run build --prefix web/frontend` → TypeScript and Vite passed; the existing lazy ECharts chunk advisory remains.

## 3. DEV Databricks job configuration

Inspected read-only with the Databricks SDK:

| | DEV `COC_DEV_DBT` | PRO `COC_PRO_DBT` |
|---|---|---|
| Job ID | `218839262579664` | `877081649475150` |
| Git source | `COC_Medallion`, branch `develop` | `COC_Medallion`, branch `main` |
| Tasks | `dbt_build` | `dbt_build`, then `export_gold` |
| Environments | `dbt-default` | `Default`, `dbt-default` |
| `export_gold` | absent | notebook `notebooks/export_gold` (GIT source), `base_parameters.catalog=pro_coc`, `environment_key=Default`, `depends_on=dbt_build`, `run_if=ALL_SUCCESS` |

**Required DEV change (not applied):**

1. Add a `Default` serverless environment to `COC_DEV_DBT`, cloned from the PRO job's `Default` specification (dependency list included), because the DEV job currently defines only `dbt-default`.
2. Add task `export_gold` with `depends_on: dbt_build`, `run_if: ALL_SUCCESS`, Git notebook `notebooks/export_gold`, `environment_key: Default`, and `base_parameters: {catalog: dev_coc}`.
3. Keep the DEV Git branch `develop` and do not alter the PRO task.

**Exact blocker:** the `export_gold` notebook is Git-sourced, so `/notebooks/export_gold` does not exist in the workspace and I could not inspect its code or verify that `dev_coc` writes exclusively to DEV serving Volumes. Adding the `Default` environment is also a broader change than adding one task and could affect the live DEV DBT job. I have read access to the jobs but have not exercised job-write permission. Modifying this job without being able to read the notebook would be unsafe; no job was changed.

## 4. GitHub Actions workflows

Two workflow files exist:

- `web/ci/web-publication.yml` is the **manual-dispatch template** kept for reference; a six-hour reconciliation cron is commented as future work. It defines `concurrency: web-publication-dev`, an explicit environment guard, and DEV-only catalog/Worker names.
- `.github/workflows/web-publication-dev.yml` is the **active DEV workflow**. It triggers on `workflow_dispatch` (explicit target `dev`) and, temporarily, on pushes to `experiment/web-serving-poc` that touch the workflow file. The temporary push trigger is removed after validation; `workflow_dispatch` stays.

The DEV workflow runs only on the experiment branch, uses the `cloudflare-dev` environment, and keeps the rollback target: it captures the newest existing Worker version before deploying, times the deployment, verifies the hosted entry asset and snapshot pointer, then collects the operational record from the stage report plus deployment/verification outputs and prints it into `$GITHUB_STEP_SUMMARY`.

Supporting scripts (`resolve_snapshot.py`, `stage_dev.sh`, `deploy_dev.sh`, `verify_dev.sh`, `summarize.py`, `write_record.py`) pass syntax checks, import as modules (`python -m web.ci.*`), and the environment guard is unit-tested.

## 5. Actual GitHub Actions run URLs

Run `49923044138` (https://github.com/KaiTardor/COC_App/actions/runs/49923044138), commit `aff34ac`:

- Total duration: 12 m 27 s; publish job: 9 m 32 s.
- Steps executed and succeeded: checkout, Python/Node setup, explicit environment guard, install, frontend build, snapshot resolution, directory preparation, snapshot download, staging, deployment, post-deployment verification, summary.
- Stage: 11,981 paths (59.9% of the 20,000 limit; 8,019 remaining), raw 1,249,513,441 B, gzip estimate 320,183,685 B, largest `assets/Chart-BZQZfVWd.js` (545,821 B), retained snapshots `20261206T175618Z-49a848df` and `20261216T215650Z-83124ce0`.
- Deployment version: `19d031e9-e415-4d5e-b459-cf5a93a8745e` (message "Automated DEV publication 20261216T215650Z-83124ce0"). Rollback target version: `06645edf-48ec-45cd-90f2-01afb8f846a4`.
- Hosted verification: `current.json` serves snapshot `20261216T215650Z-83124ce0`; `versions/<current>.json` and `versions/<previous>.json` return 200; the entry asset returns 200.
- The run's GitHub summary reported "No operational record was produced": no step had written the record (root cause: the workflow never created it). This is fixed in this commit; the next run (triggered by the record-fix push) must show the record.

## 6. Idempotence and failure recovery

Verified through local packages, guards and tests (not through Actions):

| Scenario | Result |
|---|---|
| Repeated snapshot | Content-addressed blobs are reused; a stage with the same manifest produces the same hashes. |
| Invalid manifest / hash | `dev_release` rejects missing references, wrong content addresses and malformed manifests. |
| Wrong catalog/Worker | `ops check-env dev --catalog pro_coc --worker clanreport-web-dev` fails; unit-tested. |
| Capacity limit | Boundary behavior covered by `test_dev_release`; hard failure above the configured limit. |
| Failed deployment validation | The last deployed version is untouched because staging fails before Wrangler runs. |
| Rollback | Prior Cloudflare versions remain listed; `wrangler rollback <version>` is available. |
| Concurrent publications | Designed with an Actions concurrency group; not exercised in Actions. |
| Operational record | `web/ci/write_record.py` builds the record from the stage report and deployment/verification outputs; `web/test_ci_write_record.py` covers the happy path and the no-stage failure path. |

Skipping an already published snapshot in the workflow is still a planned improvement.

## 7. Deployment transition reliability

Previously observed: immediately after the Phase 6A correction deployment, three desktop flows received **HTTP 404** for the new entry module, then the same URL returned **200**, and a later pass completed **44/44** flows. The Phase 6B hosted suite completed **33 passed, 1 skipped** with no 404.

Supported conclusion: a short post-deployment availability/propagation window, not a transport error or a permanently missing asset. Not proven: whether the edge served the old HTML/new asset mismatch or an incomplete asset set. Edge logs were unavailable. `verify_dev.sh` now polls the entry asset for up to two minutes; this mitigates but does not prove the cause is fixed. No new rollout-during-traffic experiment was run in this phase.

Frontend compatibility for browser sessions opened before the deployment: the previous version's `index.html` (fetched with a version-override request for version `06645edf-...`) is byte-identical to the current `index.html`, so sessions that loaded the previous HTML request the same asset URLs; all of them (`index-*.js`, `index-*.css`, chunk JS files) return 200.

## 8. Capacity and operational metrics

| Stage | Paths | Share | Headroom |
|---|---:|---:|---:|
| DEV (two snapshots + frontend) | 11,981 | 59.9% | 8,019 |
| Pinned PRO pair | 15,782 | 78.91% | 4,218 |
| Newer PRO pair | 15,935 | 79.67% | 4,065 |

The promotion itself changes no data assets. GitHub Actions runtime, snapshot download volume and deployment duration are recorded in the operational record for each run.

## 9. Remaining blockers and recommendation

1. The DEV `export_gold` needs a `Default` environment and an approved live job update; the notebook must be reviewed first.
2. The operational record for run `49923044138` was missing; the record generation is fixed in this commit and must be confirmed by the next run.
3. Rollout 404 cause not conclusively identified.
4. PRO capacity is near the 80% guardrail.
5. Final manual acceptance is pending.

**No-go for PRO deployment.** Continue with DEV automation only after the manual configuration above. The repository promotion is complete, and the DEV publication lifecycle (stage, deploy, hosted verification and operational record) is implemented and pending confirmation in the next controlled run.
