# Asset management architecture

The asset workspace runs in the existing modular monolith. The API shares the verified-session and CSRF boundary with the vault. The service owns transactions, owner filters and redacted audit events. PostgreSQL keeps operational dates, bounded indexed queries, exact Decimal values and relationships. Protected details use the existing metadata key provider.

Registration is a reviewable wizard. Manual entry and verified OCR share one transactional write. Existing OCR handoff, ownership and document version are revalidated server-side. Confirmed invoice rows may be selected individually. Registration never initiates recognition. Request UUIDs and owner-derived source-version/row identities serialize repeat submissions.

Assets use optimistic revision checks under row locks. Archiving retains linked documents and lifecycle history. Warranties and service records may be removed from active views without deleting linked vault files. The reference asset categories are read-only to the runtime role. User-defined categories have owner-bound keys and independently encrypted labels.

The library searches up to 300 database-filtered candidates. It decrypts bounded fields only after owner filtering. Exact identifier matches use purpose-separated keyed digests. Possible matches require a matching purchase date, price and model, and may include an invoice match. The user can retain legitimate repeated purchases.

The dedicated warranty, claim, service, maintenance and financial pages use real database responses. Future reminder candidates use deterministic identities. No notifications or downstream financial records are created.
