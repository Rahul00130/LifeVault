> **Local hackathon release** The existing personal database was backed up and upgraded to 20261220_12. The separate synthetic demo is available. Use the [Windows local guide](LOCAL_HACKATHON.md). Earlier deployment holds below refer to the previous public deployment scope. Real uploads and live OCR remain disabled.

# Release checkpoint - 20 December 2026

Revision 20261220_12 is verified on disposable databases. The full backend suite passed 217 tests with five opt-in skips. Separate recovery passed through revision 12. All seven browser scenarios passed. Review [the current software and operations report](OPERATIONS_RELEASE.md) before using earlier evidence. No permanent activation was performed.

> **Revision 12 update** See [administrator, sharing and release results](OPERATIONS_RELEASE.md) and the [four-migration plan](ACTIVATION_GATE.md). Earlier revision 11 results below are historical. Activation remains on hold.

> **Activation held.** See the [latest regression and trust evidence](RELEASE_RECHECK.md) and [ordered activation and independent-host drill](ACTIVATION_GATE.md).

> **19 December 2026** Release held. Phases 13–15 now include raster redaction, local review, staging recovery and production safeguards. See the [release runbook](RELEASE_ACCEPTANCE.md) and [test report](FINAL_ACCEPTANCE_TESTS.md).

On 20 December 2026 the isolated backend regression passed 212 tests. All five opt-in checks passed separately. All six Edge scenarios passed together on the new build. Separate local PostgreSQL instances verified revision 08 recovery and upgrade through 11. Publisher trust, independent-host recovery, concurrent workload validation and operational acceptance remain outstanding.

# Phase 02.6 status

## Hardening and verification

| Check | Result |
| --- | --- |
| Secrets | The Windows owner, SYSTEM and Administrators are the only principals on the protected .env and .env.migration DACLs. BUILTIN Users and inherited entries were removed. The restricted sandbox identity cannot read the files. |
| Credential separation | .env contains the runtime database URL. Migration and seed commands read .env.migration. Developer launchers remove any inherited migration URL. The same local owner can still read both files. |
| Native storage | The sandbox-owned workspace storage was empty. The Windows owner's private LocalAppData LifeVault storage is now configured. The legacy empty directory was left untouched. Real document encryption remains planned. |
| PostgreSQL network | Reviewed the Windows service data directory, actual configuration, SCRAM authentication rules, active TCP snapshot and Windows firewall profiles. With explicit approval, backed up postgresql.conf, set only listen_addresses to localhost and restarted PostgreSQL 19. TCP 5432 was observed listening on 127.0.0.1 only. HBA and firewall settings were not edited. |
| PostgreSQL and migrations | Permanent connectivity and role restrictions passed. The 64 application tables and Alembic metadata table remain at 20261211_01. Alembic found no new upgrade operations. |
| Backend regression | Permanent run: 15 passed, 18 disposable-only tests skipped by design. Disposable run: all 33 passed, including the 18 schema tests. Downgrade and re-upgrade ran only in the isolated database. |
| Frontend regression | TypeScript, ESLint, production build and both Edge tests passed on the isolated browser rerun. The first browser run timed out in one test while a dev-server launch overlapped it. The existing Zod build warnings remain. |
| Live verification | Frontend and health returned HTTP 200. Readiness returned HTTP 200 with permanent PostgreSQL and private storage up after the restart. Private object and credential file paths returned denial responses. |
| Git and secrets | Reviewed the baseline files and built assets for credential material; protected files, private data, dumps and local outputs are excluded. Local baseline subject: chore: establish verified LifeVault Phase 02.6 baseline. No remote or push. |

The Windows service backup is in the protected LifeVault backup directory under LocalAppData. The active file differs from the backup only in the one approved listener setting. Direct PostgreSQL and application startup verification use the Windows workspace owner identity. This section records the Phase 02.6 baseline.

---

# Phase 02.5 verification history

Permanent database activation verified on Windows PostgreSQL 19.0 at 127.0.0.1:5432.

| Check | Result |
| --- | --- |
| Database and migration | Dedicated lifevault database/schema. Alembic 20261211_01 is head. Alembic check found no new upgrade operations. The 64 application tables and separate alembic_version table match the expected inventory. |
| Permissions | lifevault_migrator owns the schema and 65 tables. Both login roles are restricted and separate. Runtime table grants verified across all 65 tables, including read-only reference data, append-only event tables, and no rights on migration/scheduler state. Runtime cannot create in the schema or database, create temporary tables, or assume the migrator role. |
| Seeds | Twice-run seed produced the same 33 rows across seven reference tables, including unchanged IDs. |
| Live native app | Existing development scripts started frontend and backend. HTTP frontend 200, health 200, readiness 200 with postgresql and storage both up. PowerShell PostgreSQL connectivity and health scripts passed. |
| Tests | Backend 14 passed, 18 skipped by the disposable-database guard. The live permanent database test was enabled. Existing Phase 02 isolated test results remain recorded below. Frontend TypeScript, ESLint, production build and two Edge browser tests passed. |
| Git | main has no first commit, index is empty, no remotes are configured. Git ignore and baseline source secret-pattern checks passed. Proposed first commit: chore: establish verified LifeVault Phase 02.5 baseline. No files staged and no commit or push performed. |

## Security follow-ups

- Both URLs are in the ignored root .env. Windows ACL inspection found inherited Modify access for BUILTIN Users. File ACL hardening requires explicit approval and remains pending.
- PostgreSQL reports listen_addresses = '*' and SSL off. LifeVault verified using IPv4 loopback. A local-only installation should bind to localhost after the owner confirms other clients do not need non-loopback access. Server configuration and firewall settings were not changed.
- Existing Zod production build annotation warnings remain. No destructive tests were run against permanent data, and Phase 03 was not started.

---

# Phase 02 verification history

## Delivered

- 63 SQLAlchemy domain/reference models and the APScheduler internal table. Initial revision `20261211_01` creates the 64 tables and a separate Alembic revision-tracking table.
- 133 foreign keys, 151 check constraints, 94 unique constraints and 104 explicit indexes, including partial and unique indexes. Model inventory, full ERD, sensitivity classification and retention policy are documented.
- Restricted application and migration identities, idempotent system reference seeds, transaction scope and owner-scoped repository foundations. No database DDL is called during API startup.
- No frontend routes or visual changes. The application still exposes the welcome screen and system probes.

## Verified

| Check | Actual result |
| --- | --- |
| Workspace | Windows 11 build 26300 with Python 3.14.7, Node 24.21.0 and npm 11.19.0. RAM 7.83 GiB total / 0.85 GiB available at inspection. Disk 324.8 GiB free. Git CLI absent. Existing dependency check passed. |
| Disposable PostgreSQL | Native PostgreSQL 17.12, loopback only. Separate restricted application and migration roles created in the isolated cluster. Special characters in generated test credentials accepted through URL encoding. |
| Migrations | Empty upgrade to `20261211_01`, schema drift check, duplicate seed run, disposable downgrade to base, re-upgrade and final drift check passed. |
| Backend | 32 tests passed against actual disposable PostgreSQL. Coverage includes constraints, monetary precision, UTC, permission denial, ownership, rollback and a concurrent one-use link reservation. |
| Live HTTP | Liveness returned 200. Readiness returned 200 with both dependencies available, 503 after PostgreSQL was stopped and 200 after restart. |
| Frontend | Strict TypeScript, ESLint and the existing Vite production build passed. Both Edge browser tests passed. Existing upstream Zod annotation warnings remain. |
| Secret exclusions | Existing Git ignore rules protect .env and local test artifacts. Tracked-state and source secret-pattern checks passed. |

## Blocked and pending

- The permanent PostgreSQL 19 Windows service accepts connections on loopback port 5432. Administrative login requires its password. Both local database URLs are unset. No permanent role, database, service or client was modified. [Local provisioning and credential prompts](MIGRATION_GUIDE.md)
- Authentication flows, actual encryption, document uploads, OCR, reminder delivery, scheduler execution, authorization APIs, analytics and dashboard pages remain planned. Longer folder-cycle checks, payment reconciliation, consent and access policies require the owning application services.

The code and isolated verification acceptance criteria are met. Permanent development connectivity remains blocked as reported above.

---

# Phase 01.5 verification history

## Implemented

- Native development defaults to PostgreSQL, private filesystem storage and the existing React/FastAPI application.
- Local storage uses generated UUIDs. The storage adapter accepts synthetic opaque bytes and is outside the public frontend.
- Native readiness probes PostgreSQL and performs a real local write/read/delete check. Liveness remains available when readiness fails.
- APScheduler 3.11.3 is installed with a PostgreSQL job-store factory. Dedicated scheduler startup, durable job tracking, business execution and migrations belong to later phases.
- PowerShell scripts cover setup, single and combined startup, PostgreSQL checks, tests and health. Optional Compose, Redis, Celery and MinIO wiring is preserved in the deployment profile.

## Verified environment and dependency compatibility

Windows 11 build 26300, Python 3.14.7, Node 24.21.0 and npm 11.19.0 were available. Available RAM at inspection was 0.64 GiB of 7.83 GiB. The C drive had about 325 GiB free. Ports 5173, 8000 and 5432 could bind at inspection. Git CLI was absent and the existing Git repository is intact. No PostgreSQL service was detected initially. At final inspection, the PostgreSQL 19.0 Windows service was running and accepting connections on 127.0.0.1:5432. The agent did not install or modify that Windows service.

The native dependency installation and pip check passed with Python 3.14.7. Windows wheel metadata showed compatible distributions for APScheduler, OpenCV, pandas, Pillow, PyMuPDF and the PaddleOCR wrapper. The checked PaddlePaddle PyPI release did not provide a compatible Windows Python 3.14 wheel. Keep Python 3.12 as a side-by-side option if needed and recheck the framework's official installation matrix when OCR begins.

## Tests

| Check | Actual result |
| --- | --- |
| Backend | 14 tests passed with PostgreSQL integration enabled on a checksum-verified portable PostgreSQL 17.12 instance. |
| PostgreSQL privileges | Dedicated lifevault database and non-superuser role provisioned in the disposable cluster. SQLAlchemy SELECT 1, role restrictions, schema usage, and actual denied CREATE verified. |
| Live HTTP | Health 200 and readiness 200 with PostgreSQL and storage up. Readiness returned 503 with PostgreSQL down and storage up after the temporary cluster stopped. Liveness stayed 200. |
| Local storage | Synthetic write, read, byte comparison, delete, traversal/hardlink rejection and private-directory readiness passed. |
| Frontend | TypeScript, ESLint and production build passed. Two Edge browser tests passed against the production bundle and the native FastAPI service. |
| PowerShell | Seven scripts parsed. Setup ran twice and preserved .env. Combined startup served both ports and shut both down. PostgreSQL and health scripts passed on the portable cluster. |
| Secret handling | Git ignore and tracked-state checks passed. Disposable database credentials stayed in ignored configuration and were removed after the test. |
| Optional Compose | Compose schema, host-port boundary and explicit deployment profile passed static checks. |

## Pending and known limitations

- The permanent PostgreSQL 19 service requires its administrator password for provisioning and the root .env still has no application DATABASE_URL. Use the existing service and provision the application role/database via the [native setup guide](DEVELOPMENT_SETUP.md). No OS-level installation was performed. The service is listening on 0.0.0.0:5432. For a local-only service, the owner should review its existing clients and configure a loopback listener as described in the setup guide.
- Docker CLI and deployed Compose containers remain outside the native verification run. The optional Compose schema and deployment isolation passed.
- Storage preparation and native runtime should use the same Windows identity. Tests running under a separate Windows security token used temporary storage owned by that runner. Existing Zod build annotation warnings remain.
- Authentication, business schema, encryption, real documents, OCR and business job workflows remain planned. See the [roadmap](DEVELOPMENT_ROADMAP.md).

The Docker-free code transition is complete and verified against native PostgreSQL. Permanent local database provisioning remains gated on authenticated access to the existing Windows service.

---

# Phase 01 verification history

## Implemented

- React/Vite welcome screen, reusable shadcn-style button, theme persistence, reduced-motion support and live API connection feedback.
- FastAPI liveness and readiness, OpenAPI, structured logs, request IDs, safe errors, response headers and restricted development CORS.
- Windows PowerShell scripts, modular source tree, CI workflow and development Compose definitions.
- Local Git repository on main. The index is empty and there are no remotes.

## Tested

| Check | Result |
| --- | --- |
| Windows environment | Windows NT 10.0.26300.0, Node 24.21.0, npm 11.19.0, Python 3.14.7 |
| Dependencies | npm installation and npm ls completed. Python requirement pins and pip check passed. |
| Frontend | Strict TypeScript and ESLint passed. Prettier formatted source. Production bundle completed with 485.23 kB minified JavaScript and 157.08 kB gzipped. |
| Browser integration | Two headless Edge tests passed against the production bundle and live FastAPI. Tests verified the connected state, persisted theme, failed request feedback and recovery via retry. |
| Backend tests | 8 passed, including 503 for unavailable configured or production-required dependencies. |
| Live API | Health, standalone readiness and Swagger returned HTTP 200. Readiness reported PostgreSQL, Redis and storage as unconfigured in standalone mode. |
| Developer tooling | Five PowerShell scripts parsed. The health script passed against the live service. |
| Git and structure | Required source layout, 14 representative ignore rules, empty index and source secret-pattern check passed. |
| Compose | YAML passed the Compose Specification schema. Dockerfile references resolved, and only the frontend publishes a loopback port. |

Installed core frontend versions are React 19.3.1, TypeScript 5.9.3, Vite 7.3.8, Tailwind CSS 4.3.5, Framer Motion 12.43.0, Lucide React 0.562.0, React Router 7.18.7, TanStack Query 5.108.7, Zustand 5.1.0, React Hook Form 7.93.0, Zod 4.6.7, Recharts 3.11.3, ESLint 10.16.0, Prettier 3.10.2 and Playwright 1.66.0. shadcn/ui is configured with its local component source. See [the npm lockfile](../frontend/package-lock.json).

Installed Python versions are FastAPI 0.167.0, Uvicorn 0.56.0, SQLAlchemy 2.0.59, Alembic 1.20.1, Pydantic 2.14.4, Pydantic Settings 2.16.4, Cryptography 49.0.0, Argon2-cffi 25.1.0, PyJWT 2.15.1, PyOTP 2.12.5, Psycopg 3.3.10, redis-py 7.4.1, boto3 1.44.23, Celery 5.7.0 and Pytest 9.2.0. Celery Beat is included with Celery and scheduled jobs are planned. See [runtime requirements](../backend/requirements.txt) and [test requirements](../backend/requirements-dev.txt).

## Pending

- Authentication, user management, database business models and migration history, document encryption, OCR, financial and asset tracking, reminders, notifications, calendar, analytics, family access, backup, monitoring and admin are planned. See the [roadmap](DEVELOPMENT_ROADMAP.md) for dependencies and release criteria.

## Blocked

- Docker engine and CLI, Compose CLI, and a native PostgreSQL service were unavailable. Container startup, Compose CLI validation and readiness with live PostgreSQL, Redis and MinIO require a Docker host.
- Python 3.12 is unavailable locally. The Dockerfile and CI target it and installed direct dependency metadata permits it.

## Known issues

- Git for Windows CLI is absent. Git initialization and ignore checks used workspace-local Dulwich 1.2.22.
- Rollup reports two Zod dependency comment-annotation warnings. The build and browser tests passed.
- The Windows execution sandbox prevents esbuild from reading a parent directory during bundling. The production build succeeded with permission to run outside that sandbox.
- MinIO Community Edition upstream is archived. The development image builds a pinned release from upstream source and its runtime remains unverified here. [Upstream MinIO release](https://github.com/minio/minio/releases/tag/RELEASE.2025-10-15T17-29-55Z)

Local Phase 01 acceptance is met. Compose runtime verification remains pending on a Docker-capable host.

## Phase 03

The Phase 03 workspace contains the account API and UI, revision `20261212_02`, protected auth initialization, and synthetic regression coverage. Verification results for this revision are recorded separately from the historical Phase 02.6 baseline.

| Phase 03 checkpoint | Result |
| --- | --- |
| Permanent PostgreSQL 19 | Alembic revision 20261212_02 at head. Alembic check found no drift. Runtime counted 66 application tables, has scoped auth access, and is denied schema CREATE and Alembic tracking reads. |
| Windows secret isolation | .env.auth generated under the owner, ignored by Git, and verified with owner, SYSTEM and Administrators only. Existing runtime and migration ACLs were verified. |
| Permanent API | Health 200. Readiness first returned 503 with PostgreSQL down and storage up, then 200 with both up. The CSRF route returned 200 with no-store. |
| Isolated PostgreSQL | Final disposable PostgreSQL 17.12 run with cryptography 50.0.0: 39 passed, 0 failed, 0 skipped. Earlier runs encountered connection timeouts and a test that inherited configured keys. The final suite used a bounded pooled auth timeout and explicitly isolated the missing-key case. |
| Email | Local capture tested in the backend. SMTP is configurable and external delivery verification is pending provider configuration. |
| Browser regression | Edge passed all three tests with cryptography 50.0.0 after correcting password and profile form accessible names. The account scenario covers registration, captured email verification, sign-in, profile and theme, refresh after removing the access cookie, password recovery, TOTP setup, a recovery-code login, mobile navigation and sign-out everywhere. |
| Frontend checks | TypeScript, ESLint and the Vite production build passed. Two existing Rollup warnings in Zod remain. |
| Dependency review | npm audit reported zero advisories. PyPI flagged the original cryptography pin for CVE-2026-69247. Upgraded the workspace and pin to 50.0.0, which showed zero active PyPI advisories. pip check passed. |
| Secret scan | Ignored environment files, private storage and frontend artifacts were checked. No matching live credentials were found in source candidates or production frontend assets. |
| Known limitations | SMTP delivery requires provider configuration. Local password blocklist coverage is limited, and multi-key auth rotation is future work. |

Proposed local commit subject: feat: add LifeVault account authentication and security. The Phase 02.6 baseline remains at 4e5ad3f0d2646b9391a5692e473cd69d9be7ccc4.

## Phase 04

Phase 03 local checkpoint: `7512576450d1c5090621938e0fdd5d0b55057782`. Phase 04 adds the internal document engine, protected key tooling, and revision `20261212_03`. See [Encryption test report](ENCRYPTION_TEST_REPORT.md) for measured results.

| Check | Phase 04 result |
| --- | --- |
| Permanent PostgreSQL | 19.0 on loopback IPv4 and IPv6. Alembic 20261212_03 at head, no drift, 66 application tables. Restricted runtime can update lifecycle fields and cannot create schema objects or read Alembic tracking. |
| Key protection | CurrentUser DPAPI registry initialized. Owner-only directory DACLs verified. The configured key directory remains outside Git and separate from ciphertext. Runtime environment ACL unchanged when adding the registry path. |
| Live API | Health 200, readiness 200 with PostgreSQL, storage and document_keys up, and auth CSRF 200. |
| Synthetic verification | Isolated backend 54 passed, 0 failed, 0 skipped. Focused final database lifecycle rerun passed. Edge 3 passed, 0 failed, 0 skipped. |
| Security checks | Source and production bundle had no matches for live database, authentication or document key material. npm audit zero, pip check passed and PyPI reported zero active advisories for the installed cryptography release. |
| Build | TypeScript, ESLint and Vite production build passed. The existing Zod annotation warnings remain. |
| Recovery and limitations | Synthetic portable key restoration and mixed-version rewrap passed. Back up the live registry interactively before storing real data. Reconciliation reports missing or unreferenced items without deleting them. Public upload and authorized download routes remain future work. |

## Phase 05

Phase 04 checkpoint `5544235e25f589b944eab4fc5eab52e1881e5f80` is committed locally. Phase 05 adds the authenticated vault, bounded upload pipeline, local scanner contract and the incremental `20261212_04` schema. See [vault test report](DOCUMENT_VAULT_TEST_REPORT.md).

Phase 05 verification recorded 59 passing backend tests and four passing Edge tests. The permanent PostgreSQL database is at 20261212_04, with API readiness HTTP 200. Live key recovery remains pending owner execution, and a usable ClamAV installation was unavailable. Real uploads therefore remain disabled. Local Phase 05 commit proposed: feat: add secure document vault and file management.

## Phase 05.5

Phase 05 local checkpoint `0b6acf6109cf169d50e5d95394cb63e67e252641` is committed. Phase 05.5 adds recovery proof and native scanner gates. A protected temporary local destination was prepared pending owner backup and restore. Native ClamAV and the actual scanner workflow remain pending. Normal uploads remain off.

Verified PostgreSQL 19.0, 66 application tables, 15 categories, and Alembic 20261212_04 with no drift. Live health and readiness returned HTTP 200. Owner-only key and incoming plaintext directories passed ACL checks. Live upload status was recovery_pending.

The isolated main regression run passed 59 backend and 4 Edge tests. The vault browser test used the explicitly guarded synthetic scanner and compared downloaded bytes with its input. The native scanner and live upload workflow require separate verification. External SMTP delivery also remains pending.

Current limits include 25 MiB per file by default, 512 MiB ciphertext quota per owner, two in-flight uploads, one real scan per worker, a ten-file or 100 MiB frontend queue, 500 encrypted title search candidates, PDF first-page preview, and manual recycle-bin retention.

Owner selected a temporary protected local backup and deferred native ClamAV setup. The backup folder is prepared. The backup and isolated restore were still absent at verification. The local drill can verify recovery but cannot protect against loss of the same drive. Native scanner tests remain skipped and normal uploads remain disabled.

### Phase 05.5 live recovery verification

The Windows owner created and authenticated a portable backup, then restored it into a separate registry. The existing verifier checked the backup digest against the isolated restore provenance, matched the active version and all registry key material, and exercised the restored wrapping, metadata and fingerprint keys with synthetic inputs. One active KEK and zero historical KEKs were present. Owner-only directory ACLs passed. The DPAPI-protected recovery receipt was recorded and verified against the current live registry.

The encrypted backup is stored on the same local drive as the live registry. It verifies the recovery procedure and does not cover loss of that drive. ClamAV remains deferred and the live upload gate reports scanner_unavailable. Future OCR development can use isolated synthetic fixtures after the regression gate is checked.

The recovery file ACL check confirmed owner-only access to the encrypted backup and all five restored files. With explicit owner approval, only the isolated restore was removed. The backup hash was unchanged and the receipt remained valid after cleanup. Permanent health, readiness and CSRF bootstrap returned HTTP 200.

Final post-recovery regression on disposable PostgreSQL: 67 passed, zero failed, two deferred native ClamAV tests skipped. Edge: four passed, zero failed, zero skipped. ESLint, TypeScript and production build passed with the existing Zod annotation warnings. The synthetic-only development gate for Phase 06 is clear. Real uploads remain disabled pending configured and verified native malware scanning.
# Phase 06 local OCR

**Implemented** — Native PDF recognition, bounded local image OCR adapter, owner-scoped PostgreSQL queue and execution ledger, encrypted extraction and corrections, and an authenticated review workspace.

**Tested** — Tesseract 5.5.3 runs from the Windows user profile with verified English and Hindi models. Native PDF, scanned English, mixed English/Hindi and combined native/scanned PDF recognition work on synthetic fixtures. The disposable PostgreSQL and Edge workflow covers owner-scoped jobs and encrypted review.

**Pending** — The permanent database remains on `20261212_04`. The forward OCR migration `20261212_05` has been exercised against a disposable cluster. Follow the database recovery and rollout steps before enabling the OCR workspace on a permanent database. Additional difficult-image benchmarks, original-preview coordinate mapping, complex table extraction and Hindi-specific normalization rules remain pending.

**Blocked** — Native ClamAV remains deferred. Normal uploads and live recognition remain gated.

See [OCR tests](OCR_TEST_REPORT.md) and [OCR setup](OCR_ENGINE_SETUP.md).



## Phase 06.5 advanced OCR and permanent schema

**Permanent database:** PostgreSQL 19.0 at revision 20261212_05. The owner-only DPAPI archive was restored in a separate PostgreSQL 19 cluster and verified. All 66 application tables and one migration table retained their pre-migration row counts.

**Implemented:** Source-page coordinates for uniquely matched PDF and scanned text, bounded pageable preview with zoom, confidence filtering, execution timestamps and owner queue counts, Hindi labels and Devanagari normalization, aligned invoice tables and encrypted edits, verified-field handoff data, and opt-in native OCR launcher.

**Blocked:** Tesseract installer and installed executable report an Authenticode certificate validity error. The archive digest and file comparisons support integrity. Real OCR remains disabled pending independent publisher validation and native ClamAV. Offline recovery, broad handwriting recognition and complex invoice layouts remain pending.


## Phase 07 asset lifecycle

The protected PostgreSQL 19 archive was restored in an isolated database before the owner-approved forward migration. Permanent revision is 20261213_06 with 67 application tables. Existing table row counts and existing asset category records were preserved.

Implemented asset registration and editing, owner-defined categories, bounded library search, archive and restore, verified OCR drafts, secure document links, warranties and claims, service history, maintenance actions, currency-separated cost reporting, estimates, and reminder candidate contracts. The vault scanner and live OCR activation controls remain off. Phase 08 has not started.

See [Phase 07 tests](ASSET_TEST_REPORT.md) for current checks and remaining coverage.

## Phase 08 personal finance

See [finance test report](FINANCIAL_TEST_REPORT.md) for verification and activation status. ClamAV and live OCR gate requirements still apply.

Core finance workflows and the disposable migration were verified in Phase 08. That checkpoint recorded 89 backend passes and two native ClamAV skips. Four Edge workflows passed across the full run and a targeted retry. The permanent rollout is recorded below.

## Phase 08.5 permanent finance rollout

Owner-approved forward migration `20261213_07` applied on PostgreSQL 19. The fresh archive restored independently and its UTC-normalized row fingerprints matched the permanent database under write locks. Application table count is 69, with 920 constraints and 277 indexes. Existing non-reference table row counts were preserved. Seed replay, restricted grants and Alembic consistency passed. Additional finance verification is tracked in the finance test report.

The finance workspace includes a keyboard-operable month grid, deadline editing and recurrence, per-currency subscription projections and savings, and customizable budget warning candidates. Serial verification passed 92 backend tests and four Edge workflows. Two native ClamAV tests remain skipped. The Phase 09 reminder contract is documented and delivery remains a future phase.

## Phase 09 reminders and notifications

Native scheduler, delivery worker, manual reminders, encrypted preferences, source rules, notification centre and universal calendar have workspace implementations. The owner chose to keep permanent PostgreSQL on `20261213_07`. Phase 09 APIs and workers require `20261213_08`. The Phase 09 test report records disposable verification and remaining checks.

Disposable verification recorded 96 backend passes, two native ClamAV skips and four passes in a fresh complete Edge run. Local email and both digest frequencies were exercised with synthetic data. Live readiness remains HTTP 200. The existing upload and OCR gates remain active. The Git checkpoint and permanent Phase 09 activation remain pending.

## Phase 09.5

The owner approved the forward migration to `20261213_08` after previously holding at `20261213_07`. The encrypted Phase 09 backup was restored into a separate PostgreSQL 19 instance and matched permanent row fingerprints under write locks. Existing table counts and seed counts were preserved. The active schema has 69 application tables, 920 constraints and 277 indexes. The runtime and migration roles match existing grants. A permanent synthetic smoke test verified both workers, duplicate-worker rejection, notification delivery, snooze persistence, restart recovery and calendar state. See [performance](REMINDER_PERFORMANCE_REPORT.md) and the [dashboard integration contract](DASHBOARD_INTEGRATION_CONTRACT.md).

## Phase 10 central dashboard

The authenticated overview now composes eight real data widgets, a separate security section, a page palette, encrypted layout preferences, privacy mode and bounded finance and activity views. Dashboard verification uses synthetic fixtures. See the dashboard test report for results. No database migration is required.

The permanent database remains at `20261213_08`. API health and readiness passed against PostgreSQL 19, the existing private storage and the document key registry. The schema still has 69 application tables, 920 constraints and 277 indexes. Phase 10 adds no schema migration. The authenticated permanent Edge smoke passed and the designated synthetic account was suspended afterward. The isolated Edge suite passed four tests. All 99 applicable backend tests passed across the full and targeted runs, with two ClamAV skips and intermittent Windows ACL and PDF subprocess failures in the original run.

The initial dashboard offered a spending trend and accessible totals. Phase 10.5 extends those views and records the final verification below.

## Phase 10.5 advanced dashboard and stability

Implemented daily, monthly and annual spending views, recorded expenditure breakdown, asset category distribution, subscription commitment and payment summaries, upcoming source deadline ranges, reminder priority filtering, an asset categorization score factor and encrypted persistent insight dismissal. The API groups dashboard asset purchase and category data in SQL with a narrower payload. No migration is required.

The verified dashboard includes actual versus expected commitments, spending by category, budget and warranty meters, the expiry radar, combined date and lifecycle filters, an eight-factor organization score and persistent condition-based insight dismissal. The final isolated run passed 99 backend tests with two expected native ClamAV skips. All four Edge workflows passed, including six viewport widths. TypeScript, ESLint, the production build and dependency checks passed. Permanent revision `20261213_08`, restricted runtime grants, readiness HTTP 200, the recovery receipt and both worker locks were verified.

Authenticated warm navigation reached meaningful content in a median of 291 ms across three isolated preview samples. The 3,000-row finance benchmark had a 114.4 ms median. The permanent development-server smoke took 7.45 seconds from the dashboard route to vault content. Preview and native timings reflect different conditions. First-skeleton paint and heavier document, asset and reminder workloads remain unmeasured. See the [performance report](DASHBOARD_PERFORMANCE_REPORT.md).

The owner approved the local Phase 10 and 10.5 dashboard checkpoint. Normal uploads, live OCR and external SMTP remain disabled. The verified dashboard and [integration contract](DASHBOARD_INTEGRATION_CONTRACT.md) are ready for Phase 11 when authorized.

## Phase 11 universal search, analytics and reporting

Implemented owner-scoped universal search, local multilingual query
interpretation, encrypted saved searches, advanced analytics, financial
trends and professional CSV, XLSX and PDF reporting.

Final disposable backend regression: 111 passed, zero failed,
four skipped, 115 collected, in 332.34 seconds.

All 14 discovery and report integrity tests passed.
All seven health tests passed.
TypeScript, ESLint and production build passed.
The isolated discovery browser workflow passed, including six
responsive widths, report downloads and privacy mode.

No database migration is required for Phase 11.
Normal uploads, live OCR and external SMTP remain disabled.
Permanent smoke verification and local Git checkpoint remain pending.

See [Phase 11 test report](PHASE_11_TEST_REPORT.md).

## Phase 12 in progress

The isolated family workflow passes after reference seeding. See the
[test report and activation proposal](PHASE_12_TEST_REPORT.md).
The clean 19 December regression completed with 197 passes, five opt-in skips
and no failures. The sharing browser scenario passed against the isolated build.
Permanent activation and live services remain disabled.

## Phases 13–15 in progress

See [intelligence and release checks](INTELLIGENCE_AND_RELEASE_CHECKS.md).
The new owner-scoped suggestions, local scanner checks and synthetic recovery
drill are partial milestones. Production acceptance remains open.

