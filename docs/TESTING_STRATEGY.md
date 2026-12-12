# Testing strategy

Phase 01 checks frontend dependency consistency, strict TypeScript, ESLint and production bundling. Pytest exercises liveness, readiness with unset/down services, CORS, response hardening, error sanitization and OpenAPI. Playwright serves the production bundle and verifies the real local HTTP request, connected and disconnected UI, retry and theme persistence. The disconnect test interrupts a browser request and retries against the native API.

When Docker is available, validate Compose configuration and exercise the ready endpoint with real backing services up and intentionally unavailable. Keep integration credentials unique and synthetic. Verify the public host-port boundary. Inspect staged files, tracked files and ignore rules before committing.

Future phase coverage adds cross-user authorization, rotation and revocation races, cryptographic tampering, file-processing limits, scheduler duplication and restore exercises. Require operational and accessibility checks before releasing a workflow.

Phase 01.5 exercises real synthetic filesystem round trips, invalid paths, hardlinks, missing storage and failed PostgreSQL connections. The optional live PostgreSQL test verifies SQLAlchemy connectivity, SELECT 1, runtime role restrictions and HTTP 200 readiness using a configured dedicated database. See [Native PostgreSQL verification](POSTGRES_NATIVE_CHECKS.md). A browser test exercises liveness separately from database readiness. Future persistent scheduler tests must verify single ownership, restart, timezone behavior, expiry and idempotent retries with real PostgreSQL.

## Phase 02

The default suite leaves server-dependent tests skipped when no test database is supplied. Dedicated tests use a real PostgreSQL instance, an Alembic-upgraded disposable database with a `lifevault_test_` name, separate data/migration identities and synthetic data. Set `LIFEVAULT_TEST_POSTGRES=1` and `LIFEVAULT_SCHEMA_TEST=1` for that run. Never point the destructive rollback scenario at the permanent service.

Test the empty upgrade, schema drift, double seed, privilege restrictions, owner-scoped references, timestamp and currency precision, key metadata, job idempotency, sharing concurrency, rollback and re-upgrade. Run the existing browser suite against the unchanged production bundle and a live API.

## Phase 02.6 security regression

Use two database runs. Enable LIFEVAULT_TEST_POSTGRES for the permanent database to verify connectivity and read-only permissions, leaving LIFEVAULT_SCHEMA_TEST unset. Separately start an isolated PostgreSQL instance with a lifevault_test_ database and synthetic roles, set both switches and run the complete suite plus disposable downgrade and re-upgrade. Keep the permanent data outside destructive tests.

Test that runtime settings omit MIGRATION_DATABASE_URL and migration settings read the separate file. Check the two exact Windows DACL allowlists, source and build output for secret material, and Git ignored paths. Request private storage through frontend and API HTTP paths using only a synthetic marker and verify it is unavailable publicly. Verify live health and readiness using the owner account and the permanent database.

## Phase 03

Run the authentication integration suite with the existing disposable `lifevault_test_*` database guard. Browser account flows require `LIFEVAULT_AUTH_E2E=1` and the same isolated backend and private capture directory. Reserve permanent validation for forward migration consistency, liveness and readiness.

The account browser scenario writes registration, desktop account overview and dark mobile session screenshots under the ignored frontend/test-results directory. Captures use synthetic accounts and omit setup QR, email links and recovery codes.

## Phase 04

Run document tests with synthetic payloads, an isolated Windows DPAPI registry, and a disposable database. Verify tag rejection, recovery and migration metadata independently before deploying.

## Phase 05

Add owner-scoped vault lifecycle and fixture byte comparisons to the isolated PostgreSQL and Edge suites. Synthetic scan activation requires an explicit test environment and disposable database.

## Phase 05.5

To exercise actual local ClamAV, supply LIFEVAULT_NATIVE_CLAMSCAN and LIFEVAULT_NATIVE_CLAM_DATABASE to the test process. For optional detection, point LIFEVAULT_OFFICIAL_EICAR_FILE to the official harmless fixture only if it is permitted and available. Keep Defender enabled. Use disposable vault test records and the protected staging directories.
