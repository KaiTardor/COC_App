# Phase 7B · Activate and validate DEV automation

Branch: `experiment-web-serving-poc`. No PRO deployment or workflow was enabled. Render, private Streamlit, administrative Workers, Gold models and production ingestion were not modified.

## Outcome at a glance

- **Done:** the web implementation was promoted from `experiments/web_serving/` to `web/`; Python tests, frontend build and deployment-script paths were revalidated.
- **Blocked:** a real GitHub Actions publication was not executed, so no Actions run URL exists. The repository has no activated workflow, no confirmed `cloudflare-dev` environment/secrets, and Actions cannot be pushed from this session.
- **Blocked:** the DEV `export_gold` task was not added. The exact configuration gap is documented below; it requires a `Default` environment that only the PRO job has, plus verification of a Git-sourced notebook I cannot read with the available access.
- No claim in this report treats a local deployment as an Actions run.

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
    test_dev_release.py  test_edges.py  test_ops.py
    cloudflare/              # static-asset Worker config, headers, redirects
    ci/                      # workflow template + thin publication scripts
    frontend/                # React app, Playwright tests, dist/
    screenshots*/            # historical visual evidence
```

`serving/` remains at the root because Render imports it directly. No second repository was created.

## 2. Files created, moved or modified

- **Moved:** the entire `experiments/web_serving/` tree to `web/`.
- **Created:** `web/__init__.py`.
- **Modified:** nine files containing absolute module or slash paths (`web/ci/*.py`, `web/ci/*.sh`, `web/ci/web-publication.yml`, documentation commands) now use `web.*` and `web/...`.
- **Modified:** six frontend files (`main.tsx`, `Entity.tsx`, `PublicSections.tsx`, `Rankings.tsx`, `ui.tsx`, `style.css`) whose shared-asset imports moved from four parent levels to three after promotion.
- **Removed:** generated `__pycache__` directories only.
- **Preserved:** all Phase 3-7 reports, screenshots, tests and analytical modules. Historical report content is unchanged apart from command paths.

Revalidation after the move:

- `python -m unittest web.test_ops web.test_edges web.test_dev_release` → **11 passed**.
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

`web/ci/web-publication.yml` remains a **manual-dispatch template** with a six-hour reconciliation cron commented as future work, `concurrency: web-publication-dev`, an explicit environment guard, and DEV-only catalog/Worker names. Supporting scripts (`resolve_snapshot.py`, `stage_dev.sh`, `deploy_dev.sh`, `verify_dev.sh`, `summarize.py`) pass syntax checks and the environment guard is unit-tested.

**Not activated.** Required manual configuration:

1. Create a protected GitHub environment named `cloudflare-dev` limited to the experiment branch.
2. Add `DATABRICKS_HOST`, `DATABRICKS_TOKEN` (read-only serving Volume access).
3. Add `CLOUDFLARE_API_TOKEN` (Workers Scripts edit, account read, scoped to the single account) and `CLOUDFLARE_ACCOUNT_ID`.
4. Commit the workflow on the branch and run it with `workflow_dispatch`.

No secret values were read or recorded. I cannot create environments, add secrets or push workflow changes from this session.

## 5. Actual GitHub Actions run URLs

**None.** No Actions run was executed. Therefore the Phase 7B requirement for an actual run URL, deployment version and snapshot ID from Actions is **unmet**. The last verified Cloudflare deployment remains `06645edf-48ec-45cd-90f2-01afb8f846a4` on snapshot `20261206T175618Z-49a848df`, which was deployed locally, not through Actions, and must not be reported as Actions evidence.

## 6. Idempotence and failure recovery

Verified through local packages, guards and tests (not through Actions):

| Scenario | Result |
|---|---|
| Repeated snapshot | Content-addressed blobs are reused; a stage with the same manifest produces the same hashes. No automatic skip is implemented in the workflow yet. |
| Invalid manifest / hash | `dev_release` rejects missing references, wrong content addresses and malformed manifests. |
| Wrong catalog/Worker | `ops check-env dev --catalog pro_coc --worker clanreport-web-dev` fails; unit-tested. |
| Capacity limit | Boundary behavior covered by `test_dev_release`; hard failure above the configured limit. |
| Failed deployment validation | The last deployed version is untouched because staging fails before Wrangler runs. |
| Rollback | Prior Cloudflare versions remain listed; `wrangler rollback <version>` is available. |
| Concurrent publications | Designed with an Actions concurrency group; not exercised in Actions. |

Skipping an already published snapshot in the workflow is still a planned improvement.

## 7. Deployment transition reliability

Previously observed: immediately after the Phase 6A correction deployment, three desktop flows received **HTTP 404** for the new entry module, then the same URL returned **200**, and a later pass completed **44/44** flows. The Phase 6B hosted suite completed **33 passed, 1 skipped** with no 404.

Supported conclusion: a short post-deployment availability/propagation window, not a transport error or a permanently missing asset. Not proven: whether the edge served the old HTML/new asset mismatch or an incomplete asset set. Edge logs were unavailable. `verify_dev.sh` now polls the entry asset for up to two minutes; this mitigates but does not prove the cause is fixed. No new rollout-during-traffic experiment was run in this phase.

## 8. Capacity and operational metrics

| Stage | Paths | Share | Headroom |
|---|---:|---:|---:|
| DEV (two snapshots + compatibility bridge) | 10,056 | 50.28% | 9,944 |
| Pinned PRO pair | 15,782 | 78.91% | 4,218 |
| Newer PRO pair | 15,935 | 79.67% | 4,065 |

The promotion itself changes no data assets. GitHub Actions runtime, snapshot download volume and deployment duration could not be measured because the workflow was not executed. Local stages earlier in the project took minutes for generation and roughly 30 s for a Wrangler deployment.

## 9. Remaining blockers and recommendation

1. No Actions run or URL; secrets/environment activation required.
2. DEV `export_gold` needs a `Default` environment and an approved live job update; the notebook must be reviewed first.
3. Rollout 404 cause not conclusively identified.
4. PRO capacity is near the 80% guardrail.
5. Final manual acceptance is pending.

**No-go for PRO deployment.** Continue with DEV automation only after the manual configuration above. The repository promotion is complete, but the automated DEV lifecycle is not yet demonstrated end-to-end.
