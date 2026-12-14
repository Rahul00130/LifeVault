# Dashboard verification

The first focused disposable PostgreSQL run passed owner scoping, real asset totals, separate cash totals in INR and USD, encrypted persisted dashboard preferences, CSRF rejection and calendar reads. Dashboard layout preferences reuse encrypted notification-preference storage under their own key and namespace.

Permanent PostgreSQL 19 remains at revision `20261213_08` with 69 application tables, 920 constraints and 277 indexes. Read-only checks confirmed the runtime role can read and update preferences, has schema usage, and lacks both schema creation and migration-role membership. Phase 10 requires no migration. A loopback API check returned HTTP 200 for health and readiness. Readiness confirmed PostgreSQL, private storage and the document key registry. The CSRF response had `Cache-Control: no-store`.

The initial source and bundle scan checked 321 repository candidates and 22 frontend files. Git ignore, public asset inventory and live credential checks passed. The repository had 13 modified tracked files, 13 new non-ignored files and no staged changes.

The first complete isolated suite reported 90 passes, two native ClamAV skips, two PDF/OCR workflow failures and seven fixture errors in Windows private-directory verification. The synthetic permanent browser login and seven dashboard reads returned HTTP 200 in the API smoke. The Edge dashboard assertion timed out under concurrent load. The designated synthetic account was suspended again and its sessions revoked. Dashboard reads now use two concurrent browser slots to reserve capacity for live session and notification requests.

The first targeted rerun reported seven passes, one failure and one setup error. The dashboard and both previous PDF/OCR workflow failures passed; the two remaining checks failed in Windows private-directory verification. The complete isolated Edge suite passed all four tests, including the dashboard flag and the synthetic vault, OCR, assets, finance and reminder flows. Dashboard assertions covered encrypted preset persistence after reload, visual privacy and keyboard palette navigation. ESLint, strict TypeScript, the Vite production build and Python dependency consistency passed. The final scan covered 321 repository candidates and 26 production files, with 26 reviewed changes and no staged files.

Both remaining backend checks passed in a fresh isolated rerun. Across the full run and targeted reruns, all 99 applicable backend cases passed at least once. Two native ClamAV cases remain skipped. A clean single-run backend result remains unverified.

The final permanent Edge smoke passed dashboard loading and visual privacy. Its dashboard summary confirmed the gates for normal uploads and live OCR. The native frontend, API, reminder scheduler and delivery worker were restarted with external SMTP disabled. Health and readiness returned HTTP 200. The smoke account was suspended and its sessions revoked, with all synthetic records retained.

## Phase 10.5 regression

One complete disposable PostgreSQL 17.12 run passed 99 tests and skipped the two native ClamAV tests in 514.42 seconds. Alembic consistency also passed. This was a single run with no retry aggregation. The suite includes owner isolation, insight dismissal and restoration, the 90-day agenda and grouped asset categories. The native backend and Edge workloads ran in separate windows with distinct disposable database and key directories. No ACL or PDF security timeouts were changed.

Permanent PostgreSQL 19.0 was independently inspected using read-only transactions. Revision `20261213_08`, 69 application tables, 920 constraints and 277 indexes are unchanged. The runtime role can update encrypted preferences and has neither schema creation nor migration role membership nor read access to Alembic metadata.

The first full Edge run passed three workflows. The vault flow hit its UI expectation while the synthetic PDF upload was still in validation. The test now waits for the actual upload response and asserts HTTP 201 before checking the status text. Application PDF validation and OCR subprocess limits remain in place. The new PowerShell test preflight and API benchmark both rejected missing disposable database configuration without attempting a permanent connection.

The second Edge run passed the PDF and OCR stages, then missed the generated reminder. The fixture combined a UTC-derived calendar date with 01:00 Asia/Kolkata. At the actual run time that instant was more than two days old, beyond the scheduler's catch-up window. The fixture now uses an explicit UTC timestamp ten minutes in the past. The scheduler's production cutoff stays in place.

The third complete isolated Edge run passed all four workflows in 2.5 minutes. Dashboard coverage included layout persistence, privacy, keyboard navigation, the 90-day responsibility filter and no horizontal overflow at 360, 390, 768, 1024, 1366 and 1920 px. The vault workflow verified a real synthetic PDF upload, OCR review and scheduled in-app reminder.

The permanent Phase 10.5 smoke passed authenticated dashboard loading, privacy mode, the recovery receipt check and independent scheduler and delivery worker advisory-lock checks. Health and readiness returned HTTP 200. The live upload and OCR gates remained off, and the development services were launched with external SMTP disabled.

## Final acceptance regression

The first post-change full backend suite recorded 97 passes, two expected ClamAV skips, a connection-timeout failure in paid-bill reminder publication and a Windows ACL verification setup error in concurrent payment replay. The expanded dashboard test passed, including a canonical payment that removed the outstanding amount from expected commitments and invalidated the prior bill insight. The two infrastructure errors remain distinct from the prior clean Phase 10.5 baseline.

A fresh isolated Edge run passed four workflows in 4.7 minutes, including six responsive widths, chart/currency selection and asset insight dismissal after reload followed by restoration. The production build and strict TypeScript, ESLint and dependency checks passed.

After replacing the detailed calendar call in finance aggregation, one full serial backend run passed 99 tests with two expected native ClamAV skips in 361.46 seconds. There were zero failures and zero setup errors. The dashboard fixture also checked that a policy renewal date and its premium due date do not count as separate cash commitments, and verified archival of subscription and policy insights.

The final Edge run after the query change passed all four workflows in 2.9 minutes. This includes chart and currency selection, the combined agenda/filter UI, six widths, layout and privacy, and asset insight dismissal and restoration. Source eligibility, archive and payment invalidation are covered by backend tests. The suite does not exhaust every insight-source transition and user preference combination.

The permanent smoke verified HTTP 200 for health and readiness and authenticated organization, insights and finance reads with no-store. Dashboard privacy, the recovery receipt and both reminder worker locks passed. Normal uploads, live OCR and external SMTP remained disabled.
