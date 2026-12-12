# Data classification

The inventory classifies every Phase 02 column by its sensitivity and records which fields can be queried directly. PostgreSQL contains metadata; protected object bytes live in the private object store.

| Code | Classification | Handling |
| --- | --- | --- |
| P0 | Public application metadata | Seeded labels and codes may appear in the UI. Runtime reads only. |
| I | Internal operational metadata | Restrict to the owning user or authorized operator. Opaque IDs are never credentials. |
| P1 | Personal information | Limit collection and use ownership checks, access auditing and encrypted backups. |
| S | Sensitive personal information | Use application encryption for designated ciphertext fields. Limit deliberately structured financial and safety fields to authorized analytics and operations. |
| K | Secret or cryptographic material | Store digests, password hashes, encrypted credentials, wrapped keys or public-to-the-cipher parameters. Keep plaintext keys and tokens outside PostgreSQL. |

## Sensitive fields and query trade-offs

| Fields | Purpose | Encryption and lookup | Filtering and protection | Retention |
| --- | --- | --- | --- | --- |
| Document filenames/titles, folder/tag names, protected OCR text and extraction/corrections, redaction instructions, health evidence and finding details | Authorized display, processing, review and derivative provenance | Authenticated encryption with contextual binding. No plaintext full-text index. | Decrypt only in an authorized application or isolated worker. Search inside the authorized result set, with a bounded workload. No plaintext sorting in SQL. | Follow the document or job lifecycle. Purge rejected derivatives and sensitive processing artifacts promptly. |
| Profile, family names/invitation recipients, device labels, assets, policy/serial numbers, merchants, claims, service descriptions, expense descriptions, reminder labels and notification payloads | Display named records and support action on personal assets and vault records | Encrypt designated ciphertext fields. No plain exact-match or range query. | Scope decryptions and metadata reads by ownership or explicit grant. Authenticated ciphertext binds each field to its record and purpose in the future encryption layer. | Remove expired invitations and data no longer needed by the owner. Apply related workflow retention. |
| Normalized email and display name | Account lookup, verification and UI identity | Normalized email remains plaintext personal information for unique exact match. Display name is personal data for rendering. | Require ownership and use encrypted backups. A future keyed lookup plus ciphertext would reduce at-rest exposure. An unsalted email hash is unsuitable. No range/sort requirement. | Retain while the account is usable. Remove after account purge and any applicable hold. |
| Content, label and external lookup digests | Exact-match duplicate and idempotency detection | Use purpose-separated, owner-scoped HMAC with a protected key. No raw hash of predictable inputs. | Same-owner equality only. Rotation will require a reviewed backfill and temporary dual lookup. These digests leak matching within their allowed comparison scope. | Remove with source rows and retire old keys after reindex. |
| Token/code digests and password hashes | Revocation, verification and credential validation | Hash passwords and share passwords with Argon2id. Digest strong random tokens and recovery codes using purpose-separated keyed verification. | Exact match on digest only. No range/sort. Use constant-time application checks and never include in logs. | Purge after expiry, use or revocation plus short security investigation window. |
| TOTP ciphertext, key references, nonces and wrapped data keys | Verify MFA or decrypt specific protected versions | TOTP encrypted. Data keys stored only wrapped. References and nonces can identify crypto formats and are not plaintext keys. | Nonces are 12 bytes for the version payload. A unique data key per version and strict nonce management per key are future crypto-service responsibilities. One live wrapped key per version and retained retired wraps during rotation. | Destroy obsolete wraps after rotation and backup recovery checks. Remove the MFA secret on factor reset. |
| Money, currency and business dates | Exact financial tracking, scheduling and range analytics | Amounts and scheduling dates remain structured for SQL SUM/ranges. Description and vendor identifiers use ciphertext. | Enforce currency-aware input, scoped queries and backup encryption. Financial values still reveal magnitude and timing. Restrict them from logs, public indexes and cross-owner reports. | Keep while the user wants the transaction history and for the matching backup lifecycle. |
| Confidence, finding counts and types | Review prioritization and safety reports | Numeric/type codes are structured; evidence and detection context use ciphertext. | Limit these fields to authorized reviewers. Numeric confidence may be filtered without exposing source text. | Remove with source or review lifecycle. |
| APScheduler serialized job state | Restore trusted job definitions | Sensitive job state stays in a separate migrator-owned table. Use opaque job IDs and handlers. | Scheduler identity only when provisioned. Never deserialize untrusted job data. No external content allowed. | Remove completed schedule definitions and expired schedules according to job policy. |

Ciphertext columns hold opaque bytes at this stage. The schema cannot authenticate ciphertext or prove how a digest was generated. Those gates belong in the future application services. Audit and security events use bounded codes and identifiers and lack free-text payloads.

## Field inventory

Names below include inherited primary keys and timestamps. See the [retention policy](DATA_RETENTION_POLICY.md) for purge and backup handling.

### Identity

| Table | P0 | I | P1 | S | K |
| --- | --- | --- | --- | --- | --- |
| `users` | ? | `status`, `email_verified_at`, `updated_at`, `last_login_at`, `deleted_at`, `id`, `created_at` | `email_normalized` | ? | `password_hash` |
| `user_profiles` | ? | `profile_image_version_id`, `theme`, `notification_enabled`, `id`, `created_at` | `display_name`, `language`, `timezone`, `preferred_currency`, `owner_id` | ? | ? |
| `user_sessions` | ? | `token_family_id`, `expires_at`, `last_activity_at`, `revoked_at`, `revocation_reason`, `id`, `created_at` | `user_id` | `device_label_ciphertext` | `token_digest` |
| `email_verification_tokens` | ? | `expires_at`, `consumed_at`, `revoked_at`, `id`, `created_at` | `user_id` | ? | `token_digest` |
| `password_reset_tokens` | ? | `expires_at`, `consumed_at`, `revoked_at`, `id`, `created_at` | `user_id` | ? | `token_digest` |
| `user_security_settings` | ? | `totp_enabled`, `security_alerts_enabled`, `require_sensitive_reauth`, `id`, `created_at` | `user_id` | ? | `totp_ciphertext`, `totp_key_ref` |
| `recovery_codes` | ? | `consumed_at`, `revoked_at`, `id`, `created_at` | `user_id` | ? | `code_digest` |
| `roles` | `code`, `label` | `id`, `created_at` | ? | ? | ? |
| `user_roles` | ? | `role_id`, `revoked_at`, `id`, `created_at` | `user_id`, `granted_by_id` | ? | ? |

### Family vault

| Table | P0 | I | P1 | S | K |
| --- | --- | --- | --- | --- | --- |
| `family_groups` | ? | `archived_at`, `id`, `created_at` | `owner_id` | `name_ciphertext` | ? |
| `family_members` | ? | `family_group_id`, `member_role`, `joined_at`, `revoked_at`, `id`, `created_at` | `user_id` | ? | ? |
| `family_invitations` | ? | `family_group_id`, `expires_at`, `accepted_at`, `revoked_at`, `id`, `created_at` | `owner_id` | `invitee_ciphertext` | `token_digest` |
| `family_profiles` | ? | `family_group_id`, `consent_recorded_at`, `archived_at`, `id`, `created_at` | `linked_user_id`, `owner_id` | `display_name_ciphertext` | ? |
| `family_permissions` | ? | `family_group_id`, `profile_id`, `scope`, `expires_at`, `revoked_at`, `id`, `created_at` | `grantee_user_id`, `owner_id` | ? | ? |

### Documents and OCR

| Table | P0 | I | P1 | S | K |
| --- | --- | --- | --- | --- | --- |
| `categories` | `code`, `label` | `id`, `created_at` | ? | ? | ? |
| `folders` | ? | `parent_id`, `deleted_at`, `id`, `created_at` | `owner_id` | `name_ciphertext` | ? |
| `documents` | ? | `folder_id`, `category_id`, `family_profile_id`, `status`, `expires_on`, `deleted_at`, `updated_at`, `id`, `created_at` | `owner_id` | `title_ciphertext` | ? |
| `document_versions` | ? | `document_id`, `version_number`, `storage_object_id`, `mime_type`, `size_bytes`, `uploaded_at`, `derivative_of_id`, `id`, `created_at` | `owner_id` | `original_filename_ciphertext` | `content_lookup_digest`, `encryption_nonce` |
| `document_version_keys` | ? | `version_id`, `algorithm`, `format_version`, `retired_at`, `id`, `created_at` | `owner_id` | ? | `wrapped_data_key`, `key_provider_ref`, `key_version` |
| `tags` | ? | `id`, `created_at` | `owner_id` | `name_ciphertext` | `label_lookup_digest` |
| `document_tags` | ? | `document_id`, `tag_id`, `id`, `created_at` | `owner_id` | ? | ? |
| `document_favorites` | ? | `document_id`, `id`, `created_at` | `owner_id` | ? | ? |
| `ocr_jobs` | ? | `version_id`, `status`, `attempts`, `max_attempts`, `queued_at`, `started_at`, `completed_at`, `retry_at`, `error_code`, `engine_code`, `processing_version`, `id`, `created_at` | `owner_id` | ? | ? |
| `ocr_results` | ? | `job_id`, `extraction_schema_version`, `review_status`, `verified_at`, `id`, `created_at` | `owner_id` | `extracted_text_ciphertext`, `structured_data_ciphertext`, `confidence` | ? |
| `ocr_corrections` | ? | `result_id`, `id`, `created_at` | `editor_id`, `owner_id` | `revised_data_ciphertext` | ? |

### Assets and insurance

| Table | P0 | I | P1 | S | K |
| --- | --- | --- | --- | --- | --- |
| `asset_categories` | `code`, `label` | `id`, `created_at` | ? | ? | ? |
| `assets` | ? | `category_id`, `currency`, `status`, `replacement_asset_id`, `deleted_at`, `id`, `created_at` | `purchased_on`, `disposed_on`, `owner_id` | `name_ciphertext`, `manufacturer_ciphertext`, `model_ciphertext`, `serial_ciphertext`, `merchant_ciphertext`, `purchase_price` | ? |
| `asset_documents` | ? | `asset_id`, `document_id`, `kind`, `id`, `created_at` | `owner_id` | ? | ? |
| `warranties` | ? | `asset_id`, `warranty_document_id`, `starts_on`, `expires_on`, `verification_status`, `deleted_at`, `id`, `created_at` | `owner_id` | `provider_ciphertext` | ? |
| `warranty_claims` | ? | `warranty_id`, `status`, `submitted_at`, `closed_at`, `id`, `created_at` | `owner_id` | `claim_reference_ciphertext`, `outcomes_ciphertext` | ? |
| `service_records` | ? | `asset_id`, `document_id`, `currency`, `id`, `created_at` | `serviced_on`, `owner_id` | `provider_ciphertext`, `description_ciphertext`, `expense_amount` | ? |
| `maintenance_schedules` | ? | `asset_id`, `next_due_at`, `recurrence_rule`, `active`, `id`, `created_at` | `timezone`, `owner_id` | `label_ciphertext` | ? |
| `insurance_types` | `code`, `label` | `id`, `created_at` | ? | ? | ? |
| `insurance_policies` | ? | `type_id`, `currency`, `starts_on`, `expires_on`, `status`, `deleted_at`, `id`, `created_at` | `renewal_on`, `owner_id` | `provider_ciphertext`, `policy_number_ciphertext`, `holder_ciphertext`, `coverage_ciphertext`, `premium` | ? |
| `insurance_documents` | ? | `policy_id`, `document_id`, `kind`, `id`, `created_at` | `owner_id` | ? | ? |
| `insurance_renewals` | ? | `policy_id`, `period_starts_on`, `period_ends_on`, `renewed_at`, `currency`, `status`, `id`, `created_at` | `owner_id` | `premium` | ? |

### Financial tracking

| Table | P0 | I | P1 | S | K |
| --- | --- | --- | --- | --- | --- |
| `bill_categories` | `code`, `label` | `id`, `created_at` | ? | ? | ? |
| `bills` | ? | `category_id`, `invoice_document_id`, `currency`, `status`, `recurrence_rule`, `recurrence_timezone`, `deleted_at`, `id`, `created_at` | `due_on`, `owner_id` | `title_ciphertext`, `vendor_ciphertext`, `amount` | `external_lookup_digest` |
| `bill_payments` | ? | `bill_id`, `receipt_document_id`, `currency`, `status`, `idempotency_key`, `id`, `created_at` | `paid_at`, `owner_id` | `amount` | ? |
| `subscriptions` | ? | `currency`, `recurrence_rule`, `status`, `cancelled_at`, `deleted_at`, `id`, `created_at` | `renewal_on`, `timezone`, `owner_id` | `name_ciphertext`, `vendor_ciphertext`, `amount` | ? |
| `subscription_payments` | ? | `subscription_id`, `invoice_document_id`, `currency`, `status`, `occurrence_on`, `idempotency_key`, `id`, `created_at` | `paid_at`, `owner_id` | `amount` | ? |
| `expense_categories` | `code`, `label` | `id`, `created_at` | ? | ? | ? |
| `expenses` | ? | `category_id`, `invoice_document_id`, `bill_payment_id`, `subscription_payment_id`, `currency`, `posting_key`, `deleted_at`, `id`, `created_at` | `occurred_on`, `owner_id` | `description_ciphertext`, `amount` | ? |

### Reminders and execution

| Table | P0 | I | P1 | S | K |
| --- | --- | --- | --- | --- | --- |
| `reminders` | ? | `status`, `document_id`, `warranty_id`, `policy_id`, `bill_id`, `subscription_id`, `maintenance_id`, `cancelled_at`, `id`, `created_at` | `owner_id` | `label_ciphertext` | ? |
| `reminder_rules` | ? | `reminder_id`, `recurrence_rule`, `anchor_at`, `lead_minutes`, `enabled`, `id`, `created_at` | `timezone`, `owner_id` | ? | ? |
| `reminder_occurrences` | ? | `rule_id`, `scheduled_at`, `available_at`, `status`, `snoozed_until`, `dismissed_at`, `completed_at`, `id`, `created_at` | `owner_id` | ? | ? |
| `notification_channels` | `code`, `label` | `id`, `created_at` | ? | ? | ? |
| `notifications` | ? | `occurrence_id`, `channel_id`, `notification_type`, `read_at`, `delivered_at`, `dedupe_key`, `id`, `created_at` | `owner_id` | `payload_ciphertext` | ? |
| `notification_preferences` | ? | `channel_id`, `notification_type`, `enabled`, `id`, `created_at` | `owner_id` | ? | ? |
| `notification_delivery_attempts` | ? | `notification_id`, `attempt_number`, `status`, `available_at`, `attempted_at`, `failure_code`, `provider_idempotency_key`, `id`, `created_at` | `owner_id` | ? | ? |
| `background_jobs` | ? | `occurrence_id`, `ocr_job_id`, `kind`, `status`, `idempotency_key`, `due_at`, `attempt_count`, `max_attempts`, `lease_until`, `claim_token`, `last_failure_code`, `id`, `created_at` | `owner_id` | ? | ? |
| `job_execution_ledger` | ? | `job_id`, `execution_key`, `attempt_number`, `status`, `started_at`, `ended_at`, `failure_code`, `id`, `created_at` | `owner_id` | ? | ? |
| `scheduler_jobs` | ? | `id`, `next_run_time` | ? | `job_state` | ? |

### Secure sharing

| Table | P0 | I | P1 | S | K |
| --- | --- | --- | --- | --- | --- |
| `shared_links` | ? | `document_id`, `permission`, `expires_at`, `max_access_count`, `access_count`, `last_access_at`, `revoked_at`, `id`, `created_at` | `owner_id` | ? | `token_digest`, `access_password_hash` |
| `document_access_grants` | ? | `document_id`, `permission`, `expires_at`, `revoked_at`, `id`, `created_at` | `recipient_id`, `owner_id` | ? | ? |
| `share_access_events` | ? | `shared_link_id`, `grant_id`, `action`, `outcome`, `id`, `created_at` | `actor_id`, `owner_id` | ? | ? |

### Advanced operations

| Table | P0 | I | P1 | S | K |
| --- | --- | --- | --- | --- | --- |
| `document_health_checks` | ? | `version_id`, `check_kind`, `status`, `checked_at`, `id`, `created_at` | `owner_id` | `evidence_ciphertext` | ? |
| `sensitive_information_detections` | ? | `version_id`, `detection_version`, `review_status`, `id`, `created_at` | `owner_id` | `finding_type`, `count`, `confidence`, `findings_ciphertext` | ? |
| `document_redaction_jobs` | ? | `source_version_id`, `result_version_id`, `status`, `completed_at`, `failure_code`, `id`, `created_at` | `owner_id` | `instructions_ciphertext` | ? |
| `emergency_access_grants` | ? | `document_id`, `permission`, `wait_seconds`, `authorized_at`, `expires_at`, `revoked_at`, `id`, `created_at` | `grantee_id`, `owner_id` | ? | ? |
| `emergency_access_requests` | ? | `grant_id`, `status`, `eligible_at`, `expires_at`, `reviewed_at`, `revoked_at`, `id`, `created_at` | `requester_id`, `reviewed_by_id`, `owner_id` | ? | ? |
| `backup_metadata` | ? | `storage_object_id`, `format_version`, `bytes_total`, `algorithm`, `expires_at`, `verified_at`, `deleted_at`, `id`, `created_at` | `owner_id` | ? | `key_provider_ref`, `key_version` |
| `security_events` | ? | `event_code`, `outcome`, `severity`, `request_id`, `id`, `created_at` | `subject_id` | ? | ? |
| `audit_logs` | ? | `resource_id`, `resource_kind`, `event_code`, `outcome`, `request_id`, `id`, `created_at` | `actor_id`, `subject_id` | ? | ? |


## Phase 03

Treat password hashes, token digests, TOTP ciphertext, recovery code digests, and protected auth environment keys as restricted. Security activity metadata is private to its account. Email-capture files contain live single-use links and must stay in the private user profile.

## Phase 04

Original filenames and sensitive metadata are restricted encrypted bytes. Owner-scoped lookup fingerprints remain restricted because equality is visible within an owner. Plaintext size, MIME type, expiry dates, ownership IDs and timestamps remain operational.

## Phase 05

Vault descriptions, issuers, titles, file names, folder and tag names, and version notes are encrypted. Category and folder references, upload time, document date, expiry, scanner state and size are operational fields.
