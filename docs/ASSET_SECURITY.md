# Asset security

Every operation checks owner ID. Cross-owner relationships are denied before storage. Asset identifiers, names, contact details, notes, custom categories, warranties, service details and claim evidence use purpose-bound AES-GCM through the existing metadata provider. Serial and IMEI comparisons use separate owner-keyed digests. Audit events contain only redacted event codes and record identifiers. Decimal amounts, currency, dates and status remain operational database fields.

Document links refer to existing authorized vault objects. A saved OCR handoff binds the exact document and version. No alternative upload path exists. Live OCR and normal uploads remain gated under the existing controls. The asset API can consume eligible historical confirmed evidence and isolated synthetic review results.

Revision 20261213_06 adds a user category table and encrypted metadata and lookup columns. Permanent deployment requires an independently verified database restore and explicit approval. Backups of PostgreSQL are separate from document-key and encrypted-storage recovery.
