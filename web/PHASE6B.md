# Phase 6B · Targeted UI/UX refinement and user feedback

Branch: `experiment/web-serving-poc`. Deployment: isolated Cloudflare DEV only. The approved warm near-black palette, section accents, Silkscreen headings, pixel-art home shortcuts and responsive sidebar layout are preserved.

**DEV deployment:** `06645edf-48ec-45cd-90f2-01afb8f846a4` at 100%, snapshot `20261206T175618Z-49a848df`, retained prior snapshot `20261203T143530Z-515d710c`. The Phase 6A version `5945c4ed-c60a-4e15-ad3d-40e6f4482d29` remains listed as the rollback target; the Phase 5 version `ccf5efe6-155a-442b-9252-0baa7b3e6732` is also still listed. Wrangler dry run passed; the deployment uploaded **239** files, reused **9,815**, took **6.30 s** for asset upload and **30.00 s** overall. No bindings. All PRO stages are local.

## Changes

### Chart legends

Every shared ECharts chart now puts a scrollable legend at the top, reserves 40 px for it, adds bottom grid padding and separates axis labels from the plot. Series colors, values and tooltip behavior are unchanged. A browser geometry check compares the rendered legend boxes with the month axis labels on desktop and mobile.

### Sidebar

Navigation is text-only, consistently aligned and no longer includes the redundant “Find a clan or player” link. Search remains on Home and both explorers. The ClanReport logo, groups, mobile menu and language controls are unchanged. Pixel-art icons remain on the homepage shortcut tiles, where they are content.

### Table search

`DataTable` owns one rule: local search appears only when the unfiltered table has at least 13 rows. Sorting, paging and CSV remain on every table. Short season, division, round, preview and summary tables lose the input; long histories, rosters and rankings keep it. Context labels are localized (“Search history”, “Search player”, “Search clan”, “Search matchup”, “Search Town Hall”). A new row set resets the local query and page.

### War-format scope

- Dedicated clan CWL and Normal views hide the format selector; the active tab forces the analytical format, so a stale `modalidad` value cannot leak into them.
- The player Comparisons view also hides it and stays format-agnostic.
- The visible scope line states the season and “CWL only”, “Normal wars only” or “CWL and normal wars”.
- The clan results-by-season chart is explicitly titled as including both CWL and normal wars; its stacked segments are victories, draws and defeats.
- Season cards and win rates in the clan summary still follow the selected format. The CWL history counts each clan war once, per its own side's result, so an observed side's loss is not a CWL win.

### Normal wars

The capture-coverage KPI cards were removed from this tab (the data and the Coverage page remain). It now shows observed wars, wars with a known result, win rate and unbeaten rate, followed by wins, draws and losses. Win rate is unchanged: wins / known results. Unbeaten rate is (wins + draws) / known results; unknown results are excluded from both.

No unbeaten streak is shown. The recovered clan record is an incomplete sample and does not provide a complete chronological sequence, so a “longest streak” would be falsely precise. The tab retains the note that normal wars have less individual detail than CWL.

### CWL players within a clan

The existing Players tab now defaults to a CWL season and offers:

- a CWL season selector and an observed Town Hall selector;
- player name, tag and Town Hall;
- participations;
- attacks used / available;
- total stars and scored sample;
- average stars, triple rate and average destruction;
- sortable columns and contextual search.

The existing `roster` dataset was extended in place with participation, attack-use and destruction sufficient statistics. No new view or precomputed percentage was added, so aggregates are recomputed from sums after filtering. The tab says the statistics are descriptive and does not label players as good or bad. Global rankings already support ascending sort for the lowest eligible values, so no separate “worst performers” list was added.

## Cross-filtering

Chart clicks, matrix cells and chips use the existing URL/session filter state shared with the dropdowns.

| Origin | Selection | Compatible updates | Context / exclusion |
|---|---|---|---|
| Clan/player trend lines | Month + CWL/Normal series | KPIs, tables, scope | Origin retains all series; unselected points dim. |
| Clan results-by-season bars | Month + Win/Loss/Draw | Result chip, History | Win rate keeps its unconditional known-result denominator. |
| Clan CWL round charts | Round | Round table, CWL history | Normal war views are not round-filtered. |
| Clan Town Hall matrix | Attacker + defender TH | Selected-matchup table, cell highlight | Matrix keeps full context. |
| Player attack/defense bars | Defender or attacker TH | Corresponding table | Weighted peers and cards keep their scopes. |
| Coverage month/format charts | Month + series | Cards, normal capture, distribution, matrix | Origin retains all months/formats. |
| Coverage matrix | Attacker + defender TH | Selected-matchup counts table | Monthly cards are not TH-filtered. |
| League division bars | Division | Division coverage table | Season cards stay whole-season. |
| League round charts | Round | Round-performance table | Origin retains all rounds. |

Clicking a selected element clears it; chips clear individual selections; **Reset filters** clears the remembered profile selections. Share URLs include supported selections (`temporada`, `modalidad`, `resultado`, `ronda`, `ataque`, `defensa`, `th_defensa`, `jugadores`, `jugadores_th`, `metrica`). Star-distribution segments, weighted-peer rows and ranking rows are intentionally not chart filters because that would silently change their denominators or ranking semantics.

ECharts clicks work with pointer and touch; the equivalent dropdowns and matrix buttons remain keyboard-accessible. A responsive test performed the coverage cross-filter at both 1440 px and 390 px.

## Verification

- **Python:** 23 repository tests and 8 serving/edge/release tests passed.
- **TypeScript/Vite:** build passed. Vite reports the lazy ECharts chunk at about 545 kB, above its default 500 kB advisory.
- **Local Playwright:** 34 checks ran against the complete DEV stage; 32 passed immediately, the mobile chart test initially clicked a bar below the viewport and passed after scrolling it into view, and the optional throttled benchmark was skipped in the hosted suite.
- **Hosted Playwright (default browser):** **33 passed, 1 skipped** (the separate throttled benchmark) against the deployed DEV version. This covered legends, sidebar, conditional search, hidden format controls, normal-war denominators, CWL roster selection/sorting, matrix and URL selections, English/Spanish, persistence, mobile layouts and the Phase 5 rollback frontend.
- **DuckDB parity:** expanded-view comparisons passed for DEV current/previous (**76/73**), pinned PRO current/previous (**86/103**) and newer PRO (**103**), including all coverage arrays and global totals. Layout comparisons walked every used key of the previous public-view layout and matched every prior field and row.
- **Search/transport:** the pinned Node fixture passed 56 search lists, 2 histories and 52 ranking/selector cases. No regression in data requests was introduced by the new filters, which operate on already loaded sufficient statistics; `Clash` remains one search-data request.
- **Visual:** the 20 Phase 6A side-by-side comparisons were regenerated for the final Phase 6A release; Phase 6B screenshots below show the modified sections.

## Capacity impact

| Complete stage | Paths | Share of 20,000 | Headroom | Gzip estimate |
|---|---:|---:|---:|---:|
| Phase 6B DEV (two snapshots, compatibility bridge) | 10,056 | 50.28% | 9,944 | 199,276,919 |
| Phase 6B pinned PRO pair, tuned and local | 15,782 | 78.91% | 4,218 | 488,919,467 |
| Phase 6B newer PRO pair, tuned and local | 15,935 | 79.67% | 4,065 | 496,235,454 |

The roster extension first raised the newer PRO pair from 15,984 to 16,010 paths; the pinned pair went from 15,756 to 15,782. It added aggregates per roster key and no new view family. Repartitioning only the roster dataset from a 192 to a 256 KiB raw target brought the newer pair to **15,935 (79.67%)**, with the largest roster leaf at **77,026 gzip bytes**. Both PRO pairs are now below the 80% design goal. No data or functionality was removed to reach it.

## Screenshots

Desktop and mobile, Spanish, hosted DEV:

- [Clan summary](screenshots-phase6b/desktop-clan.png) · [mobile](screenshots-phase6b/mobile-clan.png)
- [Normal wars](screenshots-phase6b/desktop-normal.png) · [mobile](screenshots-phase6b/mobile-normal.png)
- [CWL players](screenshots-phase6b/desktop-players.png) · [mobile](screenshots-phase6b/mobile-players.png)
- [Coverage](screenshots-phase6b/desktop-coverage.png) · [mobile](screenshots-phase6b/mobile-coverage.png)
- [CWL leagues](screenshots-phase6b/desktop-leagues.png) · [mobile](screenshots-phase6b/mobile-leagues.png)

## Remaining limitations

- Cross-filtering covers month, format, result, round and Town Hall where the aggregates support them. It does not re-partition weighted peer benchmarks or rankings, and a result selection does not recompute the unconditional win rate.
- The Render reference intermittently returned 503 during automated capture; Phase 6B screenshots are of the DEV app only.
- The newer PRO pair is slightly above 80% path occupancy. Validate it against a real publication rollover before any production decision.
- The hosted run is one workstation and network; default-protocol reliability should be rechecked after each rollout.
