# Phase 5 · Public functional migration

Branch: `experiment/web-serving-poc`. Cloudflare destination: [`clanreport-web-dev`](https://clanreport-web-dev.clanreport.workers.dev/). Render, private Streamlit, administrative Workers and the upstream data pipeline remain separate.

## Functional parity matrix

The reference was the current source under `app/app_pages/`, its imports in `app/queries/`, and Streamlit’s `ui.py`, `view_links.py`, `filter_labels.py` and `browser_preferences.py`. **Implemented** refers to the feature; **sampled** refers to analytical checks, not all users/filter combinations.

| Streamlit page/feature | Source and calculation | React / static asset | Implementation | Parity or browser coverage | Remaining detail |
|---|---|---|---|---|---|
| Home catalog and publication | `start.py`, `overview.global_metrics`, public snapshot manifest | `main.tsx` → `global`, current pointer, pinned manifest | Implemented | DEV oracle, home smoke | Existing snapshots are historical; no freshness promise |
| Home combined search / visibility | `start.py`, `ui.search_panel`, `profiles.search_entities` | `Snapshot.search`, original tag/lexicon/substrings | Implemented | 56 ordered lists sampled against DEV, browser tags/substring | Cold query fan-out |
| Home recents and saved entities | `ui.search_panel`, `browser_preferences.saved_favorites`, `browser-preferences.js` | local recents, `Favorite`, saved list | Implemented | Browser reload and navigation | Browser storage is origin-scoped; no automatic import from Render |
| Home shortcuts and ranking preview | `start.py`, `attack_seasons`, `matchup_levels`, `ranked_players` | lazy `preview`, route shortcuts, legacy ranking URL | Implemented | Server uses existing queries and five-row cut; preview browser check | Styling can be refined |
| Clan and player explorers | `clans.py`, `players.py`, `ui.explorer_search`, `profiles.explorer_examples` | `Entity.tsx`, `examples`, search | Implemented | Real tags, direct URL and no-result tests | Compact search styling differs |
| Entity headers, badge, latest TH and observed month | `profiles.entity_profile`, `history_months` | hashed headers / compact timeline; public CDN badges and legacy shield | Implemented | Two histories/IDs compared, browser lookup | Historical labels are not live game values |
| Clan summary, format comparison and trends | `clans.war_summary/render_comparison/render_trend/render_balance`, `clan_record` | selected history and additive result groups, ECharts | Implemented | Clan records sampled, browser summary and filters | Explanatory annotations and exact chart styling differ |
| Clan CWL rounds and division history | `clans.render_cwl`, `clan_cwl_seasons`, `clan_record` | `clan-cwl`, selected CWL history, round plots/table | Implemented | Division peer denominators sampled; CWL tab exercised | Visually dedicated division badges are a refinement |
| Direct observed CWL groups | `clans.render_groups`, `league_groups`, `group_clans` | `clan-groups`, groups keyed by YYYY-MM-DD plus string group ID | Implemented | Group metadata/participants sampled; browser old group link | No official standings, as in Streamlit |
| Clan normal wars and capture | `clan_normal_coverage`, `clan_record` | `clan-normal`, normal history | Implemented | Monthly/all-history denominator samples, tab | Capture is not complete |
| Clan player statistics | `clan_players` | `roster` subgroup sums, exact ordering and limit after filters | Implemented | Ordered top 100 sampled; browser cross-links | Tooltip presentation differs |
| Clan shot matrix and distribution | `clans.render_strategy`, `attack_breakdown`, `ui.stars_chart` | `clan-attacks`, `Matrix`, four metrics, 10-sample extremes, per-mode 0–3 distribution | Implemented | Attack numerators sampled; browser metric/URL checks | Chart/table visual refinement |
| Player usage, stars/triples, trends and distribution | `players.render_summary`, `player_record`, `attack_breakdown` | player history groups, `player-attacks`, mode trends and 0–3 distribution | Implemented | History/attack records sampled; rendered summary | Explanatory captions differ |
| Player attack and TH choices | `players.render_offense`, `attack_breakdown` | public attacker/defender TH rollups | Implemented | Sampled projection, dependent TH browser checks | Single-rival presentation uses common table/chart |
| Player defense | `players.render_defense`, `player_defense`, `player_record` | `player-defense` groups, captured defense totals and per-war maxima | Implemented | Samples and denominators compared; tab | Exact empty explanatory phrasing differs |
| Player format comparison and weighted peers | `players.render_comparison`, `peer_triples` | `peers`, per-month additive peer sums and ≥5 own comparable display rule | Implemented | Peer own/other samples and weighted rates sampled; tab | Match cohort coverage remains as source |
| Player clan navigation and individual attacks | `players.render_history`, `player_record`, `player_attack_history` | links to known clans, separate lazy `history/player_attacks`; filter then cap at 250 | Implemented | History samples and lazy-browser requests | Individual detail is still limited to observed data |
| CWL seasons, divisions, round performance | `leagues.py`, `seasons`, `league_summary`, `league_division_coverage`, `divisions`, `league_rounds` | lazy season packages | Implemented | Samples for each available season in DEV and PRO; UI filters | Different chart cosmetics |
| Rankings and ties | `rankings.py`, `attack_seasons`, `divisions`, `matchup_levels`, `ranked_players`, `ranked_clans` | v2 hybrid candidates, dependent attacker/defender selectors | Results and filters implemented; surrounding presentation partial | 52 DEV rankings sampled; legacy URL browser tests | Streamlit also shows aggregate sample cards, a best-result caption and clan badges in the table; these are absent. Frozen v2 bases lack the optional per-season sample metadata used by the preferred-season rule in new builds. |
| Catalog, volumes and normal capture | `overview.py`, `wars.py`, `monthly_wars`, `monthly_attacks`, `normal_war_coverage` | `coverage`, `/estadisticas`, `/guerras` alias | Implemented | Catalog oracle, browser alias/filters and CSV | Seasonal prose differs |
| Detailed coverage/sample metrics | `overview.py`, `attack_distribution`, `town_hall_counts` | measured/scored denominators, distribution, monthly stars and matchup count matrix | Implemented | Matrix and download browser exercise; aggregate coverage retained | Plot cosmetics differ |
| Project, methodology, architecture and legal | `about.py` | `/proyecto` including original anchors, repo links and fan-content policy | Implemented | Spanish direct anchor and policy browser test | Copy adapted to static serving |
| Preferences, filter state/reset and share URLs | `browser_preferences.py`, `ui.filters`, `view_links.py` | language storage, session filters, explicit effective selections, old Spanish keys, canonical direct tags | Implemented / partial interaction parity | Locale, reset, copied effective profile selection, legacy group/ranking URLs, browser navigation | React remembers the current rankings selection as one scope; Streamlit also remembers mode/entity-specific filters. Preferences do not transfer across origins. |
| Table interactions / CSV | `ui.public_table`, `ui.profile_table` | reusable accessible tables, sorting, text filtering, pagination and escaped CSV | Implemented | CSV content, routes and table browser tests | Browser table controls differ from Streamlit’s widget |
| Null, zero, insufficient sample, errors | `ui.ratio`, analytical queries, snapshot verification | guarded denominator calculations, status messages, pinned hashed assets | Implemented | Missing/corrupt, cancellation, transient GET and analytical samples | Coverage does not establish parity for all combinations |
| Private activation, unpublished candidates as a search feature | `activation_ui.py`, administrative Worker | none | Intentionally excluded | Public search policy and release allowlist | Administration stays in private Streamlit |

## Architecture

`public_views.py` extends each independently verified v2 package using the same pinned local Gold snapshot, DuckDB and immutable blob writer. `public_views` is an additive manifest member: each recognized view has either a direct address or a fixed hash-bucket directory. New graphs are validated transitively before packaging. The v2 ranking and search semantics are unchanged. `Entity.tsx`, `PublicSections.tsx`, `Rankings.tsx` and charts load as route or feature chunks. `analytics.ts` holds explicit additive aggregates/denominators; `ui.tsx` provides common tables, filters, state, export and status controls. Neither the browser nor Cloudflare joins raw Gold tables.

The weighted peer rollup subtracts each player’s own bucket from the cohort totals instead of materializing pairwise comparisons. It preserves the exact month, mode, division and TH scope, excludes the player and applies the same 30-attack, three-peer, and five-matched-own display conditions. For roster and attack data, per-month/per-mode sufficient statistics are combined only after filters; the top 100 cut is not applied prematurely. IDs remain strings, including group IDs above JavaScript’s safe integer limit.

### Frozen snapshot checks

- DEV current `20261206T175618Z-49a848df`; prior `20261203T143530Z-515d710c`.
- Local PRO current `20261208T052129Z-fa47f3f0`; prior `20261208T021449Z-ea04aa91`.
- `verify_public_views.py` performed **76 sampled comparisons on DEV** and **86 on PRO** across attack projections, rosters, normal capture, clan peer wins, group index/participants/coverage, defense, weighted peer triples and league summary/divisions/rounds. It calls the original queries on the same local snapshot. It also compared the complete global totals and coverage arrays (monthly wars, attacks, star distribution, Town Hall counts and normal capture), including the normal capture query for each of the 3 DEV and 9 PRO recorded months. These are not exhaustive filter/user checks.
- View additions to current DEV: **1,777 new blobs**, **16.4 MB gzip-equivalent**, largest new compressed blob about **19.1 kB**. Current PRO: **1,782**, **40.8 MB**, largest about **49.4 kB**. These are single-snapshot local measurements before retained-version sharing.

## Search, transport and quiet-period check

The DEV client matched the frozen DuckDB fixture on 56 search result lists, two histories and 52 ranking queries. The controlled `Clash` lookup examines 881 names and still reads **24** cold assets: **14 discovery** (two count indexes, six selectivity blocks, two posting indexes, two routing shards, two posting leaves) and **10 hydration** (two lexicon indexes, three subdirectories and five result pages). Those account for about 122 and 114 KiB of estimated gzip respectively. The same DEV fixture measured 24 and the same bytes in Phase 4. `an` reads six assets / ~64 KiB; the exact sample tag reads seven / ~33 KiB.

The client fans out entity searches and independent chunks with `Promise.all`; actual dependencies still serialize discovery before hydration. It now coalesces identical pending requests. A cancelled search unsubscribes; the browser request is aborted only when the last subscriber leaves. A bounded fulfilled cache is scoped to the pinned snapshot, and new selections cancel old ones. Search submits explicitly, so input editing does not make speculative per-keystroke requests. This helps overlaps and repeat searches; it does not reduce a single cold `Clash` waterfall. Candidate projection and fewer routing/hydration levels are the next static experiments if the measured tail warrants them.

Before the Phase 5 upload, the workspace made no application requests from 16:09:08 to **16:27:11 CET** (18 minutes in the local-development window). A fresh default Chromium context against the Phase 4 deployment returned **HTTP/2 200**, edge `HIT`, **212 ms TTFB**, and visible KPIs in **675 ms**, without a request failure. This shows no startup delay on that first workspace visit. Because the URL is public and the response was a cache hit, it does not prove that the entire deployment or origin received no outside traffic, or that the final Phase 5 deployment underwent a verified full idle interval.

## Reproduction

Use the four verified v2 base publications built by the [Phase 3](PHASE3.md) and [Phase 4](PHASE4.md) commands. Keep the PRO base and result local. For each frozen snapshot:

```bash
PYTHON="$HOME/.venvs/coc-app/bin/python"
WEB=experiments/web_serving/frontend
# Set GOLD_ROOT, ID, V2, V5 and ORACLE for the desired frozen environment.
"$PYTHON" -m web.public_views --root "$GOLD_ROOT" \
  --snapshot-id "$ID" --base "$V2" --out "$V5"
"$PYTHON" -m web.verify_public_views "$GOLD_ROOT/$ID" "$V5" "$ORACLE"
npm run build --prefix "$WEB"
```

```bash
# Directories containing the expanded data publications built above.
"$PYTHON" -m web.dev_release --current "$DEV_V5" --previous "$DEV_PREV_V5" \
  --dist "$WEB/dist" --retain-frontend "$PHASE4_STAGE" --out "$DEV_STAGE"
"$PYTHON" -m web.dev_release --local-pro --gold-root data/snapshots \
  --current "$PRO_V5" --previous "$PRO_PREV_V5" --dist "$WEB/dist" --out "$PRO_LOCAL_STAGE"

# Local browser checks: leave the first command running in a separate terminal.
"$PYTHON" -m web.lab_server --site "$DEV_STAGE" --dist "$WEB/dist"
CLAN_LAB_URL=http://127.0.0.1:4173 CLAN_SITE="$DEV_STAGE" CLAN_ORACLE="$DEV_V3_ORACLE" \
  CLAN_VIEWS_ORACLE="$DEV_V5_ORACLE" npm test --prefix "$WEB"

# Release only the validated DEV stage on the previously verified account.
export CI=1 WRANGLER_SEND_METRICS=false WRANGLER_HIDE_BANNER=true
CFG=experiments/web_serving/cloudflare/wrangler.dev.jsonc
npx --yes wrangler@4.173.1 deploy --config "$CFG" --assets "$DEV_STAGE" --no-autoconfig --dry-run
npx --yes wrangler@4.173.1 deploy --config "$CFG" --assets "$DEV_STAGE" --no-autoconfig \
  --message 'Phase 5 DEV: full public views'
```

Use the DEV snapshot for both oracles (`v3_oracle.py` and `verify_public_views.py`). For hosted tests, set `CLAN_LAB_URL=https://clanreport-web-dev.clanreport.workers.dev` and optionally `CLAN_PHASE5_SCREENSHOTS`. Use `CLAN_WAIT_PREVIEW=1` with `frontend/tests/hosted-lab.mjs` so search timing starts after the separate home preview has loaded. The HTTP/1.1 diagnostic can set `CLAN_HTTP1=1`; leave it unset for the standard browser test.

```bash
"$PYTHON" -m unittest discover -s tests -q
"$PYTHON" -m unittest web.test_edges web.test_dev_release -q
node "$WEB/tests/data-lab.mjs" "$DEV_STAGE" "$DEV_V3_ORACLE" "$DEV_V5/report.json" "$DATA_PARITY_JSON"
CLAN_WAIT_PREVIEW=1 CLAN_REPETITIONS=3 node "$WEB/tests/hosted-lab.mjs" \
  https://clanreport-web-dev.clanreport.workers.dev "$DEV_V3_ORACLE" "$DEFAULT_BROWSER_RESULTS"
CLAN_HTTP1=1 CLAN_WAIT_PREVIEW=1 CLAN_REPETITIONS=1 node "$WEB/tests/hosted-lab.mjs" \
  https://clanreport-web-dev.clanreport.workers.dev "$DEV_V3_ORACLE" "$HTTP1_RESULTS"
```

Files: the new `public_views.py` batch projections and `verify_public_views.py` sampled oracle; the existing v2 scope metadata and release graph validator were extended. The frontend adds shared UI/analysis/plots, entity, ranking and public section chunks plus Phase 5 browser checks. `cloudflare/_redirects` adds only approved public route patterns. The administrative frontend and workers were not changed.

## Release status and capacity

The expanded DEV release is active at [clanreport-web-dev.clanreport.workers.dev](https://clanreport-web-dev.clanreport.workers.dev/) as version **`ccf5efe6-155a-442b-9252-0baa7b3e6732`**, active snapshot **`20261206T175618Z-49a848df`**, contract **v2** plus `public_views`. The previous known-good deployment **`1aca7fff-76b2-44a8-9c30-db07b40d257c`** remains available for rollback. The current stage explicitly retains both DEV snapshots and the prior entry/chart bundles; the previous deployment was not overwritten or deleted. Wrangler acknowledged **2,344 uploaded and 6,876 reused files**, **41.17 s** asset upload and **65.82 s** overall. The package contained no bindings.

`wrangler deployments list --config experiments/web_serving/cloudflare/wrangler.dev.jsonc` confirmed the Phase 5 version at 100% as of **2026-12-14 15:34:56 UTC** and listed the Phase 4 rollback version. The Phase 5 exercise verified navigation across the retained snapshots in the browser with a substituted pointer. The live rollback and restoration exercise was performed in [Phase 4](PHASE4.md).

| Complete pair, preflight | Paths | Headroom below 20,000 | Largest raw asset | Raw bytes | Estimated gzip bytes |
|---|---:|---:|---:|---:|---:|
| DEV, deployed | 9,222 | 10,778 | 527,225 | 823,141,016 | 167,963,454 |
| PRO, local only | 17,516 | 2,484 | 532,227 | 2,366,948,312 | 500,046,074 |

The guard counts the complete staged tree, including `_headers` and `_redirects`. DEV occupies **46.11%** of the path limit; local PRO occupies **87.58%**, above the **80% warning** and below **90% critical**. The DEV pair shares 3,094 blobs between its snapshots; the PRO pair shares 289. Initial DEV gzip estimate is **98,149 B**, including **2,527 B** for pointer, pinned manifest and global KPIs. The 527 kB ECharts bundle, page chunks and additional data are lazy. The home preview adds one separate data read.

Real requests to the new clan explorer, league, group, coverage alias and project URLs returned HTTP 200; an unknown blob returned 404. One `/jugadores` request failed at TCP connection setup, before an HTTP result. This, together with the prior Chromium `ERR_NETWORK_CHANGED` and successful HTTP/2 quiet-period load, prevents attributing transport failures to a Cloudflare routing rule or to HTTP/2 alone.

## Verification and screenshots

- Python: **23 repository tests** and **8 serving/release tests** passed. TypeScript and the production Vite build passed; Vite reported the lazy chart chunk above its default 500 kB advisory threshold.
- Local DEV Playwright: **16 functional checks passed**, including a separate shared-link run. The complete PRO package passed **7** view and responsive checks over loopback. Hosted DEV Playwright with default Chromium: **17 passed**, including the Cloudflare headers and JSON 404 check. The separate benchmark covers throttled performance.
- The screenshots were taken on hosted DEV using the default browser. The mobile screenshots use a 390 × 844 viewport; the desktop screenshots use 1440 × 900. Each navigation checks for a page heading, the expected pinned snapshot and no document-width overflow.

| Page | Desktop | Mobile |
|---|---|---|
| Home | [Screenshot](screenshots-phase5/desktop-home.png) | [Screenshot](screenshots-phase5/mobile-home.png) |
| Combined search | [Screenshot](screenshots-phase5/desktop-search.png) | [Screenshot](screenshots-phase5/mobile-search.png) |
| Clans | [Screenshot](screenshots-phase5/desktop-clans.png) | [Screenshot](screenshots-phase5/mobile-clans.png) |
| Players | [Screenshot](screenshots-phase5/desktop-players.png) | [Screenshot](screenshots-phase5/mobile-players.png) |
| CWL leagues | [Screenshot](screenshots-phase5/desktop-cwl.png) | [Screenshot](screenshots-phase5/mobile-cwl.png) |
| CWL group | [Screenshot](screenshots-phase5/desktop-group.png) | [Screenshot](screenshots-phase5/mobile-group.png) |
| Rankings | [Screenshot](screenshots-phase5/desktop-rankings.png) | [Screenshot](screenshots-phase5/mobile-rankings.png) |
| Coverage | [Screenshot](screenshots-phase5/desktop-coverage.png) | [Screenshot](screenshots-phase5/mobile-coverage.png) |
| Project | [Screenshot](screenshots-phase5/desktop-project.png) | [Screenshot](screenshots-phase5/mobile-project.png) |

## Hosted performance

The default Chromium benchmark from this workstation recorded **44 HTTP/2** and **44 HTTP/3** successful home navigations. Desktop was unthrottled; mobile used a Pixel 7 emulation, 120 ms added latency, 200 kB/s downstream, 75 kB/s upstream and 4× CPU throttling. In each context the second run repeated the same home and query with browser caching enabled. A cold context does not purge the CDN. Search timing starts after the separate preview has loaded. Values are from successful attempts; the table uses nearest-rank p95 for groups of at least 20.

| Default browser | Successful samples | Median | p95 | Max |
|---|---:|---:|---:|---:|
| Desktop cold home LCP | 20 / 24 | 0.57 s | 1.06 s | 1.44 s |
| Desktop warm home LCP | 23 / 24 | 0.28 s | 0.72 s | 0.74 s |
| Desktop cold search | 20 / 24 | 0.41 s | 1.40 s | 1.41 s |
| Desktop warm search | 23 / 24 | 0.17 s | 0.95 s | 1.42 s |
| Mobile cold home LCP | 24 / 24 | 1.80 s | 2.07 s | 2.14 s |
| Mobile warm home LCP | 21 / 24 | 0.76 s | 0.84 s | 0.87 s |
| Mobile cold search | 24 / 24 | 1.41 s | 2.79 s | 3.13 s |
| Mobile warm search | 21 / 24 | 0.47 s | 0.70 s | 1.11 s |

- **Initial transfer:** median **100.8 KiB**, including **3.3 KiB** of JSON across six requests total. These are browser `transferSize` readings, with response headers, taken before the preview. The median cold mobile search read **6.5 requests / 62.3 KiB**. `Clash` read **24 requests / 248.5 KiB** and took **2.71 s median** on mobile (three samples). All 21 successful warm mobile searches transferred zero additional bytes.
- **Detail routes:** in three first-pass visits per device, median time through the first chart was **1.50 s desktop / 4.79 s mobile** for clans and **1.13 s / 2.98 s** for players. The player immediately followed the clan in the same context and could reuse the chart and common assets. After the ranking cohort was loaded, restoring populated rows from the alternate filter took **67 ms / 266 ms** median, with zero network requests (three per device).
- **Failures:** eight of 96 home/search attempts stopped at navigation or entry JS/CSS before the search ran; one additional rankings navigation failed. Chromium reported `ERR_NETWORK_CHANGED` for eight of those nine failures; one subsequent navigation was interrupted by Chromium’s error page. The JSON GET retry does not cover document, stylesheet or module requests. These failures persisted despite successful HTTP/2 and HTTP/3 navigation and a passing hosted functional suite. Curl also experienced a pre-HTTP TCP failure, then eight consecutive HTTP 200s split evenly across HTTP/2 and HTTP/1.1. The initiating network/transport cause is unresolved.
- **HTTP/1.1 diagnostic:** one pass of eight cold and eight warm home/search attempts per device completed without errors. Cold mobile LCP median was **1.98 s** and cold search median **1.44 s**; `Clash` took **3.17 s**. This smaller run does not establish a default-protocol regression or justify forcing HTTP/1.1. Raw timings, per-resource waterfalls and failures are in the output directories from `hosted-lab.mjs`.

## Readiness recommendation

Keep the React app deployed in isolated DEV for stakeholder review and targeted parity follow-up. The sampled mobile home and search timings meet the Phase 4 targets for successful default-browser runs. The observed transport failures, remaining rankings/interaction differences in the matrix, and PRO’s 2,484-path headroom keep this from being a production cutover candidate. The controlled 15-minute quiet-period check on the **Phase 5 release** is pending; the earlier Phase 4 edge-hit check does not stand in for it. Verify the default protocol from another network and a physical mobile device, and run retention over a real new publication before revisiting cutover. The pinned DEV snapshots remain manual inputs because there is no equivalent automated DEV Gold export in the current workflow.
