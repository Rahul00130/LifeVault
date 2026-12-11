# Data retention policy

These are proposed defaults for future implementation. Phase 02 adds the database fields and relationship rules. Administrative erasure, lifecycle jobs and backup rotation require implementation and testing before real data is accepted.

| Data | Proposed lifecycle | Removal and dependencies |
| --- | --- | --- |
| Accounts and profiles | Active lifetime, then a 30-day recovery window where appropriate. | Disable access immediately. Revoke sessions, shares and grants. Delete owned resources or transfer each with explicit new authorization. Remove identity fields after the recovery window and any approved hold. |
| Sessions and local credentials | Active session lifetime. Retain revoked session handles for up to 30 days for replay detection. | Erase refresh digests, factor ciphertext and spent recovery hashes once they are no longer needed. Clear TOTP secret on reset. |
| Verification, reset and invitation records | Short-expiry valid window and up to 7 days after terminal state. | Purge digests and encrypted recipient data. Retain only safe event codes where needed. |
| Documents, versions, tags and favorites | Active lifetime plus 30-day recycle bin. | Soft-deletion filters access immediately. Expire links and remove dependents before deleting storage objects, wrapped keys and versions. Validate normalized ownership and derivative tracking on purge. |
| OCR, redaction and sensitivity jobs | Pending/running state during work, 30 days of terminal operational metadata by default. | Keep accepted protected results according to document lifecycle. Purge rejected or failed extraction, derivatives and temp files earlier where possible. |
| Financial and asset history | User-controlled active lifetime. | Preserve partial-payment provenance and related currency; purge after user authorization with dependency checks. |
| Reminders, notifications and jobs | 30 days of user-visible delivery history, up to 90 days for operational attempts where needed. | Keep deduplication tombstones for the maximum replay window. Retire scheduler jobs and encrypted payloads after use. |
| Sharing and emergency access | Until expiry or revocation. Keep minimal event history for up to 90 days where appropriate. | Disable access at expiration/revocation. Delete expired digests and grants after their corresponding safe audit/history lifecycle. |
| Audit and security events | Baseline 90 days. Hold longer only for a documented incident or approved obligation. | Store codes and pseudonymous identifiers only. Runtime append-only grants prevent edits. Use a restricted maintenance identity for pruning. |
| Backups | 30 days by default, adjusted for the restore objective. | Encrypt, restrict access, and ensure retained copies and key versions remain verifiably recoverable. Expire backup objects and key references together. Reapply approved deletions before restored data is exposed. |

A verified security hold pauses deletion of the minimum relevant data. Review holds and duration periodically. Keep deletion workflow idempotent across PostgreSQL and the private object store. Log operational results without copying the deleted content. If a delete has both storage and DB steps, use durable state and reconcile failures. Avoid unlinking live objects inside an uncommitted SQL transaction.
