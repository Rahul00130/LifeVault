# Phase 09 verification

Focused disposable PostgreSQL verification passed for DST, monthly and yearly date normalization, overnight quiet hours, persisted occurrences, duplicate suppression, live in-app reads, owner isolation, snoozing, and private local email capture. Later verification runs are recorded below as they complete.

Forward revision `20261213_08` adds encrypted settings to notification preferences and an archive timestamp to notifications. Disposable upgrade, downgrade, re-upgrade, seed replay and Alembic consistency passed. A fresh DPAPI-protected PostgreSQL 19 backup was restored independently. The restored baseline matched 69 application tables, 920 constraints, 277 indexes and live row fingerprints at revision `20261213_07`. Archive `%LOCALAPPDATA%/LifeVault/database-backups/phase09-postgresql19.lvpg`, SHA-256 `8bb1c5b111ee4f2d701b1bb6a886680d57ddcd538b3a63b40dd3625bdf49eca6`.

The owner kept permanent PostgreSQL on `20261213_07`. No Phase 09 migration was applied there. Live health and readiness returned HTTP 200. The key recovery receipt verified, normal uploads were gated by `scanner_unavailable`, live OCR was disabled and external SMTP was off. A disposable test verified cancellation of a pending bill reminder immediately after its bill was fully paid.

One loaded Windows run with 120 synthetic personal reminders and 240 rules measured 6.37 seconds for discovery and materialization, 4.73 seconds for a bounded publication batch, 602 ms for unread count and 4.39 seconds for calendar retrieval. The Python process peaked at 156 MiB working set. These are single local samples taken with other verification work active. They exclude frontend rendering and do not describe throughput under sustained load.

The serial backend suite completed with 96 passes, zero failures and two native ClamAV skips in 305.66 seconds. It includes paid-bill invalidation, local capture of daily and weekly digests, and restart-style reconstruction against persisted occurrences. Earlier parallel verification hit Windows ACL fixture setup and PostgreSQL connection timeouts. TypeScript, ESLint, the production build and frontend and backend dependency checks passed. The credential scan covered 306 workspace files and 22 production bundle files.

After correcting the date field selector, a fresh complete Microsoft Edge run recorded four passes, zero failures and zero skips in 3.1 minutes. A dedicated scheduler created the browser fixture's in-app reminder. The workflow verified quiet-hour preference persistence, saving and reopening a reminder, notification visibility, mark-read behavior, and calendar navigation. SMTP remained disabled throughout verification. OS desktop display and crash recovery across an interrupted external transmission remain unverified.

## Phase 09.5

Permanent revision `20261213_07` remains active by owner decision. The existing backup passed a fresh isolated restore with matching fingerprints. A disposable regression run recorded 97 passes and two deferred ClamAV skips, including recovery of an interrupted claim as `delivery_unknown` without retry or duplicate in-app notification.

A separate controlled SMTP adapter test passed for pre-connection failure, temporary and permanent rejection, timeout during submission and timeout after the server already accepted the message. These are adapter tests. No external SMTP connection or recipient delivery was tested.

The scheduler logged encryption integrity errors when backend and Edge fixtures shared a database populated by several separate disposable key registries. The separate-database Edge run removed that fixture mismatch. The reminder workflow passed in that run and the account workflow hit an initial API reachability timeout.

The final fresh Edge retry used its own PostgreSQL database and matching registry. All four workflows passed, with zero failures and zero skips in 3.4 minutes. The reminder scheduler started and produced in-app notifications in that isolated run. Live health and readiness returned HTTP 200 against separately checked permanent revision `20261213_07`.

After direct owner approval, permanent migration `20261213_08` applied under write locks with a matching backup fingerprint. Row counts were unchanged before creating the explicit Phase 09.5 synthetic fixture. Alembic consistency and seed replay passed. Original application DML grants for reminders and notification tables remain in place, including the existing DELETE privilege. Schema creation, membership in the migration role, and writes to the Alembic and APScheduler internal tables remain denied to the runtime role.

Permanent API smoke used a uniquely labelled synthetic account and fictional sources. Both worker coordination locks were present, and a second scheduler process refused startup. In-app delivery covered personal reminders, overdue bills, subscription renewal, overdue maintenance, budget thresholds and custom financial deadlines. The warranty fixture was saved for a future expiry. Read/unread, completion, preferences, calendar and snoozed history were verified. A new due reminder created while the scheduler was stopped was delivered after restart. The test processes shut down gracefully and synthetic records were retained.

The complete post-approval isolated backend regression passed 98 tests with two native ClamAV skips and zero failures. A fresh isolated Edge run passed all four workflows in 3.5 minutes. ESLint, TypeScript and production build passed before the browser run. Backend and Edge used separate databases and key registries.

The native permanent launcher started frontend, API, scheduler and delivery worker. Live readiness returned HTTP 200 with PostgreSQL, storage and document keys up. The permanent Edge smoke verified the authenticated inbox, persistence after reload, dynamic unread bell and authorized source navigation. Finance catalogs, assets, vault catalog and OCR job listing returned successful authenticated responses. The future warranty occurrence appeared as scheduled. Earlier browser attempts hit login or locator timeouts before the successful retry.

The synthetic smoke account `a505efd4-924e-4d67-aa3d-15be955a3b17` was suspended and its sessions revoked after testing. All synthetic records were retained. The native launcher remained active. External SMTP, normal uploads and live OCR were disabled.
