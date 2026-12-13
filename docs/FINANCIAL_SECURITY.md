# Financial security

Finance endpoints require an authenticated session, CSRF for mutations and scoped lookups. Cross-record references use owner-aware foreign keys where available, plus service-level validation. Sensitive descriptive metadata is sealed using the existing owner-bound key provider. Operational dates, monetary amounts, currencies, statuses and foreign keys remain queryable by the database. Protect PostgreSQL access and encrypted backups. Audit events record resource IDs and operation names without financial payloads. Projections and OCR suggestions cannot create a cash posting without explicit action.

Before permanent migration, protect a consistent encrypted backup and restore it into a separate instance. Use the dedicated migration role and the approved forward revision. Keep the runtime URL separate from migration credentials.

Deadline labels, notes, financial record pointers, preferences and edit history use encrypted metadata. Due timestamps, owner IDs, status and the authorized document column remain operational fields. No notification is dispatched by candidate retrieval.
