> **Revision 12 update** See [administrator, sharing and release results](OPERATIONS_RELEASE.md) and the [four-migration plan](ACTIVATION_GATE.md). Earlier revision 11 results below are historical. Activation remains on hold.

# Security architecture

## Current foundation

The API permits explicit development origins and the GET method without credentialed CORS. It emits server-generated request IDs, no-store API responses, nosniff, DENY framing and no-referrer. Errors use generic messages and a correlation ID. Structured logs contain operational metadata and omit URLs, payloads, exception messages and secrets. Compose's Nginx adds a restrictive CSP and only binds its public entry point to loopback.

## Security gates for later phases

- Establish trust boundaries around browser, API, worker, relational data and object storage. Enforce resource ownership and explicit roles throughout resource queries and signed download creation. Use parameterized SQL, validated input and context-safe rendering.
- Implement Argon2id credentials, verification, password recovery, TOTP, revocable short-lived access and rotating refresh sessions. Apply CSRF defenses on cookie-authenticated writes, secure cookie settings, rate limiting and brute-force controls.
- Generate unique data encryption keys per document using supported libraries. Encrypt with AES-256-GCM, unique nonces per key and versioned authenticated metadata. Wrap the data keys under separately managed and versioned KMS keys. Plan rotation, restore and key-loss procedures before accepting files.
- Use private object storage with least-privilege identities. Authenticate and authorize all downloads. Quarantine uploads, validate magic bytes and size, and scan for malware before OCR and previews. Run parsers in restricted, resource-limited workers with controlled temporary storage and cleanup.
- Server-side authorization permits workers to decrypt payloads briefly for OCR. Treat workers and search indexes as sensitive trust zones. External processors require explicit informed consent.
- Record searchable security events using redacted metadata. Enforce retention, protect backups with encryption, and exercise tenant isolation and recovery. Terminate production traffic with TLS and review headers and deployment credentials before rollout.

## Native storage and key separation

Use the dedicated Windows-account-owned private directory. The default .lifevault/storage is Git-ignored and separate from the frontend. Use an NTFS ACL limited to the account running LifeVault and authorized administrators. Recheck ACLs for pre-existing or external directories. The adapter requires generated UUIDs and rejects redirected paths and multiply linked objects. OS permissions enforce the local filesystem trust boundary. Future API authorization will bind each object operation to vault membership, roles and resource ownership.

Local storage currently holds synthetic opaque bytes. The planned encryption service will encrypt both documents and sensitive metadata with AES-256-GCM, unique per-document data keys and unique nonces per key. Wrap data keys under a separately managed and versioned master key. Use Windows DPAPI under a dedicated account or an equivalent protected provider, with the protected key material stored separately from objects. A cloud deployment can use managed KMS. Define rotation, recovery and encrypted backup procedures before real documents are accepted.

Native PostgreSQL uses a restricted login and a dedicated database and schema. Keep schema ownership and migrations separate from the application login, with explicit per-table grants. Keep scheduler job-store writes limited to trusted scheduler code and identities. Keep access to event data, credentials, temp files, audit logs and backups scoped to their respective roles.

## Phase 02 schema boundaries

The application role cannot manage database schemas, login roles, migration state or APScheduler serialized state. Reference lookups are read-only and audit, security and share-access events use append-only runtime grants. The runtime role is a shared service identity. Composite ownership keys validate associations, while future API checks must authorize the caller on every lookup. Family membership grants no implicit document access. Future production roles for workers, scheduler and maintenance must remain scoped.

Document/OCR/sensitive metadata stores ciphertext and wrapped-key metadata. Predictable identifiers use keyed indexes only where exact matching is necessary. Structured amounts, dates and currency retain authorized filtering and analytics functionality. See the [field inventory](DATA_CLASSIFICATION.md) and [retention policy](DATA_RETENTION_POLICY.md).

## Phase 02.6 Windows boundary

The runtime dotenv source is .env. Alembic and seed commands use a separate migration settings class and .env.migration. The Windows owner, SYSTEM and Administrators are the only DACL principals on each file. The development launcher removes a migration URL inherited in the parent environment. This keeps the schema-owner credential out of normal API configuration. A compromised same-user process could still read both files, so production should provision separate Windows/service accounts and a secret manager.

Private object storage uses the Windows owner's LocalAppData in the current workspace configuration. It is outside both frontend build and development-serving roots. The previous empty sandbox-owned folder is kept untouched. Filesystem privacy still depends on the operating-system account, and document encryption remains planned.

The installed PostgreSQL configuration is reviewed separately from application authentication. Loopback binding is recommended for a service with no off-machine clients. Back up the actual configuration and confirm the service restart before changing global listener settings. Keep SCRAM authentication intact.

## Phase 03

Phase 03 uses Argon2id password hashes, short-lived access cookies, transactional opaque refresh-token rotation, anti-CSRF and Origin validation, persistent throttling, encrypted TOTP secrets, and single-use recovery codes. See [session security](SESSION_SECURITY.md) and [authentication threat model](AUTHENTICATION_THREAT_MODEL.md).

## Phase 04

Document encryption uses independent document and account keys. The derived owner fingerprints, encrypted metadata, DPAPI registry, and recovery trust boundaries are recorded in the [cryptographic threat model](CRYPTOGRAPHIC_THREAT_MODEL.md).

## Phase 05

Vault responses use no-store. Staging uses distinct owner-private incoming and verified directories. Uploads block on missing scans. The PDF worker uses Windows Job Object bounds.
