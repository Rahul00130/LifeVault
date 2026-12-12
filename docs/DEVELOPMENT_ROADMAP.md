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
