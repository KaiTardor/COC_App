# Phase 7B · Activate and validate DEV automation

Branch: `experiment/web-serving-poc`. No PRO deployment or workflow was enabled. Render, private Streamlit, administrative Workers, Gold models and production ingestion were not modified.

## Outcome at a glance

- **Done:** the web implementation was promoted from `experiments/web_serving/` to `web/`; Python tests, frontend build and deployment-script paths were revalidated.
- **Done:** the isolated DEV workflow `.github/workflows/web-publication-dev.yml` executed run `49923044138` (commit `aff34ac`): stage (11,981 paths, capacity 59.9%), deployment version `19d031e9-e415-4d5e-b459-cf5a93a8745e`, hosted verification of snapshot `20261216T215650Z-83124ce0`, and both the current and previous snapshots served.
- **Record generated in Actions:** run `49923044138` had no record-writing step. Run `49930659642` wrote the JSON record and ran the summary step. The workflow now logs the rendered summary as well, captures the active Cloudflare version with its live pointer, and includes raw size.
- **Repeat-publish trial did not pass byte-level idempotence:** the same snapshot ID produced a different manifest hash on the second publication.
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

DEV job `218839262579664` gained the `Default` serverless environment (v6) and the existing Git notebook `notebooks/export_gold` as `export_gold`, dependent on `dbt_build`, with `catalog=dev_coc`. DEV run `302753457933084` succeeded and published snapshot `20261216T215650Z-83124ce0` (13 tables, 4,897,849 rows).

## 4. GitHub Actions workflows

Two workflow files exist:

- `web/ci/web-publication.yml` is the **manual-dispatch template** kept for reference; a six-hour reconciliation cron is commented as future work. It defines `concurrency: web-publication-dev`, an explicit environment guard, and DEV-only catalog/Worker names.
- `.github/workflows/web-publication-dev.yml` is the **active DEV workflow**. It triggers on `workflow_dispatch` (explicit target `dev`) only. The temporary push trigger was removed after the first controlled trial; `workflow_dispatch` stays.

The DEV workflow runs only on the experiment branch and uses the `cloudflare-dev` environment. It captures the actively serving Worker version and its snapshot pointer, times the deployment, compares the hosted entry and pointer with the stage, and verifies both manifests and their global data blobs. The record combines the stage report with deployment and verification results and is rendered in `$GITHUB_STEP_SUMMARY`.

Supporting scripts (`resolve_snapshot.py`, `stage_dev.sh`, `deploy_dev.sh`, `verify_dev.sh`, `summarize.py`, `write_record.py`) pass syntax checks, import as modules (`python -m web.ci.*`), and the environment guard is unit-tested.

## 5. Actual GitHub Actions run URLs

Run `49923044138` (https://github.com/KaiTardor/COC_App/actions/runs/49923044138), commit `aff34ac`:

- Total duration: 12 m 27 s; publish job: 9 m 32 s.
- Steps executed and succeeded: checkout, Python/Node setup, explicit environment guard, install, frontend build, snapshot resolution, directory preparation, snapshot download, staging, deployment, post-deployment verification, summary.
- Stage: 11,981 paths (59.9% of the 20,000 limit; 8,019 remaining), raw 1,249,513,353 B, gzip estimate 320,183,729 B, largest `assets/Chart-BZQZfVWd.js` (545,821 B), retained snapshots `20261206T175618Z-49a848df` and `20261216T215650Z-83124ce0`.
- Deployment version: `19d031e9-e415-4d5e-b459-cf5a93a8745e` (message "Automated DEV publication 20261216T215650Z-83124ce0"). Rollback target version: `06645edf-48ec-45cd-90f2-01afb8f846a4`.
- Hosted verification: `current.json` serves snapshot `20261216T215650Z-83124ce0`; `versions/<current>.json` and `versions/<previous>.json` return 200; the entry asset returns 200.
- The run's GitHub summary reported "No operational record was produced": no step wrote the record or set `PUBLICATION_RECORD`.

[Run `49930659642`](https://github.com/KaiTardor/COC_App/actions/runs/49930659642), commit `3a19032`, repeated the same Gold snapshot:

- The runner wrote `publication-record.json` and the summary step succeeded. The job log did not contain the rendered Markdown.
- Cloudflare version `77fc965b-2845-4b79-b8a2-ded49b6ee8dd` was confirmed at 100%. The deployment command took 12 s. The stage contained 11,981 paths, 1,249,513,371 raw bytes and 320,183,556 estimated gzip bytes, with room for 8,019 more paths.
- The pre-run Worker version `19d031e9-e415-4d5e-b459-cf5a93a8745e` was serving the same December 16 snapshot. A subsequent workflow correction records this pair separately from the retained December 6 snapshot.

## 6. Idempotence and failure recovery

Verified through local packages, guards and tests (not through Actions):

| Scenario | Result |
|---|---|
| Repeated snapshot in Actions | Same snapshot ID and both manifests remained available. The active manifest changed from `2eb957317bda17b2f873cf3c968ed925c641864b4769be72788f9d4ff5e52de8` to `d0ea06fd66f860fd1466f48dd3a78f829d37492884ddd92ea107590e47694d31`; Wrangler uploaded 197 files and reused 11,782. Byte-level idempotence did not pass. |
| Invalid manifest / hash | `dev_release` rejects missing references, wrong content addresses and malformed manifests. |
| Wrong catalog/Worker | `ops check-env dev --catalog pro_coc --worker clanreport-web-dev` fails; unit-tested. |
| Capacity limit | Boundary behavior covered by `test_dev_release`; hard failure above the configured limit. |
| Failed deployment validation | The last deployed version is untouched because staging fails before Wrangler runs. |
| Rollback | Prior Cloudflare versions remain listed; `wrangler rollback <version>` is available. |
| Concurrent publications | Designed with an Actions concurrency group; not exercised in Actions. |
| Operational record | `web/ci/write_record.py` builds the record from the stage report and deployment/verification outputs; `web/test_ci_write_record.py` covers the happy path and the no-stage failure path. |

The protected failure trial [49934534347](https://github.com/KaiTardor/COC_App/actions/runs/49934534347) was dispatched with the deliberately nonexistent DEV snapshot `20991231T235959Z-00000000`. The expected outcome is a failed Gold download, skipped staging and deployment, and a failure summary. The run is awaiting environment review; the recovery and live rollback trials have no result yet.

Skipping an already published snapshot in the workflow is still a planned improvement.

## 7. Deployment transition reliability

Previously observed: immediately after the Phase 6A correction deployment, three desktop flows received **HTTP 404** for the new entry module, then the same URL returned **200**, and a later pass completed **44/44** flows. The Phase 6B hosted suite completed **33 passed, 1 skipped** with no 404.

Supported conclusion: a short post-deployment availability/propagation window, not a transport error or a permanently missing asset. Not proven: whether the edge served the old HTML/new asset mismatch or an incomplete asset set. Edge logs were unavailable. `verify_dev.sh` now polls the entry asset for up to two minutes; this mitigates but does not prove the cause is fixed. No new rollout-during-traffic experiment was run in this phase.

The deployment log for Phase 6B version `06645edf-48ec-45cd-90f2-01afb8f846a4` lists the Phase 6B entry bundle, stylesheet, lazy chunks, and font assets. All ten are still served byte-for-byte, and both snapshot manifests and their content-addressed global data were verified. This is asset-level evidence for existing tabs. The version-override request could not establish which version responded, and a tab from before run `49923044138` was not observed live across that deployment.

A Chromium replay supplied the retained snapshot's pointer only for the first request. The tab loaded the December 6 snapshot, lazy-loaded Rankings while still pinned to it, then switched to the live December 16 snapshot using **Check for updates**. All bundle and snapshot data requests went to hosted DEV; the replay had no asset or data HTTP errors.

## 8. Capacity and operational metrics

| Stage | Paths | Share | Headroom |
|---|---:|---:|---:|
| DEV (two snapshots + frontend) | 11,981 | 59.9% | 8,019 |
| Pinned PRO pair | 15,782 | 78.91% | 4,218 |
| Newer PRO pair | 15,935 | 79.67% | 4,065 |

The Actions run records total and job runtime; the operational record includes the deployment command duration and staged package size.

## 9. Remaining blockers and recommendation

1. Establish why the same pinned snapshot produced different public manifest bytes.
2. Complete the protected DEV failure-recovery and rollback trials.
3. Rollout 404 cause remains unconfirmed.

**No-go for PRO deployment.** DEV publication stays manual while the lifecycle trials are open.
