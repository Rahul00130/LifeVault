# LifeVault permanent activation gate

**HOLD.** This is a proposed maintenance sequence. No approval is implied. Keep real documents, public traffic and outgoing mail disabled. See [release evidence](FINAL_ACCEPTANCE_TESTS.md) and the [operator guide](RELEASE_ACCEPTANCE.md).

The release head is 20261220_12. See [operator controls](OPERATIONS_RELEASE.md), [recovery handoff](RECOVERY_HANDOFF.md), [environment inventory](../infrastructure/production.env.example) and [TLS proxy example](../infrastructure/nginx/production.conf.example). Only the protected process environment supplies production values. Example files do not provision credentials.

## 1. Establish the change boundary

1. Record the operator, approved Windows service identity, exact source and built-file hashes including uncommitted changes, dependency versions, prior runnable build, outage window, maximum tolerable data loss and recovery time. Confirm the approved TLS hostname, mail provider, secret custodians, backup destination, retention and independent restore host. Obtain explicit approval for protected backup and recovery rehearsal before copying permanent data.
2. Confirm publisher evidence, current signed definitions, isolated detection and OCR evidence, recovery sign-off and regression results. A failed check freezes promotion. Do not install a signing root, suppress certificate errors, allow SHA-1 or exclude the scanner folder from Windows protections.
3. Close ingress. Stop schedulers, workers, exports, rotation and API writers. For a supervised instance use `./scripts/production.ps1 -Action stop` under its identity. Verify process exit, active sessions, locks, queue state and no pending publications. Keep writes frozen through verification. Stop if any volume or key version is unavailable.

## 2. Preserve and prove the rollback point

1. With a protected read-only session confirm database, port, migration role, schema owner, privileges and `SELECT version_num FROM lifevault.alembic_version`. The observed permanent revision was `20261213_08` on loopback 5432. Recompute the plan if this changes. Reconcile all document versions with ciphertext and wrapped keys. Resolve any non-available version before backup. Record counts only. Inventory roles, grants, PostgreSQL configuration, extensions, proxy and scheduler state separately. The snapshot covers the lifevault schema, referenced objects and document registry. Preserve authentication secrets separately in approved escrow.
2. Run under the source DPAPI identity. Use private absolute local paths outside the checkout. Set `$newSnapshot` to an unused directory and `$ciphertext` and `$registry` to verified storage and key roots. Inject only the restricted migrator URL through `LIFEVAULT_BACKUP_URL`. Use independent escrowed passphrases of 24–256 characters in the private terminal. Never pass secrets on command lines.

~~~powershell
./scripts/snapshot.ps1 -Operation backup -Snapshot $newSnapshot -Storage $ciphertext -Keys $registry
./scripts/snapshot.ps1 -Operation verify -Snapshot $newSnapshot
~~~

3. Remove the backup credential from the session. Preserve an immutable encrypted copy with a protected file-hash inventory. Verify the copy after transfer. Do not treat manifest verification as proof that keys or documents can be opened.

### Independent Windows host drill

1. Use a clean second Windows machine with independently provisioned PostgreSQL 19 binaries, matching trusted application build and locked dependencies. Disable inbound traffic, email and jobs. Use a new Windows identity with no access to the original profile, databases, storage, keys or network shares. Transfer only the authenticated backup through the approved protected channel. Retrieve the two recovery secrets separately. Start timing.
2. Provision a fresh loopback-only staging cluster on 55434 with a restricted lifevault_migrator login, lifevault_app role and empty database named lifevault_test_restore_ followed by a unique lowercase alphanumeric suffix. Grant the migrator CREATE on that database only. No lifevault schema may exist. Use a protected `LIFEVAULT_RESTORE_URL` with driver postgresql+psycopg, migrator role, 127.0.0.1, explicit port and staging database, without query options. Use independent, unused, absolute local storage and registry paths.

~~~powershell
./scripts/snapshot.ps1 -Operation verify -Snapshot $copy
./scripts/snapshot.ps1 -Operation restore-staging -Snapshot $copy -Storage $freshStorage -Keys $freshRegistry
~~~

3. Confirm revision, role grants, row counts, active key identifier, all historical key versions and object counts against the protected inventory. Restore opens each referenced version with authenticated metadata and checks nonce, size and object inventory. Check owner-authorized reads for old and current key generations, deny cross-owner access, and verify the restored registry after restart under the destination identity. Record counts, elapsed time, recovery point and losses without filenames or plaintext. Reject a partial restore. Use a new target for another attempt.
4. Preserve this baseline. Rehearse upgrades and seeding on a second disposable restored copy with reviewed staging-only credentials. Verify the existing schema and data are compatible, measure locks and validate the prior build against the baseline. Obtain independent witness sign-off before permanent changes. A second database on the same machine cannot demonstrate loss-of-host recovery.

## 3. Review and apply the exact change set

1. Under backend, with the reviewed isolated migration configuration, inspect `alembic heads`, `alembic history -r 20261213_08:20261220_12` and the four upgrade functions. Set MIGRATION_DATABASE_URL for lifevault_migrator and DATABASE_URL for lifevault_app to the identical host, port and database. Confirm schema ownership by the migration role. Review affected row counts and the loss of access with the owner. Revision 20261216_09 revokes legacy unbound document grants, 20261216_10 revokes unbound external links, and 20261218_11 revokes unbound emergency grants and affected requests. Never silently bind access to the latest version. Revision 20261220_12 revokes runtime UPDATE and DELETE on user_roles, enables row security and permits only plain member registration. Review every existing administrator grant and confirm it is authorized. This migration does not invalidate pre-existing grants. Verify role ownership and that no additional permissive policies grant elevated access. Reserve privileged changes for the approved schema owner.
2. **Separate approval required** for this backup identifier, these revocations, maintenance window, migration and seed. Use a clean maintenance process with the verified migration URL. Reconfirm endpoint, head and pre-change revision immediately before running. Stop on any nonzero exit. From backend run the following individually.

~~~powershell
../.venv/Scripts/python.exe -m alembic current
../.venv/Scripts/python.exe -m alembic upgrade 20261220_12
../.venv/Scripts/python.exe -m alembic current
../.venv/Scripts/python.exe -m app.core.seed_reference
~~~

3. Check the exact head, reference codes including in_app, version constraints, revocation counts, owner isolation, runtime DML grants and absence of runtime DDL privileges. Remove all maintenance, restore and backup credentials. No startup migrations.

## 4. Configure and start behind closed ingress

1. Use the dedicated service identity and a protected process environment. Set APP_ENV=production, SERVICE_PROFILE=native, LOG_LEVEL=INFO, DATABASE_URL for lifevault_app on 127.0.0.1:5432/lifevault with driver postgresql+psycopg, no query options. Configure independent LOCAL_STORAGE_ROOT, DOCUMENT_KEY_ROOT and LIFEVAULT_CONTROL_ROOT. Verify owner-only ACLs, free disk, DPAPI access, time sync and restart behavior.
2. Set AUTH_WEB_ORIGIN to the approved HTTPS origin, ALLOWED_ORIGINS to a JSON array containing only that origin, AUTH_SECURE_COOKIES=true, AUTH_SIGNING_KEY, AUTH_ENCRYPTION_KEY and AUTH_DIGEST_KEY to three independent protected base64-encoded 32-byte keys. Preserve existing encryption key continuity. Leave AUTH_MAIL_DIRECTORY unset. Configure approved AUTH_SMTP_HOST, AUTH_SMTP_PORT, AUTH_SMTP_USERNAME, AUTH_SMTP_PASSWORD and AUTH_MAIL_FROM. Require separate consent for live mail and its intended recipients.
3. Keep VAULT_TEST_SCANNER, VAULT_LIVE_UPLOADS, OCR_LIVE_PROCESSING and REMINDER_SMTP_ENABLED false. Production currently rejects these flags when true. Keep SHARING_ENABLED and PUBLIC_LINKS_ENABLED false. After separate approval, verified recovery receipt and HTTPS acceptance, optionally enable registered sharing first and restart with ingress closed. Confirm family consent, expiration, review timing, notification encryption and immediate revocation using approved controlled accounts. External links require both switches and separate authorization. Confirm password enforcement, rate limits, revocation during access and no sensitive request logging. To withdraw access, close ingress and stop the API, disable both switches, restart and check missing routes. Disabling the flags does not revoke underlying grants. Reconcile or revoke outstanding grants before another enablement. Do not switch the production environment to test mode.
4. Serve the verified production build at the same origin with SPA fallback, TLS, security headers, body limits and redacted logs. Route /api/v1 to loopback 8000 without SPA fallback. Run `./scripts/production.ps1 -Action check`. This is configuration validation only. Obtain explicit approval for production start and authentication mail before `./scripts/production.ps1 -Action start`. Keep the foreground process supervised.
5. From a second terminal require HTTP 200 and expected healthy dependency states through loopback and the TLS proxy for /api/v1/health and /api/v1/ready. Check unauthenticated denial, controlled account sign-in, MFA, secure cookie attributes, CSRF rejection, ownership, session revocation, audit redaction and approved delivery. Verify disabled features remain inaccessible. Check logs, alerts, queue duplication, shutdown and restart. Approve any test writes and recipients first.
6. Obtain owner sign-off on the exact enabled scope and residual risks before opening ingress. Monitor errors, latency, disk, database locks, backup alerts and delivery. Resume only separately approved workers after verifying idempotency. Record operator, timestamps, release hash and results.

## 5. Abort and rollback

On any failed gate, close ingress and stop writers. Confirm shutdown before touching storage. Preserve diagnostics and any intervening writes under restricted access. Never run a downgrade on the permanent database. Restore the verified pre-change set on a fresh target, validate the prior application, registry and object set together and reconcile new writes. Obtain explicit approval for a reviewed replacement cutover. The staging command cannot target production. Before restoring a pre-12 baseline, reconcile privileged roles under maintenance and restore the corresponding application version. Never grant the runtime login administrator provisioning rights to make a new build run on an older schema. Invalidate affected sessions, check notification deduplication and repeat health, authorization and recovery checks before reopening.
