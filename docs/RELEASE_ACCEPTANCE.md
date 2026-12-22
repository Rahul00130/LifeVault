> **Revision 12 update** See [administrator, sharing and release results](OPERATIONS_RELEASE.md) and the [four-migration plan](ACTIVATION_GATE.md). Earlier revision 11 results below are historical. Activation remains on hold.

# LifeVault native release review · 19 December 2026

> **Activation held.** See the [latest regression and trust evidence](RELEASE_RECHECK.md) and [ordered activation and independent-host drill](ACTIVATION_GATE.md).

**Release held.** These are operator instructions for a future approved maintenance window. No permanent migration, production start or live delivery has been authorized. Use synthetic fixtures until release approval.

## Using the new tools

* In All documents, open File details. Review the category hint, issuer, dates and filing advice. Applying a matching category saves it if there is still no category. Ambiguous titles require manual review. The score gives 25 points each for category, issue date, issuer and either a folder or tags. It cannot establish authenticity or validity.
* Review suggested metadata masks separately from the document. TXT analysis reads up to the first MiB. For images and PDFs, inspect the available local extraction results in Document understanding. Pattern counts may miss handwriting, uncommon layouts, cropped pages and OCR errors. Review every page visually. Email, payment address, bank code, PAN-like and long-number matches are hints.
* Select the scanned version to redact. Cover the entire private area with a margin. For PDFs review and confirm each page, including unchanged pages. Export needs at least one mask. The current limit is 100 pages and 32 masks per page. If processing exceeds limits, keep the file private. Inspect the downloaded copy in a separate viewer before sharing. The PDF contains freshly rasterized RGB pages. Searchable text, links, annotations, attachments, accessibility structure and digital signatures are lost. Use the PNG option for images. The original and its version history remain private and unchanged. Protect downloaded copies separately.
* Expand an asset warranty to check missing receipt, terms, expiry, existing drafts, provider requests, service history and overdue follow-up. Review the incident and coverage dates with the provider. Save a claim draft and update it after contact. The assistant sees up to 100 linked documents and 100 claims. It never submits a claim.
* Review suggested deadlines on the dashboard with privacy mode off. Review timing and timezone in Reminders before accepting a rule. The dedicated scheduler must run for actual delivery. Verify the resulting in-app notification. External messages stay off.

## Before any permanent migration

1. Obtain maintenance approval. Record operator, source revision, database identity, deployment version, approved downtime and recovery objectives. Inventory the native PostgreSQL server, extensions, owners, grants, schema revision, ciphertext locations and key versions. Store only redacted evidence. Resolve pending publications or legacy objects before using the snapshot command.
2. Inspect every Alembic upgrade and generated SQL from the observed revision to the reviewed head (isolated head 20261218_11). Review existing-row backfills, ownership constraints, locks, grants, seed changes and downgrade risks. If the existing layout predates snapshot support, require a compatible encrypted offline backup and successful independent restore first.
3. Stop ingress, API, workers, scheduled tasks and rotation. Confirm no writers remain. Use approved PostgreSQL binaries, local ACL-restricted directories outside the checkout and a dedicated maintenance session. Keep the two independent passphrases separately escrowed outside the host. Supply LIFEVAULT_BACKUP_URL only through a protected process environment, using lifevault_migrator at 127.0.0.1 port 5432, database lifevault. Never place credentials in command history.

~~~powershell
./scripts/snapshot.ps1 -Operation backup -Snapshot $newSnapshot -Storage $ciphertext -Keys $registry
./scripts/snapshot.ps1 -Operation verify -Snapshot $newSnapshot
~~~

4. Retain the entire authenticated set together. It includes a schema-scoped encrypted PostgreSQL dump, referenced encrypted versions, encrypted key registry and authenticated inventory. Verification checks dump blocks and file integrity. It does not prove key recoverability. Independently escrow authentication keys, infrastructure secrets, role definitions, configuration, TLS material and deployment artifacts. Store a protected offline copy and verify it again after transport. Retain according to approved recovery and deletion policies.
5. On an isolated host prepare the restricted roles and an empty lifevault_test_restore_* database with no lifevault schema, port 55432 or 55434 on loopback. Use a new maintenance session with LIFEVAULT_RESTORE_URL pointing only to this staging database. Use fresh output paths. Restore only trusted snapshots. Quarantine partial results after failure and start again with fresh targets.

~~~powershell
./scripts/snapshot.ps1 -Operation restore-staging -Snapshot $newSnapshot -Storage $freshStore -Keys $freshRegistry
~~~

6. Confirm revision, grants, row counts, object inventory, historical and current key access, authenticated decryption, representative downloads, MFA, ownership and revocation. Keep outbound delivery off. Rehearse migration, seed twice and repeat checks on a disposable restored copy. Record elapsed time and data loss window. A same-machine synthetic drill cannot certify recovery on a replacement host.
7. Obtain explicit approval for the exact permanent changes and rollback point. Only then apply reviewed migrations under the maintenance role and seed separately. Remove maintenance credentials. No startup DDL. Keep writes frozen until verification.

## Serving and rollback

Use a dedicated Windows identity and protected process environment with APP_ENV=production, SERVICE_PROFILE=native, non-debug logging, restricted lifevault_app runtime URL, independent external storage, key and LIFEVAULT_CONTROL_ROOT directories, HTTPS AUTH_WEB_ORIGIN matching the sole ALLOWED_ORIGINS entry, secure cookies and three distinct random 32-byte authentication keys encoded as base64. Production authentication requires approved SMTP and a sender. Do not start with live SMTP before separate approval. Keep synthetic scanner, real uploads, OCR processing and reminder SMTP false. Sharing routes remain test-only.

Run scripts/production.ps1 -Action check for offline validation. After activation approval, use -Action start in the foreground behind a reviewed same-origin TLS proxy serving the built frontend with SPA fallback and /api/v1 routed to loopback port 8000. Restrict upload sizes, enforce security headers and suppress request bodies, tokens, private paths and query strings in proxy logs. Check health, readiness and authenticated smoke tests before admitting traffic. Validate worker supervision separately. Use -Action stop under the same identity and wait for process exit. Investigate stale control files and PID ownership before maintenance.

If integrity, readiness, authorization or migration checks fail, keep ingress closed, stop writers and preserve diagnostics. Never downgrade the only database. Restore the verified pre-change set on a separate target, revalidate it with the prior build, review any intervening writes and obtain explicit approval for cutover and reconciliation. The staging command cannot overwrite production. Revoke invalid sessions and validate notification deduplication before releasing the queue. Reopen only after owner sign-off.
