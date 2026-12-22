> **19 December 2026** The extended isolation workflow now also exercises category application and a two-page redacted export. See the [release runbook](RELEASE_ACCEPTANCE.md) and [test report](FINAL_ACCEPTANCE_TESTS.md).

# Phase 12 verification and activation proposal

## Final isolated run on 19 December 2026

The fresh full backend run completed in 2730.63 seconds with **197 passed,
5 skipped, zero failures and zero setup errors**. The general suite skipped
the dedicated restore drill, both native ClamAV tests and two real Tesseract
tests. The restore and clean ClamAV checks passed separately. EICAR detection
and live scanned invoice and bilingual OCR tests remain unverified.
Tests used the existing migration head 20261218_11. The temporary PostgreSQL
ports 55432 and 55434 and HTTP ports 8001 and 5174 stopped listening.
The existing 5432 and 55433 servers remained up.

The final Edge sharing test passed in 2.8 minutes after the metadata and
single-page redaction additions. This is one end-to-end sharing scenario,
not a production release certificate. No permanent activation was performed.

## Family invitations

On a fresh PostgreSQL 19 cluster at 127.0.0.1 port 55432, Alembic upgrade
to 20261218_11 left zero notification channels. The acceptance POST returned
500 without a domain error code. The in-app channel lookup in notify_sharing
raises inside the membership transaction when that row is missing.
The generic HTTP handler hides internal failures. Keep that rollback and
the verified-email, token and membership checks intact.

Seeding reference data restored HTTP 200. Two consecutive setup passes
left three channels. Six reference and notification tests passed.
Edge Playwright passed registration, verification, sign-in, family creation,
invitation acceptance, promotion and demotion, seven sharing routes for both
accounts and overflow checks at 360, 390, 768, 1366 and 1920 pixels.
Eight additional setup guard tests passed. TypeScript, ESLint and the Vite
production build passed with the extended scenarios.
The browser also verified linked profile creation, consent without automatic
access, an explicit view grant and denial after consent withdrawal. For a
synthetic PNG it tested version selection, registered member sharing, preview,
byte-for-byte download and revocation. A separate anonymous context rejected
an incorrect password, displayed one preview, then denied another request
after reaching the link limit. The owner revoked the link.
Route coverage does not verify all actions on those pages.
The prior 55433 instance was unavailable without its session credentials.

## Emergency review policy

The previous endpoint and UI accepted zero delay. The minimum is now one hour,
the shortest existing positive UI option. The default remains 24 hours.
The server requires the full configured delay before owner approval, and
rejects historical grants below the minimum at request and delivery time.
Revoke and reissue any such grants. Existing database constraints still permit
legacy rows. This change has no migration and does not update stored grants.

Six timing tests passed. Four isolated integration cases passed for early
approval denial, explicit owner approval, approved download and approved
preview. Success cases used historical synthetic creation times with real
review and delivery clocks. The full suite started before this policy change
and cannot certify the revised policy on its own.
The updated Edge workflow passed in 3.7 minutes. It exercised a one-hour
authorization, request submission, the early approval warning and revocation
of both request and authorization. It did not fast-forward the browser clock.

## Regression record

The first whole-suite run on a new native PostgreSQL 19 cluster returned
170 passed, 4 skipped, 2 failed and 9 setup errors in 4114.37 seconds.
The two old schema fixtures lacked required version IDs. They now explicitly
test rejection of unbound active records before exercising valid grants.
The rotation test needs its own fresh migrated database. Eight sharing setup
errors also required a separate run. The original runner retained summary
lines only, so their individual causes have not been established.

A repeat with a dedicated rotation database returned 59 passes and three
errors where the Windows ACL verification subprocess timed out or could not
start. All three passed in an isolated repeat with the same ACL policy.
The final browser run also exercised the vault metadata panel and verified
the downloaded single-page PNG mask pixel and a preserved unmasked pixel.
The original document still downloaded byte-for-byte afterward.

The full run used the project virtual environment and `python -m pytest -q`
with a unique temporary test root, synthetic scanner, separate database roles
and test-only Windows DPAPI directories. The sharing integration fixture
defaults to 55433. LIFEVAULT_FAMILY_TEST_PORT may select a separate loopback
cluster on 55432 or 55434 with database lifevault_test_family_phase12.
The application and migration URLs must address that same disposable target.
LIFEVAULT_ROTATION_DATABASE_URL must point to a different, empty, migrated
lifevault_test_rotation_ database. No permanent data or grants were changed.

## Repeating isolated setup

Use a dedicated migrated test database named lifevault_test_browser_ followed
by eight lowercase hexadecimal digits. Set APP_ENV=test, LIFEVAULT_SHARING_E2E=1,
LIFEVAULT_TEST_POSTGRES=1, LIFEVAULT_SCHEMA_TEST=1 and LIFEVAULT_BROWSER_DATABASE
to that exact name. The default test port is 55433. Explicitly set
LIFEVAULT_BROWSER_PORT=55432 or 55434 only for an independent local test cluster.
Use separate test DATABASE_URL and MIGRATION_DATABASE_URL values with the app
and migrator logins. Never use permanent environment files for test setup.

From backend run `python -m app.core.browser_reference` using the project venv.
Remove MIGRATION_DATABASE_URL from the browser process environment. Use a new
private LifeVault-Test- directory for LIFEVAULT_BROWSER_ROOT, its mail child
for AUTH_MAIL_DIRECTORY and http://127.0.0.1:8001 for LIFEVAULT_BACKEND_ORIGIN.
From frontend build the app and run
`npx playwright test --config=playwright.sharing.config.ts`.
Startup checks reference codes with the application login and performs no DDL.
For a separate build, run `npm run build -- --outDir ../.cache/sharing-build`
and set LIFEVAULT_SHARING_BUILD=isolated before Playwright. Use the same
loopback backend origin for preview. Keep synthetic test artifacts private.

## Permanent activation requires separate approval

1. Finish isolated regression and functional checks for consent, permissions,
   delivery, expiry, limits, revocation and emergency waiting periods.
2. Verify a coordinated encrypted backup and independent restore of database,
   objects and versioned keys. Record the installed revision and review pending
   migrations and grants. Stop if restore or role checks fail.
3. Obtain explicit approval for the exact migration and seed changes. During
   a maintenance window pause writes and workers, confirm the permanent target
   and apply reviewed revisions with the migrator. Verify reference rows,
   least privilege and runtime readiness before resuming.
4. Smoke-test approved synthetic accounts, notification delivery and audit
   redaction. On failure keep writes paused and seek approval for recovery.
   Do not downgrade in place. Live sharing, uploads, OCR and SMTP require
   independent approval.
