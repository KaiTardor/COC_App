# Phase 6A · Functional hardening, capacity and visual continuity

Branch: `experiment/web-serving-poc`. Cloudflare destination: [isolated DEV](https://clanreport-web-dev.clanreport.workers.dev/). Visual reference: [public Streamlit on Render](https://clanreport.onrender.com/). Frozen Gold is read-only throughout.

**DEV deployment:** `5945c4ed-c60a-4e15-ad3d-40e6f4482d29` at 100% as of **2026-12-16 17:21:23 UTC**, current snapshot `20261206T175618Z-49a848df`, retained prior snapshot `20261203T143530Z-515d710c`. Wrangler still lists the Phase 5 version `ccf5efe6-155a-442b-9252-0baa7b3e6732` as the rollback target. The initial Phase 6A version, `50a3c6f7-1492-4ceb-ae54-de7d69d1fcf2`, supplied the three-repetition benchmark. The final normal-war capture correction passed preflight, uploaded **7** files and reused **9,812** (2.00 s asset upload, 25.68 s wall time). No bindings. All PRO stages stay local.

## Functional parity

The comparison uses the current source, not a reconstruction from Phase 5 screenshots: `app/app_pages/{start,clans,players,leagues,rankings,overview,wars,about}.py`, `app/queries/`, `app/ui.py`, `app/view_links.py`, `app/filter_labels.py` and the browser preferences script. **Verified** denotes an automated check for the stated behavior or data. **Partial** identifies follow-up; **excluded** denotes an intentional boundary.

| Area | Source behavior and Phase 6A resolution | Status / verification |
|---|---|---|
| Home discovery and preview | Search by tag/name, original two-column shortcuts, latest qualifying CWL top five, data date and methodology links. Keeps direct links from the accessible React result list. | Search ordering and visibility compared with DuckDB; preview and links covered by browser smoke. |
| Search, negative cases and recents | Scope-specific recent searches record successful matches, and the explorer keeps the submitted query in the URL. No-match, missing entity, cancelled search and asset failure are distinct. | Browser checks for positive and negative searches, in-flight cancellation, tag navigation and recents. |
| Favorites | Existing `.v1` preferences accept either the Streamlit `path` or React `kind` schema on the same origin. Favorites can be added from profiles or removed at home. | Browser persistence; no cross-origin storage access. |
| Locale | The unconfigured default is Spanish; stored preferences survive navigation and reload. `lang` is case-insensitive on legacy links, and filter values stay language-neutral. Localized seasons include an in-progress indicator. | Browser toggle and direct-link checks; browser storage is origin-scoped. |
| Clan and player explorers / headers | Original art, badge, title and observed level/season restored; hidden internal IDs remain exact strings. Profiles offer an explicit return to search. | Browser direct profile and precise ID checks. |
| Profiles and filters | Month, mode, tab, attack TH and metric are scoped per entity. A fixed-format tab shows its own format; returning to a free-format tab restores the user's selection. Reset keeps the active section and origin. Legacy share parameters retain historical/all-format meaning. | Browser filter, reset, reload and clipboard checks. |
| Clan summary, roster, normal capture and attacks | Keep observed wars, usage and known-result denominators; add direct links from summary to CWL and attacks. The Normal wars tab now filters its already-normal-only coverage rows by month, preserving both real zeros and missing captures. | Sampled DuckDB rows plus complete layout round-trip on the reference pair; browser tabs, roster links, and distinct zero/missing normal captures. |
| Clan CWL and observed groups | Group deep links preserve leading tag, scope and originating season; return links restore the profile context. Group picker and participant badges/navigable tags restored. Observed groups are never presented as official standings. | Browser legacy group URL and participants; sampled DuckDB rounds, groups and division references. |
| Player attack, defense, history and peers | Single-rival display restored; captured defenses with missing attacker TH differ from no captured defenses. Player history and weighted peer results remain separate; individual attacks are lazy. | Samples, peer exclusions/weights and the 250-row history limit remain part of the pinned contract. Browser attack, defense, comparison and history checks. |
| CWL league overview / divisions | Same season/division and round inputs; summary can open division detail directly. Titles, charts and localized division labels follow the reference. | League season and round DuckDB comparisons; browser table and filter checks. |
| Rankings and thresholds | Normal ranks players only. CWL has independent player/clan state; season, division, metric, pair and 5–100 minimum are remembered. Restored participant/sample cards, best-result text, badges and units. Ranking position uses the metric and never breaks a tie by sample. | Browser scope-switch/return-link tests and DuckDB ranking/selector samples. Ranking links restore the exact effective view. |
| Coverage and project | `/guerras` still resolves to `/estadisticas`. Monthly/format details, capture warning, distributions, methodology, legal anchors and fan-content links remain public. | Full coverage aggregates compared with DuckDB; browser route, CSV and localized anchor checks. |
| Table interaction and CSV | React tables support sort, text filter, pagination, links, overflow and export of the full filtered result, not just the current page. Numeric zero is exported as zero; null exports as an empty cell. | Browser CSV check and data/null tests. **Intentional UI difference:** no Streamlit grid dependency or exact column-toolbar recreation. |
| Error and insufficient data | Loading, empty, missing-data and transport errors have separate states. A ranking with no eligible cohort is not converted into zero; tied zero ranks remain distinct from null. Added a pre-JavaScript reload link and recovery for lazy route failures. | Browser 404/checksum, interrupted GET, no eligible rank and mathematical tie tests. |
| Remaining presentation differences | React still uses text tables for some explanatory summaries, plus its own chart tooltip and responsive table controls. It does not duplicate Streamlit widget-specific interactions or accessibility limitations. | **Partial** for exact interaction/presentation parity. Phase 6B can review these page by page. |
| Private operations | Administrative activation, private Streamlit, data-pipeline jobs, and unpublished candidate discovery stay out of public serving. | **Excluded.** Package validator checks the public allowlist. |

## Capacity approach

Phase 3's **14,215** is **14,012** distinct v2 blobs, three pointer/manifest files and a 200-path frontend reservation. The Phase 5 layout reproduced **17,501** distinct data blobs on the same pair (`20261208T052129Z-fa47f3f0` and `20261208T021449Z-ea04aa91`), an increase of **3,489** unique data paths. With the actual frontend and release controls, Phase 5 measured **17,516** total paths. The view families below account for that increase; core search, coverage, ranking and history code kept the same path counts. A hash can be shared by more than one family (for example an empty object), so family counts are not additive.

| Added data family, frozen PRO pair | Phase 5 paths | Phase 6A tuned paths | Phase 6A largest gzip bytes |
|---|---:|---:|---:|
| Clan attack breakdown | 386 | 130 | 37,083 |
| Clan CWL seasons / division reference | 130 | 34 | 29,954 |
| Clan-to-group index | 258 | 130 | 49,286 |
| Clan normal-war capture coverage | 33 | 2 | 31,507 |
| Explorer examples | 2 | 2 | 158 |
| Observed group details | 232 | 110 | 49,285 |
| League season list | 1 | 1 | 56 |
| League summaries, division/round data | 13 | 13 | 6,340 |
| Player peer benchmark inputs | 386 | 258 | 60,485 |
| Player attack breakdown | 770 | 258 | 47,150 |
| Player defense breakdown | 514 | 258 | 43,223 |
| CWL ranking preview | 2 | 2 | 313 |
| Clan roster stats | 763 | 486 | 62,980 |
| Ranking season sample hints | 0 | 2 | 123 |
| Corpus search highlights | 0 | 41 | 1,174 |
| **All distinct data blobs** | **17,501** | **15,738** | — |

Phase 5 used fixed hash buckets even for tiny families. Phase 6A reuses the existing adaptive SHA-prefix directory for keyed public views. The browser still fetches one directory and one relevant leaf. The seven monthly/format record families share their field names in the manifest and encode rows as tuples; no analytical fields were removed. The raw partition targets are 320 KiB for attack/defense data, 192 KiB for roster/peer/CWL/normal coverage and 160 KiB for group detail/indexes. A single key is kept intact. Season overview, home preview, profile headers and individual histories stay separate and lazy. Observations from different snapshots are never mixed: equal content addresses can be reused automatically, while mutable group and peer calculations remain snapshot-local.

Aggressive consolidation across pages was rejected because it transfers unrelated data. Extracting immutable season blocks may help histories with genuinely stable inputs, but late captures can change past seasons and peer references, so this phase does not assume that old months are immutable. Repeated names and other lookup tables could be dictionary-coded later; dropping names, samples or identifiers would break the public contract and was not used for savings.

The largest child per view is reported separately from the whole stage maximum. The storage trade-off is intentional: a leaf may be larger than Phase 5, but the client never reads the entire per-view dataset. CWL rates are plausibly derivable from published counts; removing them would save bytes within the same leaves and would add a second implementation for audited calculations, so they remain in this release. A smaller assets limit per view could be selected if actual slow-device detail transfers exceed expectations.

The final verified DEV stage contains **9,821 paths**, **10,179** below the Free limit. Its largest asset is the lazy chart bundle (**545,186 raw bytes**). This DEV count includes the compatibility bridge (old view assets and retained frontend chunks), so it is higher than Phase 5 even though the new view layout is smaller. PRO is packaged without that DEV-only bridge.

The newer PRO pair was first validated locally at **16,240 paths** (**81.20%**), with **1,859,252,144 raw bytes / 494,796,645 estimated gzip bytes** and a **573,292-byte** largest asset. Repartitioning only the compact peer dataset from a 192 to a 256 KiB raw target reduced the complete pair to **15,984 paths (79.92%)**, leaving **4,016** below the Free cap and **16** below the 80% target. Peer leaves went from 256 to 128 per snapshot. The largest tuned peer leaf was **61,065 gzip bytes**; the largest compact view leaf overall was **63,445 gzip bytes**. Every keyed peer row had identical decoded values before and after the retune on both snapshots (368,902 and 366,550 keys). The client still uses two reads for a keyed view.

| Complete validated package | Paths | Share of 20,000 | Headroom | Raw bytes | Estimated gzip bytes | Largest raw asset |
|---|---:|---:|---:|---:|---:|---:|
| Phase 5 pinned PRO reference | 17,516 | 87.58% | 2,484 | 2,366,948,312 | 500,046,074 | 532,227 |
| Phase 6A pinned PRO, tuned and local | 15,756 | 78.78% | 4,244 | 1,810,089,126 | 487,053,365 | 545,186 |
| Phase 6A newer PRO, tuned and local | 15,984 | 79.92% | 4,016 | 1,859,231,697 | 494,370,080 | 573,292 |
| Phase 6A DEV with compatibility bridge | 9,821 | 49.10% | 10,179 | 930,093,502 | 189,495,717 | 545,186 |

The like-for-like pinned PRO stage saved **1,760 complete-package paths**. The build reports **238** shared content hashes for the pinned PRO pair versus **40** for the newer pair; deduplication depends on the pair, even when both use the same layout. These are actual staged path counts and raw sizes, not growth projections. Gzip columns are compression estimates, while hosted transfer is measured in the browser. The validator checked every blob's SHA-256, reachable manifests, the 25 MiB per-asset ceiling, environment marker and the public asset allowlist for each complete pair.

## Search and transport

The Phase 5 cold `Clash` dependency graph, executed separately for clans and players, was:

1. Count directories → six selectivity blocks to pick one exact trigram.
2. Posting directories → partition routing → exact name postings.
3. Filter full substrings and preserve ordering → lexicon directories → group directories → five result pages.

That is 14 discovery + 10 hydration reads for the frozen DEV `Clash` sample (24 requests, ~248.5 KiB hosted). Independent clan/player lookups and sibling shards already run in parallel; the fulfilled cache and per-hash pending-request coalescing still handle repeats and overlap. Phase 6A adds a bounded 24-token accelerator selected by word frequency in the visible published corpus. The pinned manifest maps those tokens to terminal results produced by the authoritative search query; each hit uses exactly one asset and no extra lookup applies to other terms. Explicit tags, unseen substrings, Unicode and uncommon phrases use the existing exact fallback. Placement is based on the corpus, not the benchmark query list. Frequency is a proxy for query popularity; no visitor telemetry is used.

On the frozen DEV data, the Node client read **one 1,196-byte gzip-equivalent blob for `Clash`**. `Dragon` read one 1,113-byte blob; `War` and `an` stayed on the fallback at six requests each (51,418 and 65,881 bytes). These are local encoded-size estimates, excluding HTTP headers and images. The 56 ordered search lists, two histories and 52 rankings/selector sets passed against the pinned DuckDB fixture; highlights were independently compared to the source query for both entity types.

Transport telemetry records attempted, successful and failed home/search flows, failed stage, Chromium request error/resource type, retried idempotent data reads and successful timings. The primary browser keeps its default protocol. A data retry is bounded (up to two retries) and does not retry missing data or failed integrity checks. Document and entry-resource failures remain possible; the static entry now shows a reload link when JavaScript never mounts.

### Hosted measurements

The three-repetition Chromium run on the initial Phase 6A version used HTTP/2 and HTTP/3 (47 and 48 successful home navigations, respectively). Desktop was unthrottled; mobile used a Pixel 7 emulation, 120 ms added latency, 200 kB/s downstream, 75 kB/s upstream and 4× CPU slowdown. A cold context does not purge the CDN. Each warm query repeats the same page and query in the same browser context. Preview is allowed to settle before search timing. The table shows median / nearest-rank p95 / max for successful attempts, with failures included in the denominator.

| Default browser | Success / attempts | Failed | Seconds (median / p95 / max) |
|---|---:|---:|---:|
| Desktop cold home LCP | 23 / 24 | 1 | 0.48 / 0.54 / 0.67 |
| Desktop cold search | 23 / 24 | 1 before search | 0.29 / 0.89 / 0.89 |
| Desktop warm home LCP | 24 / 24 | 0 | 0.22 / 0.36 / 0.48 |
| Desktop warm search | 24 / 24 | 0 | 0.14 / 0.17 / 0.42 |
| Mobile cold home LCP | 24 / 24 | 0 | 1.84 / 1.96 / 2.09 |
| Mobile cold search | 24 / 24 | 0 | 1.18 / 2.61 / 2.62 |
| Mobile warm home LCP | 24 / 24 | 0 | 0.79 / 0.87 / 0.96 |
| Mobile warm search | 24 / 24 | 0 | 0.46 / 0.57 / 0.66 |

- **End-to-end:** **131/132 successful, 1/132 failed (0.76%)** across all home/search, clan, player and ranking flows. For home/search alone **95/96 succeeded (1.04% failure rate)**; the cold desktop table lists the same failure for both checkpoints, not two failures. The 36 profile/ranking flows all succeeded. Phase 5 recorded eight failed home/search flows out of 96 from this workstation; smaller failure counts in a single run do not establish stable reliability.
- **Successful requests:** cold search JSON request duration median/p95 was **40/74 ms desktop** (137 reads) and **145/501 ms mobile** (138 reads). These are network resource timings excluding cache hits, distinct from end-to-end submit/render timing. Median initial home transfer was **113.5 KiB** including **4.8 KiB** of JSON across seven requests; the restored font adds an initial read. Cold mobile `Clash` took **0.61 s median** (three successes) and read **one 1,517-byte** response with headers, versus 24 requests and ~248.5 KiB in Phase 5. All 24 successful warm mobile searches transferred zero additional bytes.
- **Details:** first-chart readiness across the six first-pass visits per device was **1.22 s desktop / 4.05 s mobile** median (the player followed the clan and could reuse common assets). First-pass rankings rendered data in **0.89 s desktop / 2.27 s mobile** median; restoring populated rows from the alternate threshold took **73 / 349 ms**, with no network transfer (three visits per device).
- **Root-cause evidence:** the failed flow stopped before search: the entry module and stylesheet were both cancelled with `ERR_NETWORK_CHANGED`. Two JSON GETs also hit that error, and **both recovered with two retries total**. Other reported cancellations were third-party badge-image aborts during navigation or context closure (412; no failed flow attributable to them). Chromium NetLog recorded network/IP-address change notifications and HTTP/2 session closures tagged `ERR_NETWORK_CHANGED`; three of the four affected URL start-job entries were logged at the same timestamp as a network/IP change event. Curl also encountered a TCP connection failure during compatibility capture. This identifies the browser's network-change handling as the immediate cause in observed cases; it does not identify which workstation or network component initiated it. No Phase 6A timings were forced to HTTP/1.1.

The raw benchmark outputs (`attempts.json`, `reliability.json`, `failures.json`, `samples.json`, `summary.json` and the optional `CLAN_NETLOG` file) are saved locally under `$HOME/.cache/clanreport-phase6a`. Initial transfer rose from Phase 5’s 100.8 KiB to 113.5 KiB with the font and richer initial metadata. The mobile LCP and search tail remain within the earlier 2.5 s and 3 s targets for this run's successful attempts.

The first default-protocol pass immediately after the final correction completed **41/44 flows** (**6.82% failed**), including **29/32 home/search flows** (**9.38% failed**) and **12/12 detail/ranking flows**. The three desktop failures all stopped before search when the new entry module returned HTTP 404. There were no JSON retries in that pass. The same hashed entry, entity and chart resources later returned HTTP 200 on checks. The timing is consistent with a rollout availability window; the edge logs needed to identify the cause of those 404s were not available. For the eight successful cold mobile attempts, LCP was **1.78 s median / 1.88 s max** and search **1.12 s median / 2.52 s max**, including `Clash` at **0.64 s** and one JSON request. This smaller run does not support a p95.

A separate fresh-browser pass after the rollout completed **44/44 flows** (**0% failed**, no first-party request errors or JSON retries), including **32/32 home/search flows** and **12/12 detail/ranking flows**. Cold mobile LCP was **1.74 s median / 1.77 s max**, and cold mobile search **1.11 s median / 2.58 s max** (eight samples each); `Clash` took **0.61 s** with one search-data request. These are separate runs of the same version; a clean later pass does not erase the rollout failures.

## Controlled quiet period

The only workspace traffic to Cloudflare DEV was suppressed from **11:59:33 to 12:26:04 UTC on 16 December 2026** (26 min 31 s). The scheduled 15-minute probe was cancelled when the agent server restarted; the first subsequent request was the manual fresh desktop Chromium probe. Requests to Render and local checks used different hosts. The active deployment was still Phase 5, with snapshot `20261206T175618Z-49a848df`. First request: **HTTP/2 200**, Madrid edge, **HIT**, **222 ms TTFB**, **488 ms FCP**, **668 ms LCP**, **782 ms to visible KPIs**, no Chromium request error. Results are one desktop observation. External public traffic and origin inactivity could not be verified; an edge HIT cannot measure a cold origin start.

For a repeat, record the UTC start of the quiet window, suspend the workspace's DEV browser and probe traffic, then run `node experiments/web_serving/frontend/tests/idle-probe.mjs` as the first visit after the interval. Use a fresh browser context and retain the result even if the first request fails.

## Visual continuity and frontend inventory

The live reference was inspected on desktop and mobile, including scoped profile links and the observed group. Its design comes from `.streamlit/config.toml` and `app/static/clanreport.css`; the React palette and assets were reconciled directly with those sources.

| React area | Reusable modules and original conventions restored |
|---|---|
| `/` | `Home` in `main.tsx`: game archive search, original pixel-art destinations and two-column gradient tiles, favorites, preview and policy/methodology links. |
| `/clanes`, `/jugadores`, `/clan/:tag`, `/player/:tag` | `Entity.tsx`: searchable explorer, badge or helm, section-colored profile hierarchy, compact tabs, filters and KPI panels. |
| `/cwl`, `/cwl/grupo/:group` | `PublicSections.tsx`: gold CWL identity, season/division controls, samples, suggested group and participant navigation. |
| `/rankings` | `Rankings.tsx`: lavender ranking identity, format tabs, comparison/season/division controls, advanced thresholds, result cards and linked rows. |
| `/estadisticas`, `/guerras`, `/proyecto` | Coverage cards/charts, expandable analytical detail, project anchors and legal references. |
| Shared controls | `ui.tsx`: selection, locale, sorting/filtering/CSV, share and favorite utilities, KPI cards, data/missing states. `data.ts`: snapshot-aware static reads, hashing, cache, cancellation and ranking/search semantics. |
| Charts | `plots.tsx` and lazy `Chart.tsx`: SVG line/bar/stacked charts, original CWL orange/normal blue and muted category accents, localized legends, resistance to resize, expandable text alternatives. The TH matrix uses an overflow-safe HTML table. |
| Branding and layout | `style.css`: near-black `#0C0B0B`, warm surface `#1D1917`, ink `#F6EEE8`, edge `#59483D`, action `#F58A3A`; original coral/blue/gold/lavender section tints, Silkscreen heads, system body text and the existing pixel-art SVG logo. Original navigation groups are in a desktop sidebar, collapsing via an accessible menu below 768 px. |

Mobile keeps local table scrolling, keyboard-visible focus, reduced-motion handling, two-column shortcut art, and CSS breakpoints that collapse the wider chart and filter grids. Streamlit and DEV point at different pinned data and publication dates, so values are not screenshot parity assertions. Further work on table/chart density, small-screen sidebar layout, chart hover details and any substantial aesthetic proposals belongs in the collaborative Phase 6B review.

### Side-by-side screenshots

Render is on the left and the final Phase 6A DEV release on the right. Each pair uses Spanish, the same navigation target where supported, and the same viewport (1440 × 900 desktop or 390 × 844 mobile). The observed-group panel is inline on Render and a directly addressable route on DEV. Render intermittently returned 503 during capture. The immediate post-release DEV capture completed **12/20**; eight desktop pages timed out before rendering a heading. A later fresh-browser run completed **20/20** and supplied the final comparisons. These runs are separate from the performance benchmark.

| Page | Desktop | Mobile |
|---|---|---|
| Home | [Comparison](screenshots-phase6a/desktop-home.webp) | [Comparison](screenshots-phase6a/mobile-home.webp) |
| Clan explorer | [Comparison](screenshots-phase6a/desktop-clans.webp) | [Comparison](screenshots-phase6a/mobile-clans.webp) |
| Clan profile | [Comparison](screenshots-phase6a/desktop-clan.webp) | [Comparison](screenshots-phase6a/mobile-clan.webp) |
| Player explorer | [Comparison](screenshots-phase6a/desktop-players.webp) | [Comparison](screenshots-phase6a/mobile-players.webp) |
| Player profile | [Comparison](screenshots-phase6a/desktop-player.webp) | [Comparison](screenshots-phase6a/mobile-player.webp) |
| CWL leagues | [Comparison](screenshots-phase6a/desktop-cwl.webp) | [Comparison](screenshots-phase6a/mobile-cwl.webp) |
| Observed CWL group | [Comparison](screenshots-phase6a/desktop-group.webp) | [Comparison](screenshots-phase6a/mobile-group.webp) |
| Rankings | [Comparison](screenshots-phase6a/desktop-rankings.webp) | [Comparison](screenshots-phase6a/mobile-rankings.webp) |
| Data coverage | [Comparison](screenshots-phase6a/desktop-coverage.webp) | [Comparison](screenshots-phase6a/mobile-coverage.webp) |
| Project | [Comparison](screenshots-phase6a/desktop-project.webp) | [Comparison](screenshots-phase6a/mobile-project.webp) |

## Reproduction

Use the isolated DEV configuration and durable local output paths. The four Phase 5 snapshots are pinned; `20261216T060704Z-16925c2c` is an additional already-published PRO snapshot fetched through `remote_publication` and `download_snapshot`, with its existing manifest and Parquet checks. No synchronization/job or publication was triggered.

```bash
PYTHON="$HOME/.venvs/coc-app/bin/python"
BASE="$HOME/.cache/clanreport-phase6a"
WEB=experiments/web_serving/frontend
# Set GOLD_ROOT and ID for the publication being built.
# Omit --retain-layout when building local PRO packages.
"$PYTHON" -m web.publish --root "$GOLD_ROOT" --snapshot-id "$ID" --out "$BASE/v1-$ID"
"$PYTHON" -m web.optimize build "$BASE/v1-$ID/$ID" "$BASE/v2-$ID"
"$PYTHON" -m web.public_views --phase5-layout --root "$GOLD_ROOT" \
  --snapshot-id "$ID" --base "$BASE/v2-$ID" --out "$BASE/phase5-$ID"
"$PYTHON" -m web.public_views --root "$GOLD_ROOT" --snapshot-id "$ID" \
  --base "$BASE/v2-$ID" --retain-layout "$BASE/phase5-$ID" --out "$BASE/phase6-$ID"
"$PYTHON" -m web.verify_public_views "$GOLD_ROOT/$ID" "$BASE/phase6-$ID" \
  "$BASE/views-$ID.json" --compare-layout "$BASE/phase5-$ID"
# Local PRO only: produce the tuned variant before assembling the retained stage.
"$PYTHON" -m web.repartition_view "$BASE/phase6-$ID" "$BASE/tuned-$ID" peers --raw-kib 256
```

For DEV `--retain-frontend`, save the previous version's entry assets and two manifests, along with older referenced ranking scopes and peer blobs. A rebatch of weighted peer data can differ in the last floating-point bits; the guard compares the unchanged roots against the old manifests and takes the exact old peer bytes when needed. New reads use the compact layout. Old browsers holding the previous pinned manifest can still read their original addresses.

```bash
npm run build --prefix "$WEB"
"$PYTHON" -m web.dev_release --current "$DEV_V6" --previous "$DEV_PREV_V6" \
  --retain-frontend "$PHASE5_LIVE" --dist "$WEB/dist" --out "$DEV_STAGE"
"$PYTHON" -m web.dev_release --local-pro --gold-root "$PRO_GOLD_ROOT" \
  --current "$PRO_V6" --previous "$PRO_PREV_V6" --dist "$WEB/dist" --out "$PRO_LOCAL_STAGE"
"$PYTHON" -m web.capacity_review "$PRO_V6" "$PRO_PREV_V6"
"$PYTHON" -m unittest discover -s tests -q
"$PYTHON" -m unittest web.test_edges web.test_dev_release -q
```

For browser verification set `CLAN_ORACLE` to `v3_oracle.py` output, `CLAN_VIEWS_ORACLE` to `verify_public_views.py` output, `CLAN_SITE` to the complete stage, and `CLAN_PHASE5_SITE` to the saved predecessor bundle/manifests. `CLAN_LAB_URL` points to loopback for preflight and to Cloudflare for hosted checks. `npm test --prefix "$WEB"` runs the functional suite. Only the DEV stage goes into Wrangler:

```bash
export CI=1 WRANGLER_SEND_METRICS=false WRANGLER_HIDE_BANNER=true
CFG=experiments/web_serving/cloudflare/wrangler.dev.jsonc
npx --yes wrangler@4.173.1 deploy --config "$CFG" --assets "$DEV_STAGE" --no-autoconfig --dry-run
npx --yes wrangler@4.173.1 deploy --config "$CFG" --assets "$DEV_STAGE" --no-autoconfig --message 'Phase 6A DEV'

DEV=https://clanreport-web-dev.clanreport.workers.dev
CLAN_WAIT_PREVIEW=1 CLAN_REPETITIONS=3 CLAN_NETLOG="$BASE/hosted-netlog.json" \
  node "$WEB/tests/hosted-lab.mjs" "$DEV" "$CLAN_ORACLE" "$BASE/hosted-default"
node "$WEB/tests/visual-reference.mjs" https://clanreport.onrender.com "$BASE/render"
node "$WEB/tests/visual-reference.mjs" "$DEV" "$BASE/dev-visual"
"$PYTHON" -m web.visual_compare "$BASE/render" "$BASE/dev-visual" experiments/web_serving/screenshots-phase6a
```

If rollback is needed, `npx --yes wrangler@4.173.1 rollback ccf5efe6-155a-442b-9252-0baa7b3e6732 --config "$CFG"` targets the predecessor. Phase 6A validated its retained resources and browser behavior; it did not switch live traffic back.

## Regression verification

- **23** repository tests and **8** serving/edge/release tests passed. Vite and TypeScript passed; Vite flags the **545 kB** lazy ECharts chunk at its default advisory threshold.
- **24** local Playwright checks passed against the verified DEV stage, including the throttled loopback and legacy Phase 5 rollback/browser checks (23 in the main run; one supplemental entry-script failure/reload test). The Cloudflare-only check is skipped over loopback.
- DEV current and retained previous passed respectively **76** and **73** expanded-view DuckDB checks. Pinned PRO current and retained previous passed **86** and **103**; the newer PRO passed **103**. Each also compared all coverage arrays and global totals. The layout comparison walks every used key for both DEV and both pinned PRO snapshots, comparing every field/row with the prior view layout. Float equality in the analytical comparison tolerates last-bit differences.
- A retained-PRO browser exercise exposed a missing type discriminator in the already-normal-only capture data. After correction it displayed **0 wars / no capture sample** for an empty selection and **1 war / 0 captured own attacks** for a populated selection. The DEV regression now asserts the observed-war number rather than checking the KPI label alone.
- The staged DEV browser verified that a Phase 5 app with its original manifest still renders rankings and weighted peers, and a Phase 6A app changes the pinned snapshot only after explicit refresh. An injected failed entry module preserves a working reload link. An injected asset connection reset recovers in one data retry; injected missing or corrupt JSON surfaces an error.
- The initial DEV revision passed **24** hosted Playwright checks. Immediately after the corrected release, **22/24** passed; both affected tests (one player route showing asset-unavailable and one home page remaining at the document reload fallback) passed on isolated rerun. The strengthened clan capture test passed in the full hosted run of the corrected release. **7** feature and responsive checks passed on the newer PRO pair over loopback, and the weighted-peer browser check passed again on the tuned package. A separate pinned-PRO Node run passed **56** search lists, **2** histories, and **52** ranking/selector cases.
- One throttled loopback run reached home KPIs in **2.08 s**, then completed `Clash` in **0.45 s** with one 1,196-byte JSON transfer. This is a local run with simulated network/CPU, independent of hosted transport measurements.

## Readiness and follow-up

The DEV build is ready for collaborative Phase 6B review. Compare the paired screenshots page by page before agreeing on refinements to profile-header density, shortcut art scale, chart legends/tooltip detail and the navigation drawer. Keep default-protocol validation as a release check and verify that the entry and route assets are available after a new version activates. The single-workstation transport evidence supports testing another network and physical devices; it does not justify disabling HTTP/2 or HTTP/3. The next quiet-period check should target the Phase 6A deployment itself, since the controlled interval here ended before upload.

Treat the 80% PRO goal as a guardrail, not a forecast. The newer tuned pair is only 16 paths below that warning, so another real publication can raise occupancy even at a similar data volume. Validate a real publication rollover against the same asset ceiling and inspect detail transfer tails before any production decision. Retain both snapshots and the compatibility bridge during the DEV rollout window. This release adds no production cutover and leaves the upstream jobs, stores, Render app and administrative components untouched.
