# Phase 08 finance verification

## Database rollout

PostgreSQL 17.12 disposable upgrade, downgrade to 20261213_06, re-upgrade to 20261213_07, two seed runs and Alembic consistency passed. No permanent rollback was run.

The permanent PostgreSQL 19 snapshot was encrypted with Windows DPAPI and restored in a separate instance. The restore matched revision 20261213_06, 67 application tables, all table row counts, 880 constraints and 270 indexes. The archive is `%LOCALAPPDATA%\LifeVault\database-backups\phase08-postgresql19.lvpg`. The archive inherits owner-only access from the protected parent. Its SHA-256 is `f6523fcc9867241f7abea689b3cf9322ae100ba510a252d673c3ff5adf2618e8`.

Updated application health and readiness returned HTTP 200 against the permanent database at the pre-activation checkpoint, with PostgreSQL, private storage and document keys available. Readiness at this checkpoint verifies dependencies. Finance tables require the new revision. Permanent rollout and the finance Git checkpoint require separate approvals.

## Functional verification

Focused disposable tests passed for partial payment, overpayment, void, refund, budget utilization, asset reconciliation without double-counting, recurring bills, month-end subscription renewal, insurance policy, claim and premium history. The focused suite verified CSRF rejection, foreign-owner access rejection and safe CSV output.

All four finance tests passed together, including synthetic OCR confirmation, draft-only behavior, foreign-owner rejection and idempotent posting.

Final full backend run on disposable PostgreSQL 17.12 recorded **89 passed, 0 failed, 2 skipped** in 394.32 seconds. Both skips cover deferred native ClamAV. An earlier run ran out of disposable connection slots. The verification was rerun with increased disposable capacity and application lifespan cleanup in the finance fixture.

Edge passed the account lifecycle and two welcome workflows on the combined run. The vault workflow initially timed out locating the category field. After updating the test to use the select's accessible role, the full vault, OCR, finance payment, analytics and asset sequence passed on a targeted rerun. The frontend type check, ESLint and production build passed. The secret scan checked 274 repository candidates and 17 production frontend files without finding credentials.

One authenticated synthetic annual report with a small ledger took 131.3 ms end-to-end in the local test client. This is a single local measurement. The same run verified repeatable reminder candidate IDs.

## Operational limits

Native ClamAV and live OCR activation remain deferred. OCR regression uses synthetic documents and an isolated scanner. Notifications are future work. Calendar candidates and budget thresholds do not send notifications. Deploying the finance workspace requires the approved forward migration. No funds are transferred by this module.

The calendar is an agenda with month navigation. Dedicated calendar grid and custom deadline editing are pending. The dashboard covers net spending, category figures, current bill balances, subscriptions and budgets. Additional chart breakdowns, subscription usage intelligence, configurable budget thresholds and budget rollover remain pending. Finance does not automatically post asset sale proceeds or settled insurance claims. Supported exports cover the expense ledger for one date range. Search results can be incomplete at the displayed encrypted candidate limit.

## Phase 08.5 permanent rollout

Post-rollout health, readiness and CSRF bootstrap returned HTTP 200. OpenAPI reported 34 finance operations. The permanent runtime connection successfully read finance catalogs, reports, calendar, deadlines, subscription summaries and reminder candidates. The live document-key recovery receipt verified. Upload status was `scanner_unavailable` and live OCR remained disabled.

The serial backend regression completed with 92 passes, zero failures and two deferred native ClamAV skips in 391.77 seconds. Regression coverage includes recurring deadline completion, removal and cross-owner denial, subscription savings, budget warning validation and stable candidate identity, and two simultaneous payment submissions posting exactly once.

The fresh complete Edge suite finished with four passes, zero failures and zero skips in 2.1 minutes. It exercised password recovery, vault and synthetic OCR, recording a partial payment, analytics, creating and reloading a deadline, displaying it in the month grid, asset workflows, and theme persistence. Earlier parallel runs hit Windows ACL setup and browser timeouts. The final passing run ran the backend and browser suites in sequence. TypeScript, ESLint, production build, pip check, npm dependency listing and the source and bundle secret scan passed.

Synthetic PostgreSQL 17.12 timings used one owner, 3,000 ledger rows, 84 bills, 20 subscriptions and 12 budgets. Three local service calls per operation measured medians of 172.5 ms for the dashboard with budgets, 298.4 ms for the annual report, 980.8 ms for calendar, 165.1 ms for subscription summaries and 1,302.9 ms for reminder candidates. The run included local database and metadata processing. It excluded HTTP, browser rendering and delivery and ran while other local verification work was active.

The owner approved exact forward revision `20261213_07`. A fresh owner-protected DPAPI archive was created at `%LOCALAPPDATA%\LifeVault\database-backups\phase085-postgresql19.lvpg`. SHA-256 `070dfdc70d6bc1a7f66cb3b81132593233df3f3a7d91f1b8fbdb93a761ddec66`. The restored schema matched 67 application tables, 880 constraints and 270 indexes before rollout. UTC-normalized row fingerprints matched under write locks. After rollout the schema contained 69 application tables, 920 constraints and 277 indexes. Existing non-reference row counts, finance constraints, seed idempotency, Alembic consistency and runtime role separation passed.
