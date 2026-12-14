# Dashboard performance report

Widgets load independently and use TanStack Query cancellation, deduplication and a bounded stale window. Source datasets retain existing limits, with truncation surfaced where applicable. The activity request is paginated and finance uses a bounded date range. The dashboard route is lazy loaded. Aggregate latency depends on the requested source datasets and machine load. See the test report for measurements as they are verified.

## Local measurements

Windows FastAPI TestClient with disposable PostgreSQL 17.12, synthetic data and three requests per operation per dataset. The second workload adds 3,000 ledger entries split across INR and USD. SQL counts include authenticated request queries.

| Operation | Empty median (ms) | 3,000 rows median (ms) | SQL statements |
| --- | ---: | ---: | ---: |
| Summary | 188.2 | 577.4 | 8 |
| Documents | 561.5 | 565.1 | 13 |
| Assets | 469.4 | 114.1 | 10 |
| Finance | 571.2 | 226.8 | 12 |
| Layout read | 683.2 | 80.7 | 3 |

The Python benchmark process peaked at 165.6 MiB working set. The largest observed wall time was 3,784.8 ms for summary with 3,000 ledger rows. Concurrent local workload and warm-up affect these comparisons. The sample is too small for percentile claims. Document-heavy, reminder-heavy and browser-memory workload measurements remain open.

In a single permanent native Edge smoke under concurrent local verification load, the vault widget displayed 50.8 seconds after the browser reached the signed-in route. This includes development-server compilation, browser work and queued API requests. It indicates slow startup on the current Windows host. A repeatable browser timing baseline, chart rendering timing and notification refresh timing remain open.

Phase 10.5 combines the account, timezone, recovery-code, asset count and session count reads into a single SQL statement. The asset dashboard uses grouped purchase and category SQL for the measures it displays. The previous call assembled ownership, sale and repair reports and decrypted service records that this dashboard never displayed. The chart renderer loads on demand when a selected currency has cash postings.

For browser timing on the disposable Edge setup, set `LIFEVAULT_DASHBOARD_E2E=1` and `LIFEVAULT_DASHBOARD_TIMING=1`. The auth workflow prints login-to-vault duration and completed auth/dashboard request durations. It emits only endpoint paths and durations. Run with browser startup and backend regression in separate test windows on the Windows development host to reduce contention. The sign-in measurement starts at button activation. It has a different start point from the earlier permanent smoke, so the two numbers cannot establish a speedup.

For API timing, provision a disposable `lifevault_test_` database on a dedicated loopback port, apply Alembic and seed reference data. Set `LIFEVAULT_TEST_POSTGRES=1` and the disposable `DATABASE_URL` in the benchmark terminal. Run `.\.venv\Scripts\python.exe .\scripts\benchmark-dashboard.py --samples 3`. It measures the same account before and after adding 3,000 synthetic INR and USD entries. The program reports first, median and maximum response duration, SQL statement count and response bytes. Dispose of the test database after use.

The first instrumented isolated Edge run measured 9,484 ms from sign-in activation to vault visibility. Completed request durations included refresh 166 ms, login 1,002 ms, profile 738 ms, documents 6,650 ms and assets 6,876 ms. The two widget requests overlap. Request durations include browser and transport overhead. This run points to widget request latency as a major contributor under these conditions and does not attribute that latency to PostgreSQL alone. The warm-navigation target remains unverified.

A second isolated preview run measured 4,486 ms over the same browser interval, with login at 531 ms and the documents request at 2,906 ms. The two cold sign-in samples show substantial host variability. The production build puts the chart renderer in a separate 6.11 kB gzip chunk and its shared Recharts dependency in a 123 kB gzip chunk. The dashboard route gzip size is 7.78 kB. Chart-related modules need not load for an empty ledger.

The third isolated first-sign-in sample was 3,433 ms, with login at 855 ms and the documents request at 1,222 ms. Across the three preview runs the median was 4,486 ms and the maximum was 9,484 ms. The sample is too small to report a tail percentile.

## Phase 10.5 reproducible API run

Windows TestClient and disposable PostgreSQL 17.12, with three requests per operation per dataset and no simultaneous browser suite. Timing includes authentication and client overhead. Payload is the uncompressed response body.

| Operation | Empty median ms | 3,000 rows median ms | 3,000 rows max ms | SQL | Response bytes |
| --- | ---: | ---: | ---: | ---: | ---: |
| Summary | 40.8 | 82.4 | 128.5 | 4 | 245 |
| Documents | 90.3 | 120.5 | 149.4 | 13 | 160 |
| Assets | 67.7 | 117.3 | 188.5 | 10 | 209 |
| Finance | 87.2 | 143.8 | 539.9 | 12 | 18,113 |
| Layout | 40.2 | 89.3 | 194.1 | 3 | 183 |

The process peaked at 165.5 MiB. Summary went from eight SQL statements to four. Finance median was 226.8 ms in the earlier run and 143.8 ms in this run. Host load differed, so these runs do not isolate a wall-clock speedup. Finance also exceeded the target on the first 3,000-row sample at 539.9 ms. Document-heavy, asset-heavy and reminder-heavy workloads remain unmeasured.

One permanent native Edge run measured initial navigation to DOM ready at 12,996 ms, sign-in activation to the dashboard route at 4,128 ms, and the dashboard route to vault widget visibility at 3,048 ms. Vite reported an 8,424 ms startup. Startup and navigation intervals differ in scope, so they should not be summed. The 50.8-second Phase 10 run overlapped other local checks, while this smoke followed the isolated suites.

## Final dashboard navigation sample

Edge preview measured three in-app returns from Profile to Overview within one authenticated synthetic session. The median route transition was 915 ms, meaningful heading was 958 ms, vault content was 1,066 ms, and all widget loading indicators settled at 1,247 ms. The maximum settling time was 3,962 ms. These are observed maxima for three samples. Cached API responses are part of the warm navigation experience.

The same run measured 13,082 ms from sign-in activation to first vault content. Login took 7,030 ms and the documents request took 4,051 ms. The recorded dashboard JavaScript resource duration was 118 ms. Authentication and the widget request were larger contributors in this run. Earlier cold preview samples used the same browser interval but earlier dashboard code and variable machine load.

The first full-chart API benchmark exposed the cost of reusing the detailed calendar for commitments: 24 SQL statements and 322.7 ms median at 3,000 ledger rows. The implementation now groups bill balances and subscription renewals in SQL and reads only the bounded active insurance records required for premium dates. This avoids decrypting calendar display titles for the chart.

The isolated preview run after the query change measured 2,693 ms from sign-in to vault visibility, including login at 504 ms and documents at 1,579 ms. The dashboard script resource took 104 ms. Three authenticated Overview returns had medians of 273 ms to the route, 291 ms to meaningful content, 299 ms to the vault and 314 ms for widget loading indicators to settle. The slowest settling sample was 1,960 ms. The same machine gave substantially different authentication times in the earlier run. No end-to-end speedup is inferred from these two non-matched host conditions.

The final three-request API benchmark at 3,000 ledger rows measured a summary median of 48.2 ms on four SQL statements and a finance median of 114.4 ms on 15 statements. The finance maximum was 124.9 ms. The finance response remained 18,795 bytes and peak Python working set was 165.7 MiB. These measurements use disposable PostgreSQL 17.12. Standalone first-skeleton paint was not timed.

The permanent development-server smoke took 25.26 seconds to the login page DOM-ready event, 4.53 seconds from sign-in activation to the dashboard route, and 7.45 seconds from the route to the vault widget. This single run used the native development server. Preview and native development timings should be compared separately.
