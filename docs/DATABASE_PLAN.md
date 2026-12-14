# Database plan

Phase 02 implements 63 typed domain/reference models and the APScheduler job store in the dedicated PostgreSQL schema. The initial Alembic revision creates the 64 model and operational tables plus its separate version table. Domain workflows remain planned.

| Module | Relational decisions |
| --- | --- |
| Identity | Unique normalized email, Argon2id-shaped password hashes, unique digests for session/verification/reset tokens, rotation-family IDs and controlled role assignments. |
| Vault and OCR | Owner-qualified folder, category, document, version and tag relationships. Version numbers are unique per document and storage object IDs unique globally. Document bytes stay in the private store. Wrapped keys and protected OCR metadata live in separate tables. Multiple older wrapped keys can be retained while at most one wrap is active. |
| Assets and insurance | Shared system categories, owner-qualified links, multiple warranties/claims/services/renewals, and explicit unknown dates rather than inferred expiry. |
| Finance | Exact decimal amounts, explicit currency, matching currency on linked payment rows, and uniqueness for expense posting keys, linked payments and invoice evidence. The future service must reuse the same posting key and invoice evidence for the same economic event. |
| Reminders and jobs | Typed targets, one occurrence per schedule instant, notification deduplication per occurrence/channel, unique execution keys and one successful execution per job. Lease, retry and idempotency fields support a future dedicated scheduler and workers. External delivery requires provider-side idempotency where available. |
| Family and sharing | Group membership, profile association and explicit permissions are separate. Family participation gives no implicit document access. Link digests are unique; one-time download can atomically reserve usage after authorization. |
| Advanced | Protected redaction derivatives, version checks, encrypted backup metadata and append-only runtime audit collections. Emergency requests require explicit review and an eligibility window. Authorization and calculation of that window belong to future services. |

All domain IDs are UUIDs. APScheduler uses its required string primary key and epoch seconds in its internal table. A composite owner/id key backs sensitive associations and owner/time/id indexes serve cursor pagination. Use server-generated UUIDs, UTC timestamps, lazy-load guards where relationships are mapped and explicit transactions. The application role has table-level data access because it serves multiple owners; per-request authorization is a separate application responsibility. Folder hierarchies reject self-parenting and require a future service check to prevent longer cycles.

See [schema inventory](DATABASE_SCHEMA.md), [ER diagram](DATABASE_ERD.md), [classification](DATA_CLASSIFICATION.md), [retention](DATA_RETENTION_POLICY.md) and [migration guide](MIGRATION_GUIDE.md).
# Phase 06 OCR persistence

Revision `20261212_05` extends `ocr_jobs` with authorization context, language and progress. It uses existing result, correction, background job and execution ledger tables. OCR-dependent records are removed by the existing permanent document purge operation. Text and evidence are encrypted. See [OCR architecture](OCR_ARCHITECTURE.md).



## Phase 06.5 permanent activation

Owner approved forward revision 20261212_05 after a PostgreSQL 19 restore drill. The 66 application tables and one revision table retained their pre-migration row counts. The existing OCR background-job foreign key is validated with cascade semantics. Alembic consistency and the restricted runtime role check passed.


## Phase 07 asset persistence

Revision 20261213_06 creates one owner-defined category table with a same-owner foreign key. It adds version checking, favourites, recent timestamps, keyed identifier indexes and encrypted metadata to existing tables. It extends allowed asset and claim states without rewriting existing rows. The owner previously approved the permanent forward migration after an isolated backup restore.

Revision `20261213_07` adds `budgets` and `insurance_claims`, extends finance records with encrypted metadata and adds cash-ledger provenance constraints. See [finance ledger](FINANCIAL_SOURCE_OF_TRUTH.md).

Permanent revision `20261213_07` adds two application tables. The existing reminders and reminder rules tables support custom financial deadlines. Existing encrypted budget metadata supports user warning percentages. These features require no additional DDL.

Phase 09 revision `20261213_08` extends existing notification tables with encrypted preference settings and a notification archive timestamp. Occurrences, deduplication and delivery attempts reuse existing owner-qualified relationships. The migration is forward compatible with existing rows and does not add tables.

Phase 10 uses the current revision `20261213_08`. A separate `dashboard_layout_v1` notification preference row per owner holds encrypted layout settings. Reminder settings keep their existing namespace and are unaffected.

## Phase 10.5 dashboard insights

Insight dismissal state reuses `notification_preferences.settings_ciphertext` with a distinct owner-bound namespace and deterministic identifier. The layout preference and notification settings retain independent records. No schema migration is required.
