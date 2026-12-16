# Phase 3 · Static serving and web prototype

This work is isolated on `experiment/web-serving-poc`. There is no Cloudflare deployment or dependency on Render, Streamlit, Databricks credentials, or the activation Worker at request time.

```mermaid
flowchart LR
  G["Pinned local Gold Parquet + source manifest"] --> A["Python / DuckDB<br/>v1 public projections and candidate aggregates"]
  A --> P["v2 packer<br/>summaries, adaptive search, hybrid rankings"]
  G --> F["Observed ranking filters"]
  P --> V["Independent, verified snapshot manifests"]
  F --> V
  P --> B["Shared SHA-256 JSON blobs"]
  V --> C["Stage two coherent versions<br/>one current pointer per environment"]
  B --> C
  C --> H["Static asset host / local gzip lab"]
  H --> R["React + TS + Tailwind<br/>snapshot-scoped client"]
```

## What changed

- **Partitioning:** adaptive binary SHA-256 prefixes for search and compact ranking cohorts; fixed hash buckets for tag lookup and profiles; two-level routing for search directories and lexicon pages. Binary subdivision avoids multiplying a slightly oversized 16-way hash partition into sixteen tiny files. Profile headers now hold totals, numerators, denominators and monthly chart points. History is still available in separate buckets, fetched only on demand.
- **Search:** exact tags first, then exact names and then substring results in the Gold sort order. Clan visibility and the cap of 15 per entity are unchanged. The tag alphabet and lengths are derived from published tags and only skip lookups that cannot match. A compact, sharded approximate frequency table picks a selective trigram. Collisions overestimate frequency; a zero proves absence. The selected posting still verifies the **complete normalized name**. Short results retain the top rows per real substring; within each shard, repeated cards are indexed once. Direct analytical lookup supports one character and empty strings for parity; the UI preserves the existing two-character gate.
- **Rankings:** retain compact candidates for small cohorts. For larger cohorts, store only changes in the complete top 100 as the minimum goes from 5 to 100. Only alias the destruction and general populations after checking all candidate fields for equality. Publish filter choices from the pinned Gold snapshot, including observed filters with no eligible ranking. Matchup selectors use sample histograms; the UI handles no eligible candidates and invalid URL parameters. Minimum precedes ranking; equal rounded metrics share a position, with sample and tag ordering the rows.
- **Typed client:** validates the pointer, manifest hash, requested blob hash and JSON media type; uses a bounded in-memory cache per snapshot. Navigation stays pinned. Explicit refresh constructs a new client and invalidates the old cache. Search requests abort when superseded. The chart chunk and profile detail load separately. Labels reuse where practical the Spanish and English wording from `app/messages.en.json`.

## Publication, rollback and garbage collection

Publish only the staged static directory plus the built frontend. It contains `/current.json`, `/versions/<snapshot_id>.json` and `/blobs/<sha256>.json`; reports, fixture files and raw Gold are outside it. JSON content serialization is deterministic, and bucket/list ordering is stable. A snapshot ID and its dates live in the manifest, not in data blobs. A blob shared by two manifests is actually **one deployed path**. The local packer verifies file sizes and hashes before atomically making the staged directory available. It rejects mixed catalogues and a combined layout beyond the specified asset budget.

Serve `current.json` and HTML with revalidation, and fingerprinted blobs and JS/CSS with immutable caching. Keep both data manifests **and both frontend bundle generations** during the agreed retention window. Rollback should publish a new pointer to the previous manifest while still retaining both sets, rather than restoring an old deployment which never included the new files. Garbage collection for a new staging directory is the union of paths referenced by the retained publications; drop older paths only after they are outside the retention window. An expired tab can recover via **Check for updates** without mixing snapshots. A two-snapshot window is a version count, not a time guarantee at several publications per day.

Cloudflare [can skip uploading unchanged hashes](https://developers.cloudflare.com/workers/static-assets/direct-upload/), but its per-version limit counts the complete manifest of **deployed paths**. Keeping the same bytes at two paths does not buy quota. Our SHA-256 names are an application contract, independent of Wrangler’s upload hash. No upload or Cloudflare storage saving was observed remotely. See also [version skew](https://developers.cloudflare.com/workers/versions-and-deployments/version-skew/).

## Measured packing and retention

Pinned inputs: PRO `20261208T052129Z-fa47f3f0`, previous PRO `20261208T021449Z-ea04aa91`, and DEV `20261206T175618Z-49a848df`. These are local snapshots. The v1 PRO figures are the measured Phase 2 baseline. v2 counts unique blobs before staging; a stage adds its manifests and pointer.

| PRO dataset | Phase 2 files | Final unique v2 blobs | Final gzip |
|---|---:|---:|---:|
| Search, including cards and lexicon directories | 4,990 | 4,769 | 107.1 MiB |
| Profile headers / compact summaries | 1,024 | 834 | 26.1 MiB |
| Histories / individual attack detail | 3,072 | 1,411 | 66.5 MiB |
| Rankings and filter selectors | 352 | 99 | 1.5 MiB |
| Aggregates and v1 publication metadata | 4 | 2 | 0.02 MiB |
| **Total** | **9,442** | **7,115** | **201.2 MiB** |

| Layout experiment | Independent PRO assets | Largest raw asset | p95 gzip per asset | Largest gzip asset |
|---|---:|---:|---:|---:|
| v1 fixed partitions | 9,442 | 1,766 KiB | 48 KiB | 614 KiB |
| First adaptive pass, 16-way hash splits | 9,003 | 520 KiB | 56 KiB | 168 KiB |
| Binary splits, wider search partitions | 5,015 | 520 KiB | 133 KiB | 155 KiB |
| Final binary, narrower short results, paged directories and profile summaries | 7,115 | 520 KiB | 56 KiB | 101 KiB |

The final profile summaries for the two oracle tags took **29 KiB for the clan and 59 KiB for the player**, in two requests each. History is optional: the two separate history actions transferred 41 and 79 KiB, respectively, including their cold directory requests. The prior v2 profile view requested 73 and 139 KiB before showing the chart. The final change reduces initial profile transfer and leaves the detail data available.

**Deduplication between consecutive PRO snapshots:**

| Measure | Observed |
|---|---:|
| Independently generated unique blobs, current / previous | 7,115 / 7,111 |
| Identical content hashes across the two | 214 |
| Logical routes unchanged / modified / new / removed | 263 / 6,892 / 17 / 7 |
| New content hashes vs previous snapshot | 6,901 |
| Actual retained paths, including manifests and pointer | **14,015** |
| Reserved paths including 200 for frontend and prior bundles | **14,215 / 20,000** |
| Raw / gzip bytes in the complete staged pair | 1,505,580,772 / 418,922,750 |
| Bytes saved by sharing blobs vs two independent sets | **6,210,362 raw / 2,513,510 gzip** |

This leaves **5,785** paths of headroom, versus 915 in Phase 2. Most of the gain is repackaging, not content sharing. The measured snapshots retained about the same entity counts but revised data spread across partitions; even small changes invalidate a blob. For comparison, the v1 manifests contained 2,373 shared distinct digests (2,379 unchanged version-relative logical paths), though v1 still shipped both path prefixes. An unchanged blob need not be uploaded again if Cloudflare already has it; for the final PRO layout the estimated update benefit from this previous snapshot alone is about **6.2 MB raw**, not a guarantee of billed or transferred bytes. An independent full build of the intermediate binary layout reproduced the same logical paths, digests and sizes as its incremental rebuild.

**Generation:** full final v2 PRO build from verified v1 took **160 s wall, 160 s process CPU**, with **1.89 GiB peak RSS** and **0.74 s** spent hashing new blob payloads. Of that, search took ~67 s, histories ~40 s, profile summaries ~22 s, hybrid rankings ~6 s and the public scan ~24 s. The measured Phase 2 step took 178 s for that PRO snapshot; therefore allow about **5.6 minutes per fresh publication before staging and upload**. Pair materialization with local Gold and blob verification took **25.5 s wall / 15.6 s CPU / 189 MiB peak RSS**. Repacking the previous PRO from v1 with same-snapshot reuse of history/rank blobs took ~119 s; DEV with reuse took ~55 s. Reuse here verifies/stages bytes locally and does not infer that upstream partitions are unaffected. A fresh publication can skip unused work only where Gold versions or partition dependencies prove it safe; digest comparison already allows immutable reuse after generation.

## Search and ranking results

On **20 common-to-both lab queries by name**, including unsuccessful and short queries, the final comparison is:

| Layout | Median / p95 / max gzip | Median / p95 / max requests |
|---|---|---|
| Phase 2: fixed hash, first trigram | 100 / 284 / 325 KiB | 5.5 / 19 / 19 |
| Phase 3: adaptive, selective trigrams, paged hydration | **96 / 285 / 331 KiB** | **11 / 32 / 32** |

The final packing substantially reduces retained paths, but does **not** solve the long-query tail. Search typically inspects fewer names, but extra directory requests and fetching cards scattered across lexicon pages can offset that gain. Local Node measurements on this set put client reads, hashing, parsing and selection at **11 ms median / 39 ms p95**; these times exclude HTTP. The table counts gzip bodies and actual asset requests in a fresh client beginning after snapshot bootstrap. MiB/KiB use binary units. The earlier Phase 2 98 KiB figure used its full set of common terms, not this intersection.

| Term | Names or short candidates examined | Candidate discovery gzip | Card hydration gzip | Total / requests |
|---|---:|---:|---:|---:|
| `#20YYQLCY8` | 0 | 42 KiB | 12 KiB | 54 KiB / 7 |
| `a` (API/contract test) | 32 | 58 KiB | 0 | 58 KiB / 6 |
| `an` | 32 | 70 KiB | 0 | 70 KiB / 6 |
| `War` | 32 | 51 KiB | 0 | 51 KiB / 6 |
| `sajad` | 292 | 100 KiB | 11 KiB | 110 KiB / 15 |
| `Clash` | 2,307 | 110 KiB | 130 KiB | 240 KiB / 23 |
| `Dragon` | 1,722 | 128 KiB | 157 KiB | 285 KiB / 26 |
| `zzzzzz` | 556 | 128 KiB | 128 KiB | 256 KiB / 32 |
| `the` + unlikely Unicode suffix (no match) | 0 | 70 KiB | 0 | 70 KiB / 10 |

The short-route candidate count is the size of the retained preordered lists before exact-tag precedence and the final truncation, not the total number of matching names. In v1, the first-trigram lists for `Clash`, `Dragon` and the unlikely Unicode suffix visited 2,952, 2,739 and 7,729 names respectively; v2 reduces those to 2,307, 1,722 and zero. Terms are illustrative; no real frequency data were available. Empty analytical lookup is exercised for parity but excluded from this table.

**Rankings:** verified **3,750 populated cohort/metric combinations × 96 minimums = 360,000 cases** in the layout. The exhaustive local verification checks exact candidate retention or hot results at the **9,472 observed sample boundaries**; between boundaries eligibility and ordering cannot change. It includes all supported seasons, modes, divisions, TH pairs and metrics with candidates. Empty scopes and filters are served from Gold-derived selectors as empty results. The browser data client was also independently compared to **52 actual DuckDB ranking queries** (including CWL, normal wars, missing samples, divisions, different stars/triples/destruction and clan metrics), plus selectors and specific edge fixtures. This is not a claim of 360,000 independent DuckDB executions.

The hybrid kept **3,663 cold combinations** reconstructable and materialized **87 hot combinations** (180 threshold variants before blob dedup). The largest hot response pack was **2.0 KiB gzip**; the 52-query client sample had **7.1 KiB median / 43.4 KiB p95** and at most four requests for the rank itself, versus up to **614 KiB gzip** in the Phase 2 candidate layout. Materializing every populated combination would produce **2,099 unique result blobs**, even after content dedup, before adding routing metadata. The hybrid needs only 99 ranking-family blobs in this package.

## Growth, bundle and deployment decision

The growth model extrapolates from the measured files; it does not create simulated Gold rows. Growth in players applies at 100% of the increment; clans at 40%, wars 55%, participations 80%, attacks 70%, eligible candidates 65%, and short vocabulary 35%. The count column models keeping per-file payload near the measured level. The maximum-size column instead models holding shard counts fixed. Neither assumes real popularity or skew at scale.

| Scale | Approx. gzip for one version | Two versions + frontend, no reuse | If measured shared fraction persists | Max gzip asset, fixed count |
|---|---:|---:|---:|---:|
| 1× (measured base; modeled counts) | 201 MiB | 14,433 | 14,219 | 101 KiB |
| 3× | 500 MiB | 35,565 | 35,033 | 304 KiB |
| 5× | 799 MiB | 56,685 | 55,836 | 506 KiB |
| 10× | 1,545 MiB | 109,497 | 107,853 | 1,013 KiB |

The actual 1× pair with reservation is 14,215, not the equal-size projection. DEV is separate: the measured DEV stage is **4,375 paths**, about 86.5 MiB gzip; only one DEV snapshot was packed. By 3×, neither widening shards blindly nor retaining the same transfer sizes fits both goals. A Worker reading the same static paths would not fix file count. Evaluate more efficient search card delivery and separating large detail data from short-lived publication changes before changing infrastructure or retention policy.

[Cloudflare’s current Free limits](https://developers.cloudflare.com/workers/platform/limits/) are 20,000 assets per Worker version and 25 MiB per asset; assets that bypass code are [free and unlimited](https://developers.cloudflare.com/workers/static-assets/billing-and-limitations/). Dynamic requests would share the account’s 100,000 requests/day with existing Workers and run under 10 ms CPU and 128 MB per isolate. [Workers Builds](https://developers.cloudflare.com/workers/ci-cd/builds/limits-and-pricing/) Free includes 3,000 min/month, one concurrent build and a 20-minute timeout. Six daily full data builds at 5.6 minutes would use roughly 1,000 min/month before staging, uploads, previews and failures if run there; an external runner is an option. No actual account usage, Cloudflare upload throughput or Cloudflare latency was measured.

**Frontend performance:** the Vite build emits four files before attaching data: HTML, CSS (~3.6 kB gzip), entry JS (~89.6 kB gzip) and a lazy ECharts chunk (~172 kB gzip as reported by Vite). In Chromium at a 390 px viewport, 120 ms simulated latency, 200 kB/s downstream, 4× CPU slowdown and no HTTP cache, home reached visible KPIs in **2.2–2.3 s** with **6 requests / 94.5 kB transferred body bytes**, including **3 data requests / 1.9 kB**. A subsequent `Clash` search used **23 requests / 246 kB** and took **2.5–2.6 s**, with **68–97 ms** of page script time across two runs. These are loopback lab runs, not CDN measurements. They suggest request depth and hydration matter more than local computation.

**Chart selection:** the same four-point representative time series fit a 412 px emulated phone with both libraries and both rendered the expected tooltip value. The production modular ECharts chart chunk was **504 kB raw / 170 kB gzip** with the lab compressor; Plotly.js Basic was **1,194 kB raw / 404 kB gzip**, despite being its smaller distribution. Plotly rendered faster in the single raw-library sample (~89 vs ~113 ms), so the choice is based on transport, SVG resize, the ARIA label and small maintained wrapper, not chart-speed superiority. The prototype also provides a keyboard-accessible text view; it does not claim full chart accessibility conformance.

**Recommendation:** ready for an **isolated, static Cloudflare DEV trial once approved**. Use it to validate MIME/cache behaviour, SPA routes, retained assets during rollback and cold mobile p95. The local search still misses the 100 KiB target in the tail. Before adding a Worker, try reducing hydration fan-out or using smaller projections for the displayed results, then compare actual end-to-end trials. If a minimal same-origin read Worker proves materially better, keep it limited to public lookup, with no analytical joins or administrative bindings. This is not ready for a PRO cutover. DEV still lacks equivalent automatic `export_gold`; nothing in Phase 3 changes that.

## Frontend and screenshots

`frontend/src/data.ts` owns the protocol and ranking/search logic; `main.tsx` provides the routed views and independent loading/error states; `Chart.tsx` is a lazy modular ECharts chart with a text data view; `style.css` provides the Tailwind foundation. Home, search, clan and player routes, and rankings use the same staged data. Only the vertical slice is implemented. Full Streamlit tabs, legacy shared-link translation, favourites and visual redesign remain outside this phase.

- [Home on mobile](screenshots/home-mobile.png)
- [Combined search on desktop](screenshots/search-desktop.png)
- [Clan profile on mobile](screenshots/clan-mobile.png)
- [Player profile on mobile](screenshots/player-mobile.png)
- [Rankings on desktop](screenshots/rankings-desktop.png)

**Validation passed:** 56 search result lists, two compact profile summaries and exact underlying histories, 52 rankings and their applicable selectors against the pinned Python/DuckDB oracle; eight Chromium tests (including cancellation, precise large IDs, responsive layouts, URL recovery, snapshot pinning and asset corruption); five Phase 2 edge tests and 23 existing app tests. A separately served DEV build pinned the DEV snapshot and rendered real search results. Tests scan the public protocol and bundles for administrative configuration; the packaged blob scan and strict allowlisted source projections remain the primary controls.

**Files added in Phase 3:** `optimize.py`, `v3_oracle.py`, `v3_validate.py`, `lab_server.py`, this report, five referenced PNGs, and the isolated `frontend/` project (source, Vite/Tailwind config, npm lockfile, Playwright and benchmark scripts). Phase 2 files and production entry points are preserved.

## Reproduce locally

From the repository root, run the [Phase 2 publisher commands](README.md#reproducir) if you do not already have the three verified v1 packages. This reads the existing snapshots without following `latest.json`. Set `V1` to the parent of the Phase 2 output folders (`pro`, `prev`, `dev`) and use a fresh `OUT`. Leave several gigabytes available for output.

```bash
PYTHON="$HOME/.venvs/coc-app/bin/python"
V1=/tmp/opencode/clan-poc-repro
OUT=/tmp/opencode/clan-phase3-repro
WEB=experiments/web_serving/frontend
PRO=20261208T052129Z-fa47f3f0
PREV=20261208T021449Z-ea04aa91
DEV=20261206T175618Z-49a848df
mkdir -p "$OUT"

"$PYTHON" -m web.optimize build "$V1/pro/$PRO" "$OUT/pro"
"$PYTHON" -m web.optimize build "$V1/prev/$PREV" "$OUT/prev"
"$PYTHON" -m web.optimize build "$V1/dev/$DEV" "$OUT/dev"
"$PYTHON" -m web.optimize package "$OUT/pro" "$OUT/site-pro" \
  --previous "$OUT/prev" --gold-root data/snapshots
"$PYTHON" -m web.optimize package "$OUT/dev" "$OUT/site-dev" \
  --gold-root data/snapshots-dev

npm ci --prefix "$WEB"
CLAN_DATA_DIR="$OUT/site-pro" npm run dev --prefix "$WEB" # http://127.0.0.1:5173
```

For checks against the built app, run the following; the loopback lab server stays running while the test commands execute in another shell. Use Node 22.12+ and a Playwright Chromium installation (`npx playwright install chromium` from the web directory, or set `CLAN_CHROMIUM` to a local executable).

```bash
npm run build --prefix "$WEB"
"$PYTHON" -m web.lab_server --site "$OUT/site-pro" --dist "$WEB/dist"
```

```bash
"$PYTHON" -m web.v3_oracle "data/snapshots/$PRO" "$OUT/oracle.json"
node "$WEB/tests/data-lab.mjs" "$OUT/site-pro" "$OUT/oracle.json" "$OUT/pro/report.json" "$OUT/client.json"
"$PYTHON" -m web.v3_validate "$V1/pro/$PRO" "$OUT/pro" "$OUT/prev" > "$OUT/layout.json"
CLAN_ORACLE="$OUT/oracle.json" CLAN_SITE="$OUT/site-pro" \
  CLAN_SCREENSHOTS=../screenshots CLAN_BROWSER_REPORT="$OUT/browser.json" npm test --prefix "$WEB"
"$PYTHON" -m unittest web.test_edges -q
"$PYTHON" -m unittest discover -s tests -q
```

The optional chart comparison uses `npm pack plotly.js-basic-dist-min@4.3.1` outside the repository. Extract `package/plotly-basic.min.js`, then run `node "$WEB/tests/chart-lab.mjs" <extracted-file> "$WEB"/dist/assets/Chart-*.js`. Plotly is not a dependency of the frontend.
