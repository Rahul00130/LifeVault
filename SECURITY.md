# Security policy

Use synthetic data in development. The application exposes operational probes and account management. Native local object storage is private to the application account and supports synthetic objects. Keep the PostgreSQL runtime URL in the ignored .env and the migration URL in the independently ignored .env.migration. Document encryption and permission checks operate inside the private service boundary. Public document workflows are planned.

Report vulnerabilities privately to the project maintainers through your approved internal channel. Include the affected revision, impact and a minimal synthetic description. Keep credentials, private documents and identifying information out of reports and public issues.

Keep real secrets in ignored local configuration or a managed secret store. Use separate credentials per environment. Revoke and rotate any exposed credential and coordinate history cleanup with maintainers. Design details and release gates live in [Security architecture](docs/SECURITY_ARCHITECTURE.md).

## Local Windows secrets

Use the workspace owner account for setup and startup. Both secret files use protected DACLs granting access only to that account, SYSTEM, and Administrators. Run the existing credential helper for rotations so that the replacements are protected and verified. The assistant's restricted Windows sandbox cannot read the hardened files. Use the Windows owner session for database commands.

Development launchers remove an inherited MIGRATION_DATABASE_URL before starting the API. Alembic and reference seeding load the separate file. The local Windows owner can still read both files. A deployed service should use its own OS identity and receive only the runtime secret.

Keep PostgreSQL on loopback for an installation used exclusively on the development machine. Review other clients and obtain authorization before editing global configuration or restarting the service.

## Phase 03

Phase 03 introduces independently keyed account credentials and TOTP protection. Keep `.env.auth`, `.env`, and `.env.migration` private and Git-ignored. Follow the [authentication threat model](docs/AUTHENTICATION_THREAT_MODEL.md) when changing session, mail, or account flows.

## Phase 04

Document keys use a separate current-user DPAPI registry. The server-side document trust boundary includes the owner and API process. Verify portable backups and keep actual documents out of development. See [Cryptographic threat model](docs/CRYPTOGRAPHIC_THREAT_MODEL.md).

## Phase 05

Phase 05 public-facing vault routes require account ownership and a current session. New live uploads default to disabled until a key recovery drill and local scanner configuration are complete. Treat decrypted previews and downloads as private files.

## Phase 05.5

Phase 05.5 binds activation to the current DPAPI key registry after an authenticated portable restore and synthetic key tests. A same-volume drill can verify recovery. Independent backup coverage requires offline storage on separate media. Scans with stale or missing signatures fail closed.

Phase 05.5 verified local key recovery and recorded the DPAPI receipt. Normal uploads remain disabled pending configured and verified native malware scanning. The local recovery drill used an encrypted same-drive copy, so independent offline backup coverage remains outstanding.
# OCR security

OCR requires an authenticated session, an owned encrypted version and eligible scanner provenance. Recognized contents and corrections use authenticated metadata encryption. The existing live upload activation requirements apply. See [OCR security](docs/OCR_SECURITY.md).



## Phase 06.5 OCR rollout

Production document recognition stays gated while Authenticode trust and native malware scanning remain unresolved. The Windows owner-only DPAPI database archive was restored into an isolated PostgreSQL 19 environment before the approved permanent migration. Independent offline key and encrypted file storage recovery remain pending. [OCR security](docs/OCR_SECURITY.md)


## Phase 07 asset data

The workspace enforces same-owner database relationships and verified sessions. Sensitive asset information uses the existing authenticated metadata encryption. Identifier matching uses scoped keyed digests, and document access stays in the vault. The protected permanent database backup was verified by a disposable restore before the approved upgrade. [Asset security](docs/ASSET_SECURITY.md)

Financial descriptions and references use the existing owner-bound encryption boundary. Operational amounts, dates and relationships remain queryable in PostgreSQL. CSV exports contain private data. See [financial security](docs/FINANCIAL_SECURITY.md).

Deadline descriptions and budget warning settings use owner-scoped encrypted metadata. The permanent finance rollout used a fresh DPAPI backup, restored row comparison and write-blocking database locks. Existing upload and live OCR gates require the separate native scanner and publisher trust prerequisites.

Reminder titles, notes, settings and notification payloads use the existing owner-bound encryption boundary. The delivery queue retains sanitized statuses and does not automatically repeat ambiguous external submissions. Desktop and external email notifications use generic previews. See [Notification security](docs/NOTIFICATION_SECURITY.md).

Dashboard APIs use owner scope, no-store responses and CSRF-protected encrypted layout writes. Visual privacy is a presentation control. Scanner and publisher-trust gates continue to control document uploads and live OCR.

Insight dismissals use an independent encrypted owner preference and cannot hide account security warnings. Browser performance instrumentation strips query strings and reports only approved endpoint paths and durations.

Organization facts and dashboard commitments use the verified owner scope. The insight state stores condition identifiers under the existing encrypted preference key. Source descriptions and private data remain out of browser timing logs.
