## Current release scope

The dedicated administrator dashboard and separately gated sharing routes are implemented at revision 20261220_12. Production activation remains pending. [See the roadmap comparison and verification results](OPERATIONS_RELEASE.md).

> **Revision 12 update** See [administrator, sharing and release results](OPERATIONS_RELEASE.md) and the [four-migration plan](ACTIVATION_GATE.md). Earlier revision 11 results below are historical. Activation remains on hold.

> **Activation held.** See the [latest regression and trust evidence](RELEASE_RECHECK.md) and [ordered activation and independent-host drill](ACTIVATION_GATE.md).

> **19 December 2026** Phases 13–15 are in acceptance testing. Live activation remains a separate approval. See the [release runbook](RELEASE_ACCEPTANCE.md) and [test report](FINAL_ACCEPTANCE_TESTS.md).

# Development roadmap

| Phase | Planned modules | Depends on | Acceptance |
| --- | --- | --- | --- |
| 01 | Foundation | Windows local tooling | Welcome, live probes, reproducible setup, recorded test results |
| 01.5 | Docker-free foundation | Native Windows tooling and PostgreSQL | Private storage round trip, readiness and least-privilege database checks, persistent scheduler foundation |
| 02 | Database architecture, migrations, reference seeds and repository foundations | Native PostgreSQL, scoped roles and Alembic | Empty upgrade, PostgreSQL constraint and role tests, disposable downgrade and re-upgrade |
| 02.1 | Authentication, user management, email verification, password recovery, two-factor authentication | Phase 02, approved email provider | Session rotation/revocation, CSRF, rate limits, recovery and factor tests |
| 03 | Encrypted document vault and authorized download | Identity, private local or S3-compatible object store, protected key provider | Per-document AES-GCM encryption, ownership tests, tamper rejection and key rotation |
| 04 | OCR, classification, invoice extraction, intelligent search, duplicate detection, document health, sensitive-information detection and redaction | Vault, malware scanning, isolated native parser workers, durable job ledger | Synthetic pipeline fixtures, confidence/review states, permission-scoped search, validated redacted derivatives |
| 05 | Asset and product management, warranties, insurance, vehicle servicing, bills and payments, subscriptions | Identity and vault links | CRUD authorization, money accuracy and expiry/recurrence boundary tests |
| 06 | Automated reminders, email/in-app/browser notifications, calendar and expense analytics | Tracking data, PostgreSQL scheduler and execution ledger, approved email provider | Idempotent scheduling, timezone and calendar correctness, user preferences and verified totals |
| 07 | Family vault, permission-based sharing and emergency access | Vault, RBAC, audit | Tested grant expiry and revocation, isolation and auditable emergency approval |
| 08 | Encrypted backup and recovery, security activity monitoring, admin dashboard | Vault, identity, all operational data | Restore into isolated staging, audit integrity, scope-limited admin and operational checks |

Deliver responsive and accessible interfaces in every phase. Keep these rows planned until their functionality is implemented and independently verified.

## Phase 03

Phase 03 covers email verification, secure sessions, password recovery, TOTP, recovery codes, and account security controls. Refer to [project status](PROJECT_STATUS.md) for the verification checkpoint.

## Phase 04

Phase 04 provides the internal engine. Subsequent phases expose authorized document workflows and implement OCR, uploads, sharing and previews within that boundary.

## Current implementation roadmap

This section reflects the expanded implementation sequence.
Earlier roadmap entries are preserved as planning history.

| Phase | Module | Status |
| --- | --- | --- |
| 01-02.6 | Foundation and native PostgreSQL | Verified |
| 03 | Authentication and account security | Verified |
| 04 | Encryption engine | Verified |
| 05-05.5 | Secure vault and recovery | Implemented; live scanner pending |
| 06-06.5 | OCR and document understanding | Implemented; live OCR gated |
| 07 | Asset and warranty lifecycle | Verified |
| 08-08.5 | Finance, bills and insurance | Verified |
| 09-09.5 | Reminders and notifications | Verified |
| 10-10.5 | Central command centre | Verified |
| 11 | Universal search, analytics and reports | Isolated verification complete |
| 12 | Family vault, secure sharing and emergency access | Sharing browser scenario and isolated regression passed. Release review pending |
| 13 | Advanced intelligent document features | Warranty guidance, metadata review and single-page preview redaction implemented |
| 14 | Security audit, scanner activation and final polish | Portable scanner checked on clean fixtures. Activation pending |
| 15 | Deployment, performance and coordinated recovery | Small synthetic restore drill passed. Deployment pending |

## Phase 12 acceptance requirements

- Family creation and membership management.
- Invitation expiry and explicit acceptance.
- Permission-based document access.
- Owner-controlled sharing and revocation.
- Expiring and usage-limited secure links.
- Auditable access events.
- Emergency access requests and authorized approval.
- Cross-user isolation and concurrency tests.
- Responsive pink-themed interfaces.
- No bypass of existing encryption or scanner controls.

Phase 12 begins after Phase 11 release review.

