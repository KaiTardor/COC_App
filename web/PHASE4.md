# Phase 4 · Cloudflare DEV

## Architecture and account

```mermaid
flowchart LR
    G["Explicitly pinned local DEV Gold"] --> P["Python / DuckDB publisher"]
    P --> V["Phase 3 content-addressed artifacts"]
    F["Vite production build"] --> C["DEV-only release guard"]
    V --> C
    C --> W["clanreport-web-dev · Cloudflare Static Assets"]
    W --> B["Browser pins one manifest<br/>and verifies content hashes"]
```

The existing Cloudflare OAuth session authenticated. Read-only inspection found one reachable account, the `clanreport` workers.dev subdomain, and two pre-existing script Workers: `coc-activation-dev` and `coc-activation-pro`. Their role is documented in Phase 1; neither is an asset host. The new name was free. The account subscriptions endpoint returned an empty list. A Workers analytics query since 00:00 UTC returned no invocation rows; that is not a measurement of static traffic or a guarantee about billing. No authentication material is included in the repository or publication.

[Cloudflare’s Free limits](https://developers.cloudflare.com/workers/platform/limits/) are **20,000 asset paths per Worker version** and **25 MiB per asset**. Script invocations share the account’s **100,000/day** and Free 10 ms CPU budget. [Static Assets requests and storage are free](https://developers.cloudflare.com/workers/static-assets/billing-and-limitations/) when no script is invoked. This configuration has no application script, `run_worker_first`, account storage bindings, custom domains or paid features. The assets router serves the site and [static `200` rewrites](https://developers.cloudflare.com/workers/static-assets/redirects/) serve `/`, `/rankings`, `/clan/*` and `/player/*` from the SPA HTML. There is deliberately no catch-all SPA fallback. Misspelled JSON or paths from expired publications are genuine 404s, including address-bar navigation.

The site displays an experimental DEV banner and provides `noindex, nofollow, noarchive` through HTML and [headers](https://developers.cloudflare.com/workers/static-assets/headers/), plus a disallowing `robots.txt`. These discourage indexing; the DEV URL is public. HTML, `current.json` and manifests revalidate. Fingerprinted bundles and blobs have a one-year immutable client policy. [Cloudflare compression](https://developers.cloudflare.com/speed/optimization/content/compression/) is negotiated at the edge; there are no duplicate `.gz` or `.br` asset paths.

## Verified local release contents

| Stage | Active local DEV snapshot and its UTC publication | Complete paths | Bytes raw / estimated gzip | Headroom |
|---|---|---:|---:|---:|
| Initial | `20261203T143530Z-515d710c` · Dec 3 14:35:30 | 4,380 | 384,123,894 / 90,839,085 | 15,620 |
| Update, retains both | `20261206T175618Z-49a848df` · Dec 6 17:56:18 | 6,882 | 555,142,488 / 144,277,406 | 13,118 |
| Rollback pointer, retains both | `20261203T143530Z-515d710c` · Dec 3 14:35:30 | 6,882 | 555,142,488 / 144,277,403 | 13,118 |

Schema **2**. The first release intentionally starts from the older of two already-local DEV snapshots, making the following publication a real chronological update to the latest DEV snapshot. The final state is intended to keep the newer snapshot active. No PRO snapshot is involved.

The checked filesystem count conservatively includes `_headers` and `_redirects`, which Wrangler interprets rather than serving as uploaded assets. Largest individual file: the lazy chart bundle (**504,334 B**, 169,970 B estimated gzip). Entry JS: **279,952 B** raw, **88,770 B** gzip; CSS: **14,576 B** raw, **3,626 B** gzip. Estimated initial frontend and data: **94.6 kB gzip**, with **1.9 kB** from the pointer, manifest and global KPIs. These are local gzip estimates, not measured edge compression.

The pair shares **1,872 blobs**, with **2,501 new blobs** versus the initial data set, and saves **212,564,335 raw bytes** against independent storage of both. The guard checks the catalog and pinned local Gold manifest, verifies all hashes and references, checks that the staged blob set is reachable, and allowlists asset types and names. The guard rejects missing content, corrupted bytes, sourcemaps, environment/private files, and administrative configuration. Unit tests confirmed missing/corrupt assets, forbidden files and capacity boundary behavior. A failed stage leaves no release output and does not send anything to Cloudflare.

Capacity defaults: `--warn 80`, `--critical 90`, `--limit 20000`. Percent thresholds are configurable; the limit may be lowered but cannot exceed the validated platform cap. Warnings are report states; crossing the cap is a hard failure. It measures the complete payload including retained data and actual frontend assets. Use `--retain-frontend` when the frontend changes during a two-release retention window. Phase 3’s modeled 3× growth still exceeds the cap at the target per-asset sizes; no scaling infrastructure was introduced here.

## Reproduce the staging and release

From the repository root, use the local app Python environment and Node 22.12+. Use fresh output directories. Build public v1 then v2 for **each** DEV snapshot (if not already available).

```bash
PYTHON="$HOME/.venvs/coc-app/bin/python"
BASE=/tmp/opencode/clan-phase4-repro
WEB=experiments/web_serving/frontend
OLD=20261203T143530Z-515d710c
NEW=20261206T175618Z-49a848df
mkdir -p "$BASE"
for ID in "$OLD" "$NEW"; do
  "$PYTHON" -m web.publish --root data/snapshots-dev \
    --snapshot-id "$ID" --out "$BASE/v1-$ID"
  "$PYTHON" -m web.optimize build "$BASE/v1-$ID/$ID" "$BASE/v2-$ID"
done
npm ci --prefix "$WEB"
npm run build --prefix "$WEB"
"$PYTHON" -m web.dev_release --current "$BASE/v2-$OLD" \
  --dist "$WEB/dist" --out "$BASE/initial"
"$PYTHON" -m web.dev_release --current "$BASE/v2-$NEW" \
  --previous "$BASE/v2-$OLD" --dist "$WEB/dist" --out "$BASE/pair"
"$PYTHON" -m web.dev_release --current "$BASE/v2-$NEW" \
  --previous "$BASE/v2-$OLD" --activate "$OLD" --dist "$WEB/dist" --out "$BASE/rollback"
```

Use the already verified account or a token restricted to the intended account with Workers Scripts edit access and account read for discovery. Do not select any paid plan or add billing. Confirm the worker name and account before running a first-stage upload. These commands create or update only `clanreport-web-dev`; after the first experiment, keep the newer pair serving, rather than replaying the initial stage against an already-running site.

```bash
export CI=1 WRANGLER_SEND_METRICS=false WRANGLER_HIDE_BANNER=true
CFG=experiments/web_serving/cloudflare/wrangler.dev.jsonc
npx --yes wrangler@4.173.1 whoami
npx --yes wrangler@4.173.1 deploy --config "$CFG" --assets "$BASE/initial" \
  --no-autoconfig --dry-run
npx --yes wrangler@4.173.1 deploy --config "$CFG" --assets "$BASE/initial" \
  --no-autoconfig --message 'Phase 4 DEV: initial retained baseline'
URL=https://clanreport-web-dev.clanreport.workers.dev
node "$WEB/tests/dev-lifecycle.mjs" "$URL" "$BASE/pair" "$BASE/rollback" "$BASE/lifecycle.json"
```

The lifecycle test uses the same explicit Wrangler deploy flags for update, rollback-pointer and restoration. Rollback points the current pointer back while retaining both data sets in the deployment manifest. Retaining an inactive Cloudflare version alone does not keep its assets reachable from the active deployment. Assets older than the two-snapshot window are pruned on staging only; allow users to refresh the pinned snapshot to recover from an expired URL.

```bash
"$PYTHON" -m web.v3_oracle "data/snapshots-dev/$NEW" "$BASE/oracle.json"
node "$WEB/tests/data-lab.mjs" "$URL" "$BASE/oracle.json" "$BASE/v2-$NEW/report.json" "$BASE/parity.json"
CLAN_HTTP1=1 CLAN_LAB_URL="$URL" CLAN_SITE="$BASE/pair" CLAN_ORACLE="$BASE/oracle.json" \
  npm test --prefix "$WEB"
CLAN_HTTP1=1 CLAN_REPETITIONS=3 node "$WEB/tests/hosted-lab.mjs" "$URL" "$BASE/oracle.json" "$BASE/browser"
```

Install Playwright Chromium with `npx playwright install chromium` from the frontend directory or set `CLAN_CHROMIUM` to a compatible local executable.

For a frontend-only update, stage with `--retain-frontend "$BASE/pair"` and a fresh `--out`, using the same two verified DEV inputs. Deploy with the same `--config`, `--assets` and `--no-autoconfig` flags. A Chromium diagnostic run can set `CLAN_HTTP1=1` for the functional suite and the hosted lab; it selects HTTP/1.1 at the browser, without changing Cloudflare’s transport settings.

## Hosted observations

The service is at **[clanreport-web-dev.clanreport.workers.dev](https://clanreport-web-dev.clanreport.workers.dev/)**. Initial active version: `27fc937a-c0f2-4471-8478-f0a94c007511`. Measured initial upload: **4,378 asset files in 108.13 s**. That attempt was rejected with Cloudflare error `100324`: the server-side redirect validator rejected wildcard rules directed to `/index.html`, although the CLI dry-run passed. It did not activate an application version. Single-segment rewrites to `/` passed local Wrangler routing tests and the subsequent live deployment. Wrangler reused the already-uploaded assets: **zero data files resent**, **16.93 s wall** for the successful retry.

Real requests confirmed `/`, `/rankings` and an encoded player deep link returned HTML 200, `/current.json` returned JSON 200, and a missing blob returned 404. Home and ranking HTML negotiated Brotli and returned the `X-Robots-Tag`. The origin reported `Cache-Control: public, max-age=0, must-revalidate` for the HTML and pointer; a pointer request with `If-None-Match` returned **304**. The first sampled successful home GET after deployment took 1.11 s to first byte including connection setup.

| Successful deployment | Cloudflare version ID | Active snapshot | Wrangler wall | Files uploaded |
|---|---|---|---:|---:|
| Initial | `27fc937a-c0f2-4471-8478-f0a94c007511` | `20261203T143530Z-515d710c` | 16.93 s retry | 0 retry; 4,378 previously uploaded |
| Update, both retained | `21dd104d-5a0e-464a-b633-ee8ba02fa888` | `20261206T175618Z-49a848df` | 175.43 s | 2,503 (155.49 s; 4,377 reused) |
| Roll back the pointer | `814467bd-4198-479f-8c3e-8138731a779d` | `20261203T143530Z-515d710c` | 18.96 s | 1 pointer (1.14 s; 6,879 reused) |
| Restore latest | `2ca3b8b2-7e95-4b6e-904b-c875f85d88c9` | `20261206T175618Z-49a848df` | 17.97 s | 0 |
| **Connection-retry hardening; final active** | **`1aca7fff-76b2-44a8-9c30-db07b40d257c`** | **`20261206T175618Z-49a848df`** | **20.40 s** | **3 frontend files (2.79 s)** |

One real browser loaded the initial release before the update. After the update it opened rankings and still read its older snapshot’s selectors from the active deployment. Explicit refresh moved it to the newer version. After rollback, that same browser remained pinned to the newer release and its manifest was still fetchable; explicit refresh then returned it to the older snapshot. Restoration put the newer pointer back while retaining both data sets. These observations cover the rollout window exercised here, not an indefinite retention guarantee. An incomplete/corrupt package is rejected locally; the rejected initial Cloudflare upload above also demonstrated that uploaded bytes alone do not activate a version.

A live coverage blob returned `Cache-Control: public, max-age=31536000, immutable` with Brotli and an ETag. Account quota/analytics observations do not imply an edge-cache hit on every visit; the probes reached FRA and LHR and observed both `HIT` and `MISS`.

During the first hosted browser runs, some concurrent asset requests failed in the Windows/WSL Chromium environment with `net::ERR_NETWORK_CHANGED`; the same site worked over HTTP/1.1 in a controlled check. This did not reproduce in direct hosted data-client requests. The client now retries a connection interruption at most twice, preserving the URL, manifest and abort signal. It does not retry missing assets, bad media types or corrupted bytes. This is a resilience change, not a change to the analytical contract or a general finding about Cloudflare HTTP/2.

The final release retains both DEV snapshots and both frontend bundles. It has **6,884 paths** (34.42% of Free capacity, **13,116** remaining), **555,926,959 raw bytes**, and **144,536,226 estimated gzip bytes**. The largest asset remains **504,334 B**. Entry JS is now 280,137 B raw / 88,851 B estimated gzip; initial page data remains 1,908 B estimated gzip. The three uploaded files were the changed HTML, entry bundle and its fingerprinted lazy chart bundle.

The Cloudflare deployments API confirmed the final version serving **100%** of DEV traffic and still listed both activation Workers. Hosted functional checks passed **9 tests**: routes and refresh, back/forward, noindex and real JSON 404, combined and tag search, ranking filters, cancelled search/loading, responsive layouts and Spanish, lazy history, pinning and refresh, non-public config scanning, and null/zero handling. Corruption and transient GET errors were injected in the browser, separately from the real CDN 404 test. The Playwright single-case timing test was skipped in that suite because timings were collected by the multi-run hosted lab.

The independent data-client run against the public URL matched the **same DEV snapshot** in Python/DuckDB: **56 ordered search lists, two profile IDs/summaries and their histories, 52 rankings and their applicable matchup selectors**, plus the global totals. Observed home KPIs: 31,493 clans, 243,049 players, 54,417 combined wars and 816,800 attacks. The local release/edge suites passed eight tests, and all 23 existing app tests passed.

## Hosted performance methodology

Browser lab on the real DEV URL, from this workstation. The repeatable run selected HTTP/1.1 at Chromium, with TLS and Cloudflare caching still in use, after the default protocol encountered workstation `ERR_NETWORK_CHANGED` errors. Do not extrapolate its latency percentiles to HTTP/2 or other regions. Default-protocol smoke samples after the retry update did complete `Clash` in 1.39 s and `an` in 0.86 s over HTTP/2; a third fresh page did not reach visible KPIs, so there is no comparable HTTP/2 percentile. A controlled repeat of the lab from another network and a physical mobile device is outstanding.

Desktop viewport: 1440 × 900, no throttling. Mobile: emulated Pixel 7, 120 ms added latency, 200 kB/s downstream, 75 kB/s upstream and 4× CPU slowdown. Each term has three repetitions per device. Cold means a new browser context, not a purged CDN cache. Warm repeats the same page and query in that context, with browser cache and ETag revalidation left on. The eight-query mix is `Clash`, `War`, `an`, `oo`, `Dragon`, `zzzzzz`, a known exact DEV tag and a missing tag. Reported latencies are for successful actions; failures are counted separately. Use nearest-rank p95 only for groups with at least 20 successful observations.

The lab uses Navigation/Resource Timing for TTFB, FCP, LCP and transfer; browser `transferSize` includes HTTP headers and returns zero for locally cached resources. CDP measures script time during SPA actions. Per-document counters reset on navigation, so negative deltas from an initial instrumentation pass are discarded rather than interpreted as time saved. The lab records each asset’s start, first byte, finish and encoded/decoded sizes; these expose request sequencing and transport, but do not independently isolate decompression or JSON parsing time.

### Results

Each timing cell is **median / p95 / max**, in seconds. There were 24 successful observations per desktop group and warm mobile group, and 23 per cold mobile group. One cold mobile navigation failed before the app loaded with `ERR_NETWORK_CHANGED`; the repeated attempt is included in the warm group even though it could not inherit a full cache.

| Hosted action | TTFB | FCP | LCP | Action completion |
|---|---:|---:|---:|---:|
| Desktop home, cold | 0.21 / 0.26 / 0.39 | 0.51 / 0.84 / 1.91 | 0.77 / 1.10 / 2.34 | 1.35 / 1.73 / 2.75 |
| Desktop home, warm | 0.08 / 0.14 / 0.15 | 0.13 / 0.22 / 0.25 | 0.33 / 0.70 / 0.92 | 0.39 / 1.03 / 1.04 |
| Mobile home, cold | 0.24 / 0.30 / 0.31 | 1.29 / 1.42 / 1.46 | **1.74 / 1.87 / 1.93** | 2.39 / 2.53 / 2.57 |
| Mobile home, warm | 0.12 / 0.20 / 0.25 | 0.36 / 0.43 / 1.28 | 0.68 / 0.74 / 1.70 | 1.27 / 1.41 / 2.41 |
| Desktop search, cold | — | — | — | **0.88 / 1.39 / 1.40** |
| Desktop search, warm | — | — | — | **0.11 / 0.17 / 0.17** |
| Mobile search, cold | — | — | — | **1.49 / 3.05 / 3.12** |
| Mobile search, warm | — | — | — | **0.31 / 0.56 / 1.09** |

- **Home:** about **97.4 KiB total / 2.7 KiB data / 90.0 KiB JS** in six cold network requests for either viewport. A warm home made three network requests at median and transferred **1.23 KiB**, with zero JS transfer at median. A separate three-run per condition CDP check measured home script execution at **82/12 ms desktop** and **391/60 ms mobile**, cold/warm medians. Those are script counters, not overall render or network time.
- **Search:** cold mobile transfer **67.3 / 248.5 / 248.6 KiB**, with **7 / 24 / 24 network requests**. Cold desktop transferred **62.2 / 248.5 / 248.5 KiB** with a median of 6.5 requests. The repeated query used **zero network bytes and zero network requests** in the warm search samples; cached assets still appear in the Resource Timing entries. Median script time for cold search was **16 ms desktop / 73 ms mobile**; mobile p95 was **97 ms**, whereas its p95 network request span was **2.54 s**.
- **Profiles:** including the lazy chart, first-pass median/max **1.23/1.43 s desktop** and **2.61/3.88 s mobile**; repeated median/max **0.61/0.92 s** and **1.19/1.32 s**. Each group has six observations across two kinds; the second profile in a first pass can reuse the shell/chart. This is profile display time, not the later history action.
- **Ranking filter updates:** switching the minimum and restoring a populated ranking used **no network requests after the relevant cohort was loaded**. Populated results returned in **56 ms median / 57 ms max desktop** and **205 ms median / 206 ms max mobile** on the first pass, three observations each.

| Representative mobile search | Cold median / max | Median transfer | Median network requests |
|---|---:|---:|---:|
| `Clash` | 3.05 / 3.12 s | 248.5 KiB | 24 |
| `Dragon` | 2.51 / 2.56 s | 198.7 KiB | 24 |
| `zzzzzz` | 2.55 / 2.58 s | 152.7 KiB | 19 |
| `War` | 1.00 / 1.07 s | 53.5 KiB | 6 |
| `an` | 1.06 / 1.09 s | 68.0 KiB | 6 |
| `oo` | 1.03 / 1.03 s | 56.9 KiB | 6 |
| `#20YYQLCY8` | 1.50 / 1.53 s | 33.9 KiB | 7 |
| `#NOTFOUND` | 0.21 / 0.22 s | 0 | 0 |

Mobile home **met** the 2.5 s LCP target and both transfer targets in this run. Typical mobile search was on the 1.5 s boundary, and p95 **missed** 3 s slightly. Short query processing and exact tag detection are inexpensive; long searches pay for discovery and hydrated cards through multiple directories and shards. The transfer, network span and script measurements point to that waterfall rather than DuckDB or client ranking logic. CDN/static caching makes repeats fast, but does not reduce a given cold browser’s fan-out. A prospective change should first reduce the number or depth of requests for result cards and measure again. No Worker is justified by these samples alone.

No long-idle, 15-minute controlled comparison with Render was made. There was no Render-style start on observed visits, but the samples are from an active test window and do not establish an inactivity guarantee. Confirm default-protocol stability, cold p95 on other networks, retention over a real publication interval, and DEV `export_gold` automation before a full migration/cutover. The prototype is suitable for developing more functionality **in DEV**.

## Files and screenshots

Added `cloudflare/wrangler.dev.jsonc`, `_headers`, `_redirects`, `robots.txt` and a local-artifact ignore; `dev_release.py` and its guard tests; the hosted lifecycle, benchmark and routing checks under `frontend/tests/`; and this report. Updated the experimental frontend DEV marker, transient fetch recovery and test harness, and the DEV-capable DuckDB oracle. No production service or data pipeline code was changed.

- [Desktop home](screenshots-phase4/desktop-home.png) · [desktop rankings](screenshots-phase4/desktop-rankings.png)
- [Mobile home](screenshots-phase4/mobile-home.png) · [mobile search](screenshots-phase4/mobile-search.png)
- [Mobile clan](screenshots-phase4/mobile-clan.png) · [mobile player](screenshots-phase4/mobile-player.png)
