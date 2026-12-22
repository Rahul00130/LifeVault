> **Revision 12 update** See [administrator, sharing and release results](OPERATIONS_RELEASE.md) and the [four-migration plan](ACTIVATION_GATE.md). Earlier revision 11 results below are historical. Activation remains on hold.

# Database schema

Revision `20261211_01` creates **64 tables** in the `lifevault` schema. The separate `alembic_version` table tracks the applied revision.
UUID and creation time come from PostgreSQL defaults. Timestamptz values are stored as instants and connections use UTC.
All financial amount columns use `NUMERIC(19,4)`; the APScheduler internal time float is a Unix UTC timestamp.
RESTRICT preserves dependent records until an authorized purge explicitly handles them. CASCADE is limited to dependent metadata. SET NULL detaches permitted historical identities.
The constraints below define stored shape and ownership relationships. Business state transitions, authorization and cryptographic validation are owned by later services.

See [ER diagram](DATABASE_ERD.md), [field classification](DATA_CLASSIFICATION.md) and [migration guide](MIGRATION_GUIDE.md).

## Identity

### `users`

| Column | PostgreSQL type | Null | Default |
| --- | --- | --- | --- |
| `email_normalized` | `VARCHAR(320)` | no | ? |
| `password_hash` | `VARCHAR(160)` | no | ? |
| `status` | `VARCHAR(48)` | no | `pending` |
| `email_verified_at` | `TIMESTAMP WITH TIME ZONE` | yes | ? |
| `updated_at` | `TIMESTAMP WITH TIME ZONE` | no | `now()` |
| `last_login_at` | `TIMESTAMP WITH TIME ZONE` | yes | ? |
| `deleted_at` | `TIMESTAMP WITH TIME ZONE` | yes | ? |
| `id` | `UUID` | no | `gen_random_uuid()` |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | no | `now()` |

Constraints and indexes

- `ck_users_argon2id` - CHECK `password_hash LIKE '$argon2id$%'`.
- `ck_users_deleted_state` - CHECK `(status = 'deleted') = (deleted_at IS NOT NULL)`.
- `ck_users_email_normalized` - CHECK `email_normalized = lower(btrim(email_normalized)) AND position('@' in email_normalized) > 1`.
- `ck_users_status` - CHECK `status IN ('pending', 'active', 'suspended', 'deleted')`.
- `pk_users` - Primary key on `id`.
- `uq_users_email_normalized` - Unique on `email_normalized`.

### `user_profiles`

| Column | PostgreSQL type | Null | Default |
| --- | --- | --- | --- |
| `display_name` | `VARCHAR(160)` | no | ? |
| `profile_image_version_id` | `UUID` | yes | ? |
| `language` | `VARCHAR(35)` | no | `en` |
| `timezone` | `VARCHAR(64)` | no | `UTC` |
| `theme` | `VARCHAR(48)` | no | `system` |
| `preferred_currency` | `VARCHAR(3)` | no | ? |
| `notification_enabled` | `BOOLEAN` | no | `true` |
| `owner_id` | `UUID` | no | ? |
| `id` | `UUID` | no | `gen_random_uuid()` |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | no | `now()` |

Constraints and indexes

- `ck_user_profiles_preferred_currency_code` - CHECK `preferred_currency ~ '^[A-Z]{3}$'`.
- `ck_user_profiles_theme` - CHECK `theme IN ('system', 'light', 'dark')`.
- `fk_user_profiles_owner_id_profile_image_version_id_document_versions` - owner_id, profile_image_version_id references document_versions.owner_id, document_versions.id. ON DELETE RESTRICT.
- `fk_user_profiles_owner_id_users` - owner_id references users.id. ON DELETE RESTRICT.
- `pk_user_profiles` - Primary key on `id`.
- `uq_user_profiles_owner_id` - Unique on `owner_id`.
- `uq_user_profiles_owner_id_id` - Unique on `owner_id, id`.
- `ix_user_profiles_owner_page` - Index on `owner_id, created_at, id`.

### `user_sessions`

| Column | PostgreSQL type | Null | Default |
| --- | --- | --- | --- |
| `user_id` | `UUID` | no | ? |
| `token_digest` | `BYTEA` | no | ? |
| `token_family_id` | `UUID` | no | ? |
| `device_label_ciphertext` | `BYTEA` | yes | ? |
| `expires_at` | `TIMESTAMP WITH TIME ZONE` | no | ? |
| `last_activity_at` | `TIMESTAMP WITH TIME ZONE` | no | `now()` |
| `revoked_at` | `TIMESTAMP WITH TIME ZONE` | yes | ? |
| `revocation_reason` | `VARCHAR(48)` | yes | ? |
| `id` | `UUID` | no | `gen_random_uuid()` |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | no | `now()` |

Constraints and indexes

- `ck_user_sessions_expires_order` - CHECK `expires_at > created_at`.
- `ck_user_sessions_last_activity_at_order` - CHECK `last_activity_at >= created_at`.
- `ck_user_sessions_revoked_at_order` - CHECK `revoked_at >= created_at`.
- `ck_user_sessions_revoked_at_pair` - CHECK `(revoked_at IS NULL) = (revocation_reason IS NULL)`.
- `ck_user_sessions_token_digest_length` - CHECK `octet_length(token_digest) = 32`.
- `fk_user_sessions_user_id_users` - user_id references users.id. ON DELETE CASCADE.
- `pk_user_sessions` - Primary key on `id`.
- `uq_user_sessions_token_digest` - Unique on `token_digest`.
- `ix_user_sessions_family` - Index on `user_id, token_family_id`.
- `ix_user_sessions_live_expiration` - Index on `expires_at` where `revoked_at IS NULL`.

### `email_verification_tokens`

| Column | PostgreSQL type | Null | Default |
| --- | --- | --- | --- |
| `user_id` | `UUID` | no | ? |
| `token_digest` | `BYTEA` | no | ? |
| `expires_at` | `TIMESTAMP WITH TIME ZONE` | no | ? |
| `consumed_at` | `TIMESTAMP WITH TIME ZONE` | yes | ? |
| `revoked_at` | `TIMESTAMP WITH TIME ZONE` | yes | ? |
| `id` | `UUID` | no | `gen_random_uuid()` |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | no | `now()` |

Constraints and indexes

- `ck_email_verification_tokens_consumed_at_order` - CHECK `consumed_at >= created_at`.
- `ck_email_verification_tokens_expiry` - CHECK `expires_at > created_at`.
- `ck_email_verification_tokens_revoked_at_order` - CHECK `revoked_at >= created_at`.
- `ck_email_verification_tokens_token_digest_length` - CHECK `octet_length(token_digest) = 32`.
- `fk_email_verification_tokens_user_id_users` - user_id references users.id. ON DELETE CASCADE.
- `pk_email_verification_tokens` - Primary key on `id`.
- `uq_email_verification_tokens_token_digest` - Unique on `token_digest`.
- `ix_email_verification_tokens_user_expiry` - Index on `user_id, expires_at`.

### `password_reset_tokens`

| Column | PostgreSQL type | Null | Default |
| --- | --- | --- | --- |
| `user_id` | `UUID` | no | ? |
| `token_digest` | `BYTEA` | no | ? |
| `expires_at` | `TIMESTAMP WITH TIME ZONE` | no | ? |
| `consumed_at` | `TIMESTAMP WITH TIME ZONE` | yes | ? |
| `revoked_at` | `TIMESTAMP WITH TIME ZONE` | yes | ? |
| `id` | `UUID` | no | `gen_random_uuid()` |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | no | `now()` |

Constraints and indexes

- `ck_password_reset_tokens_consumed_at_order` - CHECK `consumed_at >= created_at`.
- `ck_password_reset_tokens_expiry` - CHECK `expires_at > created_at`.
- `ck_password_reset_tokens_revoked_at_order` - CHECK `revoked_at >= created_at`.
- `ck_password_reset_tokens_token_digest_length` - CHECK `octet_length(token_digest) = 32`.
- `fk_password_reset_tokens_user_id_users` - user_id references users.id. ON DELETE CASCADE.
- `pk_password_reset_tokens` - Primary key on `id`.
- `uq_password_reset_tokens_token_digest` - Unique on `token_digest`.
- `ix_password_reset_tokens_user_expiry` - Index on `user_id, expires_at`.

### `user_security_settings`

| Column | PostgreSQL type | Null | Default |
| --- | --- | --- | --- |
| `user_id` | `UUID` | no | ? |
| `totp_enabled` | `BOOLEAN` | no | `false` |
| `totp_ciphertext` | `BYTEA` | yes | ? |
| `totp_key_ref` | `VARCHAR(160)` | yes | ? |
| `security_alerts_enabled` | `BOOLEAN` | no | `true` |
| `require_sensitive_reauth` | `BOOLEAN` | no | `true` |
| `id` | `UUID` | no | `gen_random_uuid()` |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | no | `now()` |

Constraints and indexes

- `ck_user_security_settings_totp_ciphertext_pair` - CHECK `(totp_ciphertext IS NULL) = (totp_key_ref IS NULL)`.
- `ck_user_security_settings_totp_enabled` - CHECK `NOT totp_enabled OR totp_ciphertext IS NOT NULL`.
- `fk_user_security_settings_user_id_users` - user_id references users.id. ON DELETE CASCADE.
- `pk_user_security_settings` - Primary key on `id`.
- `uq_user_security_settings_user_id` - Unique on `user_id`.

### `recovery_codes`

| Column | PostgreSQL type | Null | Default |
| --- | --- | --- | --- |
| `user_id` | `UUID` | no | ? |
| `code_digest` | `BYTEA` | no | ? |
| `consumed_at` | `TIMESTAMP WITH TIME ZONE` | yes | ? |
| `revoked_at` | `TIMESTAMP WITH TIME ZONE` | yes | ? |
| `id` | `UUID` | no | `gen_random_uuid()` |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | no | `now()` |

Constraints and indexes

- `ck_recovery_codes_code_digest_length` - CHECK `octet_length(code_digest) = 32`.
- `ck_recovery_codes_consumed_at_order` - CHECK `consumed_at >= created_at`.
- `ck_recovery_codes_revoked_at_order` - CHECK `revoked_at >= created_at`.
- `fk_recovery_codes_user_id_users` - user_id references users.id. ON DELETE CASCADE.
- `pk_recovery_codes` - Primary key on `id`.
- `uq_recovery_codes_user_id_code_digest` - Unique on `user_id, code_digest`.

### `roles`

| Column | PostgreSQL type | Null | Default |
| --- | --- | --- | --- |
| `code` | `VARCHAR(48)` | no | ? |
| `label` | `VARCHAR(120)` | no | ? |
| `id` | `UUID` | no | `gen_random_uuid()` |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | no | `now()` |

Constraints and indexes

- `pk_roles` - Primary key on `id`.
- `uq_roles_code` - Unique on `code`.

### `user_roles`

| Column | PostgreSQL type | Null | Default |
| --- | --- | --- | --- |
| `user_id` | `UUID` | no | ? |
| `role_id` | `UUID` | no | ? |
| `granted_by_id` | `UUID` | yes | ? |
| `revoked_at` | `TIMESTAMP WITH TIME ZONE` | yes | ? |
| `id` | `UUID` | no | `gen_random_uuid()` |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | no | `now()` |

Constraints and indexes

- `fk_user_roles_granted_by_id_users` - granted_by_id references users.id. ON DELETE SET NULL.
- `fk_user_roles_role_id_roles` - role_id references roles.id. ON DELETE RESTRICT.
- `fk_user_roles_user_id_users` - user_id references users.id. ON DELETE CASCADE.
- `pk_user_roles` - Primary key on `id`.
- `uq_user_roles_active` - Unique index on `user_id, role_id` where `revoked_at IS NULL`.

## Family vault

### `family_groups`

| Column | PostgreSQL type | Null | Default |
| --- | --- | --- | --- |
| `name_ciphertext` | `BYTEA` | no | ? |
| `archived_at` | `TIMESTAMP WITH TIME ZONE` | yes | ? |
| `owner_id` | `UUID` | no | ? |
| `id` | `UUID` | no | `gen_random_uuid()` |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | no | `now()` |

Constraints and indexes

- `fk_family_groups_owner_id_users` - owner_id references users.id. ON DELETE RESTRICT.
- `pk_family_groups` - Primary key on `id`.
- `uq_family_groups_owner_id_id` - Unique on `owner_id, id`.
- `ix_family_groups_owner_page` - Index on `owner_id, created_at, id`.

### `family_members`

| Column | PostgreSQL type | Null | Default |
| --- | --- | --- | --- |
| `family_group_id` | `UUID` | no | ? |
| `user_id` | `UUID` | no | ? |
| `member_role` | `VARCHAR(48)` | no | `member` |
| `joined_at` | `TIMESTAMP WITH TIME ZONE` | no | `now()` |
| `revoked_at` | `TIMESTAMP WITH TIME ZONE` | yes | ? |
| `id` | `UUID` | no | `gen_random_uuid()` |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | no | `now()` |

Constraints and indexes

- `ck_family_members_member_role` - CHECK `member_role IN ('manager', 'member')`.
- `fk_family_members_family_group_id_family_groups` - family_group_id references family_groups.id. ON DELETE CASCADE.
- `fk_family_members_user_id_users` - user_id references users.id. ON DELETE RESTRICT.
- `pk_family_members` - Primary key on `id`.
- `uq_family_members_family_group_id_user_id` - Unique on `family_group_id, user_id`.
- `ix_family_members_user` - Index on `user_id, family_group_id`.

### `family_invitations`

| Column | PostgreSQL type | Null | Default |
| --- | --- | --- | --- |
| `family_group_id` | `UUID` | no | ? |
| `invitee_ciphertext` | `BYTEA` | no | ? |
| `token_digest` | `BYTEA` | no | ? |
| `expires_at` | `TIMESTAMP WITH TIME ZONE` | no | ? |
| `accepted_at` | `TIMESTAMP WITH TIME ZONE` | yes | ? |
| `revoked_at` | `TIMESTAMP WITH TIME ZONE` | yes | ? |
| `owner_id` | `UUID` | no | ? |
| `id` | `UUID` | no | `gen_random_uuid()` |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | no | `now()` |

Constraints and indexes

- `ck_family_invitations_expiry` - CHECK `expires_at > created_at`.
- `ck_family_invitations_token_digest_length` - CHECK `octet_length(token_digest) = 32`.
- `fk_family_invitations_owner_id_family_group_id_family_groups` - owner_id, family_group_id references family_groups.owner_id, family_groups.id. ON DELETE CASCADE.
- `fk_family_invitations_owner_id_users` - owner_id references users.id. ON DELETE RESTRICT.
- `pk_family_invitations` - Primary key on `id`.
- `uq_family_invitations_owner_id_id` - Unique on `owner_id, id`.
- `uq_family_invitations_token_digest` - Unique on `token_digest`.
- `ix_family_invitations_expires` - Index on `expires_at` where `accepted_at IS NULL AND revoked_at IS NULL`.
- `ix_family_invitations_owner_page` - Index on `owner_id, created_at, id`.

### `family_profiles`

| Column | PostgreSQL type | Null | Default |
| --- | --- | --- | --- |
| `family_group_id` | `UUID` | no | ? |
| `linked_user_id` | `UUID` | yes | ? |
| `display_name_ciphertext` | `BYTEA` | no | ? |
| `consent_recorded_at` | `TIMESTAMP WITH TIME ZONE` | yes | ? |
| `archived_at` | `TIMESTAMP WITH TIME ZONE` | yes | ? |
| `owner_id` | `UUID` | no | ? |
| `id` | `UUID` | no | `gen_random_uuid()` |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | no | `now()` |

Constraints and indexes

- `fk_family_profiles_family_group_id_linked_user_id_family_members` - family_group_id, linked_user_id references family_members.family_group_id, family_members.user_id. ON DELETE RESTRICT.
- `fk_family_profiles_owner_id_family_group_id_family_groups` - owner_id, family_group_id references family_groups.owner_id, family_groups.id. ON DELETE RESTRICT.
- `fk_family_profiles_owner_id_users` - owner_id references users.id. ON DELETE RESTRICT.
- `pk_family_profiles` - Primary key on `id`.
- `uq_family_profiles_family_group_id_id` - Unique on `family_group_id, id`.
- `uq_family_profiles_owner_id_id` - Unique on `owner_id, id`.
- `ix_family_profiles_owner_page` - Index on `owner_id, created_at, id`.

### `family_permissions`

| Column | PostgreSQL type | Null | Default |
| --- | --- | --- | --- |
| `family_group_id` | `UUID` | no | ? |
| `profile_id` | `UUID` | no | ? |
| `grantee_user_id` | `UUID` | no | ? |
| `scope` | `VARCHAR(48)` | no | ? |
| `expires_at` | `TIMESTAMP WITH TIME ZONE` | yes | ? |
| `revoked_at` | `TIMESTAMP WITH TIME ZONE` | yes | ? |
| `owner_id` | `UUID` | no | ? |
| `id` | `UUID` | no | `gen_random_uuid()` |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | no | `now()` |

Constraints and indexes

- `ck_family_permissions_expiry` - CHECK `expires_at IS NULL OR expires_at > created_at`.
- `ck_family_permissions_scope` - CHECK `scope IN ('view_profile', 'manage_profile')`.
- `fk_family_permissions_family_group_id_grantee_user_id_family_members` - family_group_id, grantee_user_id references family_members.family_group_id, family_members.user_id. ON DELETE RESTRICT.
- `fk_family_permissions_family_group_id_profile_id_family_profiles` - family_group_id, profile_id references family_profiles.family_group_id, family_profiles.id. ON DELETE CASCADE.
- `fk_family_permissions_owner_id_family_group_id_family_groups` - owner_id, family_group_id references family_groups.owner_id, family_groups.id. ON DELETE CASCADE.
- `fk_family_permissions_owner_id_users` - owner_id references users.id. ON DELETE RESTRICT.
- `pk_family_permissions` - Primary key on `id`.
- `uq_family_permissions_owner_id_id` - Unique on `owner_id, id`.
- `ix_family_permissions_owner_page` - Index on `owner_id, created_at, id`.
- `uq_family_permissions_active` - Unique index on `profile_id, grantee_user_id, scope` where `revoked_at IS NULL`.

## Documents and OCR

### `categories`

| Column | PostgreSQL type | Null | Default |
| --- | --- | --- | --- |
| `code` | `VARCHAR(48)` | no | ? |
| `label` | `VARCHAR(120)` | no | ? |
| `id` | `UUID` | no | `gen_random_uuid()` |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | no | `now()` |

Constraints and indexes

- `pk_categories` - Primary key on `id`.
- `uq_categories_code` - Unique on `code`.

### `folders`

| Column | PostgreSQL type | Null | Default |
| --- | --- | --- | --- |
| `parent_id` | `UUID` | yes | ? |
| `name_ciphertext` | `BYTEA` | no | ? |
| `deleted_at` | `TIMESTAMP WITH TIME ZONE` | yes | ? |
| `owner_id` | `UUID` | no | ? |
| `id` | `UUID` | no | `gen_random_uuid()` |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | no | `now()` |

Constraints and indexes

- `ck_folders_not_self` - CHECK `parent_id IS NULL OR parent_id <> id`.
- `fk_folders_owner_id_parent_id_folders` - owner_id, parent_id references folders.owner_id, folders.id. ON DELETE RESTRICT.
- `fk_folders_owner_id_users` - owner_id references users.id. ON DELETE RESTRICT.
- `pk_folders` - Primary key on `id`.
- `uq_folders_owner_id_id` - Unique on `owner_id, id`.
- `ix_folders_owner_page` - Index on `owner_id, created_at, id`.
- `ix_folders_parent` - Index on `owner_id, parent_id` where `deleted_at IS NULL`.

### `documents`

| Column | PostgreSQL type | Null | Default |
| --- | --- | --- | --- |
| `folder_id` | `UUID` | yes | ? |
| `category_id` | `UUID` | yes | ? |
| `family_profile_id` | `UUID` | yes | ? |
| `title_ciphertext` | `BYTEA` | no | ? |
| `status` | `VARCHAR(48)` | no | `pending` |
| `expires_on` | `DATE` | yes | ? |
| `deleted_at` | `TIMESTAMP WITH TIME ZONE` | yes | ? |
| `updated_at` | `TIMESTAMP WITH TIME ZONE` | no | `now()` |
| `owner_id` | `UUID` | no | ? |
| `id` | `UUID` | no | `gen_random_uuid()` |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | no | `now()` |

Constraints and indexes

- `ck_documents_status` - CHECK `status IN ('pending', 'available', 'quarantined', 'archived')`.
- `fk_documents_category_id_categories` - category_id references categories.id. ON DELETE RESTRICT.
- `fk_documents_owner_id_family_profile_id_family_profiles` - owner_id, family_profile_id references family_profiles.owner_id, family_profiles.id. ON DELETE RESTRICT.
- `fk_documents_owner_id_folder_id_folders` - owner_id, folder_id references folders.owner_id, folders.id. ON DELETE RESTRICT.
- `fk_documents_owner_id_users` - owner_id references users.id. ON DELETE RESTRICT.
- `pk_documents` - Primary key on `id`.
- `uq_documents_owner_id_id` - Unique on `owner_id, id`.
- `ix_documents_expiry` - Index on `owner_id, expires_on` where `deleted_at IS NULL AND expires_on IS NOT NULL`.
- `ix_documents_folder` - Index on `owner_id, folder_id` where `deleted_at IS NULL`.
- `ix_documents_owner_page` - Index on `owner_id, created_at, id`.
- `ix_documents_trash` - Index on `owner_id, deleted_at` where `deleted_at IS NOT NULL`.

### `document_versions`

| Column | PostgreSQL type | Null | Default |
| --- | --- | --- | --- |
| `document_id` | `UUID` | no | ? |
| `version_number` | `INTEGER` | no | ? |
| `storage_object_id` | `UUID` | no | ? |
| `original_filename_ciphertext` | `BYTEA` | no | ? |
| `mime_type` | `VARCHAR(160)` | no | ? |
| `size_bytes` | `BIGINT` | no | ? |
| `content_lookup_digest` | `BYTEA` | yes | ? |
| `encryption_nonce` | `BYTEA` | no | ? |
| `uploaded_at` | `TIMESTAMP WITH TIME ZONE` | no | `now()` |
| `derivative_of_id` | `UUID` | yes | ? |
| `owner_id` | `UUID` | no | ? |
| `id` | `UUID` | no | `gen_random_uuid()` |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | no | `now()` |

Constraints and indexes

- `ck_document_versions_content_lookup_digest_length` - CHECK `octet_length(content_lookup_digest) = 32`.
- `ck_document_versions_nonce_length` - CHECK `octet_length(encryption_nonce) = 12`.
- `ck_document_versions_not_self` - CHECK `derivative_of_id IS NULL OR derivative_of_id <> id`.
- `ck_document_versions_size_bytes_positive` - CHECK `size_bytes > 0`.
- `ck_document_versions_version_number_positive` - CHECK `version_number > 0`.
- `fk_document_versions_owner_id_derivative_of_id_document_versions` - owner_id, derivative_of_id references document_versions.owner_id, document_versions.id. ON DELETE RESTRICT.
- `fk_document_versions_owner_id_document_id_documents` - owner_id, document_id references documents.owner_id, documents.id. ON DELETE CASCADE.
- `fk_document_versions_owner_id_users` - owner_id references users.id. ON DELETE RESTRICT.
- `pk_document_versions` - Primary key on `id`.
- `uq_document_versions_document_id_version_number` - Unique on `document_id, version_number`.
- `uq_document_versions_owner_id_id` - Unique on `owner_id, id`.
- `uq_document_versions_storage_object_id` - Unique on `storage_object_id`.
- `ix_document_versions_lookup` - Index on `owner_id, content_lookup_digest` where `content_lookup_digest IS NOT NULL`.
- `ix_document_versions_owner_page` - Index on `owner_id, created_at, id`.

### `document_version_keys`

| Column | PostgreSQL type | Null | Default |
| --- | --- | --- | --- |
| `version_id` | `UUID` | no | ? |
| `wrapped_data_key` | `BYTEA` | no | ? |
| `algorithm` | `VARCHAR(48)` | no | `AES-256-GCM` |
| `key_provider_ref` | `VARCHAR(160)` | no | ? |
| `key_version` | `VARCHAR(48)` | no | ? |
| `format_version` | `INTEGER` | no | `1` |
| `retired_at` | `TIMESTAMP WITH TIME ZONE` | yes | ? |
| `owner_id` | `UUID` | no | ? |
| `id` | `UUID` | no | `gen_random_uuid()` |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | no | `now()` |

Constraints and indexes

- `ck_document_version_keys_algorithm` - CHECK `algorithm IN ('AES-256-GCM')`.
- `ck_document_version_keys_format_version_positive` - CHECK `format_version > 0`.
- `ck_document_version_keys_retired_at_order` - CHECK `retired_at >= created_at`.
- `ck_document_version_keys_wrapped_length` - CHECK `octet_length(wrapped_data_key) > 32`.
- `fk_document_version_keys_owner_id_users` - owner_id references users.id. ON DELETE RESTRICT.
- `fk_document_version_keys_owner_id_version_id_document_versions` - owner_id, version_id references document_versions.owner_id, document_versions.id. ON DELETE CASCADE.
- `pk_document_version_keys` - Primary key on `id`.
- `uq_document_version_keys_owner_id_id` - Unique on `owner_id, id`.
- `uq_document_version_keys_version_id_key_provider_ref_key_version` - Unique on `version_id, key_provider_ref, key_version`.
- `ix_document_version_keys_owner_page` - Index on `owner_id, created_at, id`.
- `uq_document_version_keys_active` - Unique index on `version_id` where `retired_at IS NULL`.

### `tags`

| Column | PostgreSQL type | Null | Default |
| --- | --- | --- | --- |
| `name_ciphertext` | `BYTEA` | no | ? |
| `label_lookup_digest` | `BYTEA` | no | ? |
| `owner_id` | `UUID` | no | ? |
| `id` | `UUID` | no | `gen_random_uuid()` |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | no | `now()` |

Constraints and indexes

- `ck_tags_label_lookup_digest_length` - CHECK `octet_length(label_lookup_digest) = 32`.
- `fk_tags_owner_id_users` - owner_id references users.id. ON DELETE RESTRICT.
- `pk_tags` - Primary key on `id`.
- `uq_tags_owner_id_id` - Unique on `owner_id, id`.
- `uq_tags_owner_id_label_lookup_digest` - Unique on `owner_id, label_lookup_digest`.
- `ix_tags_owner_page` - Index on `owner_id, created_at, id`.

### `document_tags`

| Column | PostgreSQL type | Null | Default |
| --- | --- | --- | --- |
| `document_id` | `UUID` | no | ? |
| `tag_id` | `UUID` | no | ? |
| `owner_id` | `UUID` | no | ? |
| `id` | `UUID` | no | `gen_random_uuid()` |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | no | `now()` |

Constraints and indexes

- `fk_document_tags_owner_id_document_id_documents` - owner_id, document_id references documents.owner_id, documents.id. ON DELETE CASCADE.
- `fk_document_tags_owner_id_tag_id_tags` - owner_id, tag_id references tags.owner_id, tags.id. ON DELETE CASCADE.
- `fk_document_tags_owner_id_users` - owner_id references users.id. ON DELETE RESTRICT.
- `pk_document_tags` - Primary key on `id`.
- `uq_document_tags_document_id_tag_id` - Unique on `document_id, tag_id`.
- `uq_document_tags_owner_id_id` - Unique on `owner_id, id`.
- `ix_document_tags_owner_page` - Index on `owner_id, created_at, id`.
- `ix_document_tags_tag` - Index on `owner_id, tag_id`.

### `document_favorites`

| Column | PostgreSQL type | Null | Default |
| --- | --- | --- | --- |
| `document_id` | `UUID` | no | ? |
| `owner_id` | `UUID` | no | ? |
| `id` | `UUID` | no | `gen_random_uuid()` |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | no | `now()` |

Constraints and indexes

- `fk_document_favorites_owner_id_document_id_documents` - owner_id, document_id references documents.owner_id, documents.id. ON DELETE CASCADE.
- `fk_document_favorites_owner_id_users` - owner_id references users.id. ON DELETE RESTRICT.
- `pk_document_favorites` - Primary key on `id`.
- `uq_document_favorites_owner_id_document_id` - Unique on `owner_id, document_id`.
- `uq_document_favorites_owner_id_id` - Unique on `owner_id, id`.
- `ix_document_favorites_owner_page` - Index on `owner_id, created_at, id`.

### `ocr_jobs`

| Column | PostgreSQL type | Null | Default |
| --- | --- | --- | --- |
| `version_id` | `UUID` | no | ? |
| `status` | `VARCHAR(48)` | no | `queued` |
| `attempts` | `INTEGER` | no | `0` |
| `max_attempts` | `INTEGER` | no | `3` |
| `queued_at` | `TIMESTAMP WITH TIME ZONE` | no | `now()` |
| `started_at` | `TIMESTAMP WITH TIME ZONE` | yes | ? |
| `completed_at` | `TIMESTAMP WITH TIME ZONE` | yes | ? |
| `retry_at` | `TIMESTAMP WITH TIME ZONE` | yes | ? |
| `error_code` | `VARCHAR(48)` | yes | ? |
| `engine_code` | `VARCHAR(48)` | no | ? |
| `processing_version` | `VARCHAR(48)` | no | ? |
| `owner_id` | `UUID` | no | ? |
| `id` | `UUID` | no | `gen_random_uuid()` |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | no | `now()` |

Constraints and indexes

- `ck_ocr_jobs_attempts` - CHECK `max_attempts > 0 AND attempts BETWEEN 0 AND max_attempts`.
- `ck_ocr_jobs_completed_at_order` - CHECK `completed_at >= started_at`.
- `ck_ocr_jobs_started_at_order` - CHECK `started_at >= queued_at`.
- `ck_ocr_jobs_status` - CHECK `status IN ('queued', 'running', 'retry', 'failed', 'completed', 'cancelled')`.
- `fk_ocr_jobs_owner_id_users` - owner_id references users.id. ON DELETE RESTRICT.
- `fk_ocr_jobs_owner_id_version_id_document_versions` - owner_id, version_id references document_versions.owner_id, document_versions.id. ON DELETE CASCADE.
- `pk_ocr_jobs` - Primary key on `id`.
- `uq_ocr_jobs_owner_id_id` - Unique on `owner_id, id`.
- `uq_ocr_jobs_version_id_engine_code_processing_version` - Unique on `version_id, engine_code, processing_version`.
- `ix_ocr_jobs_owner_page` - Index on `owner_id, created_at, id`.
- `ix_ocr_jobs_queue` - Index on `status, retry_at, queued_at`.

### `ocr_results`

| Column | PostgreSQL type | Null | Default |
| --- | --- | --- | --- |
| `job_id` | `UUID` | no | ? |
| `extracted_text_ciphertext` | `BYTEA` | yes | ? |
| `structured_data_ciphertext` | `BYTEA` | yes | ? |
| `confidence` | `NUMERIC(5, 4)` | yes | ? |
| `extraction_schema_version` | `INTEGER` | no | ? |
| `review_status` | `VARCHAR(48)` | no | `pending` |
| `verified_at` | `TIMESTAMP WITH TIME ZONE` | yes | ? |
| `owner_id` | `UUID` | no | ? |
| `id` | `UUID` | no | `gen_random_uuid()` |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | no | `now()` |

Constraints and indexes

- `ck_ocr_results_confidence` - CHECK `confidence BETWEEN 0 AND 1`.
- `ck_ocr_results_content` - CHECK `extracted_text_ciphertext IS NOT NULL OR structured_data_ciphertext IS NOT NULL`.
- `ck_ocr_results_extraction_schema_version_positive` - CHECK `extraction_schema_version > 0`.
- `ck_ocr_results_review_status` - CHECK `review_status IN ('pending', 'verified', 'rejected')`.
- `fk_ocr_results_owner_id_job_id_ocr_jobs` - owner_id, job_id references ocr_jobs.owner_id, ocr_jobs.id. ON DELETE CASCADE.
- `fk_ocr_results_owner_id_users` - owner_id references users.id. ON DELETE RESTRICT.
- `pk_ocr_results` - Primary key on `id`.
- `uq_ocr_results_job_id` - Unique on `job_id`.
- `uq_ocr_results_owner_id_id` - Unique on `owner_id, id`.
- `ix_ocr_results_owner_page` - Index on `owner_id, created_at, id`.

### `ocr_corrections`

| Column | PostgreSQL type | Null | Default |
| --- | --- | --- | --- |
| `result_id` | `UUID` | no | ? |
| `editor_id` | `UUID` | no | ? |
| `revised_data_ciphertext` | `BYTEA` | no | ? |
| `owner_id` | `UUID` | no | ? |
| `id` | `UUID` | no | `gen_random_uuid()` |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | no | `now()` |

Constraints and indexes

- `fk_ocr_corrections_editor_id_users` - editor_id references users.id. ON DELETE RESTRICT.
- `fk_ocr_corrections_owner_id_result_id_ocr_results` - owner_id, result_id references ocr_results.owner_id, ocr_results.id. ON DELETE CASCADE.
- `fk_ocr_corrections_owner_id_users` - owner_id references users.id. ON DELETE RESTRICT.
- `pk_ocr_corrections` - Primary key on `id`.
- `uq_ocr_corrections_owner_id_id` - Unique on `owner_id, id`.
- `ix_ocr_corrections_owner_page` - Index on `owner_id, created_at, id`.
- `ix_ocr_corrections_result` - Index on `owner_id, result_id`.

## Assets and insurance

### `asset_categories`

| Column | PostgreSQL type | Null | Default |
| --- | --- | --- | --- |
| `code` | `VARCHAR(48)` | no | ? |
| `label` | `VARCHAR(120)` | no | ? |
| `id` | `UUID` | no | `gen_random_uuid()` |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | no | `now()` |

Constraints and indexes

- `pk_asset_categories` - Primary key on `id`.
- `uq_asset_categories_code` - Unique on `code`.

### `assets`

| Column | PostgreSQL type | Null | Default |
| --- | --- | --- | --- |
| `category_id` | `UUID` | yes | ? |
| `name_ciphertext` | `BYTEA` | no | ? |
| `manufacturer_ciphertext` | `BYTEA` | yes | ? |
| `model_ciphertext` | `BYTEA` | yes | ? |
| `serial_ciphertext` | `BYTEA` | yes | ? |
| `merchant_ciphertext` | `BYTEA` | yes | ? |
| `purchased_on` | `DATE` | yes | ? |
| `purchase_price` | `NUMERIC(19, 4)` | yes | ? |
| `currency` | `VARCHAR(3)` | yes | ? |
| `status` | `VARCHAR(48)` | no | `active` |
| `disposed_on` | `DATE` | yes | ? |
| `replacement_asset_id` | `UUID` | yes | ? |
| `deleted_at` | `TIMESTAMP WITH TIME ZONE` | yes | ? |
| `owner_id` | `UUID` | no | ? |
| `id` | `UUID` | no | `gen_random_uuid()` |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | no | `now()` |

Constraints and indexes

- `ck_assets_currency_code` - CHECK `currency ~ '^[A-Z]{3}$'`.
- `ck_assets_disposed_on_order` - CHECK `disposed_on >= purchased_on`.
- `ck_assets_not_self` - CHECK `replacement_asset_id IS NULL OR replacement_asset_id <> id`.
- `ck_assets_purchase_price_nonnegative` - CHECK `purchase_price >= 0 AND purchase_price < 'Infinity'::numeric`.
- `ck_assets_purchase_price_pair` - CHECK `(purchase_price IS NULL) = (currency IS NULL)`.
- `ck_assets_status` - CHECK `status IN ('active', 'in_service', 'sold', 'disposed', 'lost', 'replaced')`.
- `fk_assets_category_id_asset_categories` - category_id references asset_categories.id. ON DELETE RESTRICT.
- `fk_assets_owner_id_replacement_asset_id_assets` - owner_id, replacement_asset_id references assets.owner_id, assets.id. ON DELETE RESTRICT.
- `fk_assets_owner_id_users` - owner_id references users.id. ON DELETE RESTRICT.
- `pk_assets` - Primary key on `id`.
- `uq_assets_owner_id_id` - Unique on `owner_id, id`.
- `ix_assets_owner_page` - Index on `owner_id, created_at, id`.

### `asset_documents`

| Column | PostgreSQL type | Null | Default |
| --- | --- | --- | --- |
| `asset_id` | `UUID` | no | ? |
| `document_id` | `UUID` | no | ? |
| `kind` | `VARCHAR(48)` | no | ? |
| `owner_id` | `UUID` | no | ? |
| `id` | `UUID` | no | `gen_random_uuid()` |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | no | `now()` |

Constraints and indexes

- `ck_asset_documents_kind` - CHECK `kind IN ('invoice', 'warranty', 'policy', 'receipt', 'service', 'other')`.
- `fk_asset_documents_owner_id_asset_id_assets` - owner_id, asset_id references assets.owner_id, assets.id. ON DELETE CASCADE.
- `fk_asset_documents_owner_id_document_id_documents` - owner_id, document_id references documents.owner_id, documents.id. ON DELETE RESTRICT.
- `fk_asset_documents_owner_id_users` - owner_id references users.id. ON DELETE RESTRICT.
- `pk_asset_documents` - Primary key on `id`.
- `uq_asset_documents_asset_id_document_id_kind` - Unique on `asset_id, document_id, kind`.
- `uq_asset_documents_owner_id_id` - Unique on `owner_id, id`.
- `ix_asset_documents_document` - Index on `owner_id, document_id`.
- `ix_asset_documents_owner_page` - Index on `owner_id, created_at, id`.

### `warranties`

| Column | PostgreSQL type | Null | Default |
| --- | --- | --- | --- |
| `asset_id` | `UUID` | no | ? |
| `warranty_document_id` | `UUID` | yes | ? |
| `provider_ciphertext` | `BYTEA` | yes | ? |
| `starts_on` | `DATE` | yes | ? |
| `expires_on` | `DATE` | yes | ? |
| `verification_status` | `VARCHAR(48)` | no | `unverified` |
| `deleted_at` | `TIMESTAMP WITH TIME ZONE` | yes | ? |
| `owner_id` | `UUID` | no | ? |
| `id` | `UUID` | no | `gen_random_uuid()` |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | no | `now()` |

Constraints and indexes

- `ck_warranties_expires_on_order` - CHECK `expires_on >= starts_on`.
- `ck_warranties_verification_status` - CHECK `verification_status IN ('unverified', 'verified', 'rejected')`.
- `fk_warranties_owner_id_asset_id_assets` - owner_id, asset_id references assets.owner_id, assets.id. ON DELETE RESTRICT.
- `fk_warranties_owner_id_users` - owner_id references users.id. ON DELETE RESTRICT.
- `fk_warranties_owner_id_warranty_document_id_documents` - owner_id, warranty_document_id references documents.owner_id, documents.id. ON DELETE RESTRICT.
- `pk_warranties` - Primary key on `id`.
- `uq_warranties_owner_id_id` - Unique on `owner_id, id`.
- `ix_warranties_asset` - Index on `owner_id, asset_id`.
- `ix_warranties_expiry` - Index on `owner_id, expires_on` where `deleted_at IS NULL AND expires_on IS NOT NULL`.
- `ix_warranties_owner_page` - Index on `owner_id, created_at, id`.

### `warranty_claims`

| Column | PostgreSQL type | Null | Default |
| --- | --- | --- | --- |
| `warranty_id` | `UUID` | no | ? |
| `status` | `VARCHAR(48)` | no | `submitted` |
| `claim_reference_ciphertext` | `BYTEA` | yes | ? |
| `submitted_at` | `TIMESTAMP WITH TIME ZONE` | no | `now()` |
| `closed_at` | `TIMESTAMP WITH TIME ZONE` | yes | ? |
| `outcomes_ciphertext` | `BYTEA` | yes | ? |
| `owner_id` | `UUID` | no | ? |
| `id` | `UUID` | no | `gen_random_uuid()` |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | no | `now()` |

Constraints and indexes

- `ck_warranty_claims_closed_at_order` - CHECK `closed_at >= submitted_at`.
- `ck_warranty_claims_status` - CHECK `status IN ('submitted', 'review', 'approved', 'denied', 'closed')`.
- `fk_warranty_claims_owner_id_users` - owner_id references users.id. ON DELETE RESTRICT.
- `fk_warranty_claims_owner_id_warranty_id_warranties` - owner_id, warranty_id references warranties.owner_id, warranties.id. ON DELETE RESTRICT.
- `pk_warranty_claims` - Primary key on `id`.
- `uq_warranty_claims_owner_id_id` - Unique on `owner_id, id`.
- `ix_warranty_claims_owner_page` - Index on `owner_id, created_at, id`.
- `ix_warranty_claims_warranty` - Index on `owner_id, warranty_id`.

### `service_records`

| Column | PostgreSQL type | Null | Default |
| --- | --- | --- | --- |
| `asset_id` | `UUID` | no | ? |
| `document_id` | `UUID` | yes | ? |
| `serviced_on` | `DATE` | no | ? |
| `provider_ciphertext` | `BYTEA` | yes | ? |
| `description_ciphertext` | `BYTEA` | yes | ? |
| `expense_amount` | `NUMERIC(19, 4)` | yes | ? |
| `currency` | `VARCHAR(3)` | yes | ? |
| `owner_id` | `UUID` | no | ? |
| `id` | `UUID` | no | `gen_random_uuid()` |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | no | `now()` |

Constraints and indexes

- `ck_service_records_currency_code` - CHECK `currency ~ '^[A-Z]{3}$'`.
- `ck_service_records_expense_amount_nonnegative` - CHECK `expense_amount >= 0 AND expense_amount < 'Infinity'::numeric`.
- `ck_service_records_expense_amount_pair` - CHECK `(expense_amount IS NULL) = (currency IS NULL)`.
- `fk_service_records_owner_id_asset_id_assets` - owner_id, asset_id references assets.owner_id, assets.id. ON DELETE RESTRICT.
- `fk_service_records_owner_id_document_id_documents` - owner_id, document_id references documents.owner_id, documents.id. ON DELETE RESTRICT.
- `fk_service_records_owner_id_users` - owner_id references users.id. ON DELETE RESTRICT.
- `pk_service_records` - Primary key on `id`.
- `uq_service_records_owner_id_id` - Unique on `owner_id, id`.
- `ix_service_records_history` - Index on `owner_id, asset_id, serviced_on`.
- `ix_service_records_owner_page` - Index on `owner_id, created_at, id`.

### `maintenance_schedules`

| Column | PostgreSQL type | Null | Default |
| --- | --- | --- | --- |
| `asset_id` | `UUID` | no | ? |
| `next_due_at` | `TIMESTAMP WITH TIME ZONE` | no | ? |
| `timezone` | `VARCHAR(64)` | no | ? |
| `recurrence_rule` | `VARCHAR(160)` | yes | ? |
| `active` | `BOOLEAN` | no | `true` |
| `label_ciphertext` | `BYTEA` | no | ? |
| `owner_id` | `UUID` | no | ? |
| `id` | `UUID` | no | `gen_random_uuid()` |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | no | `now()` |

Constraints and indexes

- `fk_maintenance_schedules_owner_id_asset_id_assets` - owner_id, asset_id references assets.owner_id, assets.id. ON DELETE RESTRICT.
- `fk_maintenance_schedules_owner_id_users` - owner_id references users.id. ON DELETE RESTRICT.
- `pk_maintenance_schedules` - Primary key on `id`.
- `uq_maintenance_schedules_owner_id_id` - Unique on `owner_id, id`.
- `ix_maintenance_schedules_asset` - Index on `owner_id, asset_id`.
- `ix_maintenance_schedules_due` - Index on `next_due_at` where `active`.
- `ix_maintenance_schedules_owner_page` - Index on `owner_id, created_at, id`.

### `insurance_types`

| Column | PostgreSQL type | Null | Default |
| --- | --- | --- | --- |
| `code` | `VARCHAR(48)` | no | ? |
| `label` | `VARCHAR(120)` | no | ? |
| `id` | `UUID` | no | `gen_random_uuid()` |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | no | `now()` |

Constraints and indexes

- `pk_insurance_types` - Primary key on `id`.
- `uq_insurance_types_code` - Unique on `code`.

### `insurance_policies`

| Column | PostgreSQL type | Null | Default |
| --- | --- | --- | --- |
| `type_id` | `UUID` | no | ? |
| `provider_ciphertext` | `BYTEA` | no | ? |
| `policy_number_ciphertext` | `BYTEA` | no | ? |
| `holder_ciphertext` | `BYTEA` | no | ? |
| `coverage_ciphertext` | `BYTEA` | yes | ? |
| `premium` | `NUMERIC(19, 4)` | no | ? |
| `currency` | `VARCHAR(3)` | no | ? |
| `starts_on` | `DATE` | no | ? |
| `expires_on` | `DATE` | no | ? |
| `renewal_on` | `DATE` | yes | ? |
| `status` | `VARCHAR(48)` | no | `active` |
| `deleted_at` | `TIMESTAMP WITH TIME ZONE` | yes | ? |
| `owner_id` | `UUID` | no | ? |
| `id` | `UUID` | no | `gen_random_uuid()` |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | no | `now()` |

Constraints and indexes

- `ck_insurance_policies_currency_code` - CHECK `currency ~ '^[A-Z]{3}$'`.
- `ck_insurance_policies_expires_on_order` - CHECK `expires_on >= starts_on`.
- `ck_insurance_policies_premium_nonnegative` - CHECK `premium >= 0 AND premium < 'Infinity'::numeric`.
- `ck_insurance_policies_renewal_on_order` - CHECK `renewal_on >= starts_on`.
- `ck_insurance_policies_status` - CHECK `status IN ('draft', 'active', 'expired', 'cancelled')`.
- `fk_insurance_policies_owner_id_users` - owner_id references users.id. ON DELETE RESTRICT.
- `fk_insurance_policies_type_id_insurance_types` - type_id references insurance_types.id. ON DELETE RESTRICT.
- `pk_insurance_policies` - Primary key on `id`.
- `uq_insurance_policies_owner_id_id` - Unique on `owner_id, id`.
- `ix_insurance_policies_owner_page` - Index on `owner_id, created_at, id`.
- `ix_insurance_policies_renewal` - Index on `owner_id, renewal_on` where `deleted_at IS NULL`.

### `insurance_documents`

| Column | PostgreSQL type | Null | Default |
| --- | --- | --- | --- |
| `policy_id` | `UUID` | no | ? |
| `document_id` | `UUID` | no | ? |
| `kind` | `VARCHAR(48)` | no | ? |
| `owner_id` | `UUID` | no | ? |
| `id` | `UUID` | no | `gen_random_uuid()` |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | no | `now()` |

Constraints and indexes

- `ck_insurance_documents_kind` - CHECK `kind IN ('invoice', 'warranty', 'policy', 'receipt', 'service', 'other')`.
- `fk_insurance_documents_owner_id_document_id_documents` - owner_id, document_id references documents.owner_id, documents.id. ON DELETE RESTRICT.
- `fk_insurance_documents_owner_id_policy_id_insurance_policies` - owner_id, policy_id references insurance_policies.owner_id, insurance_policies.id. ON DELETE CASCADE.
- `fk_insurance_documents_owner_id_users` - owner_id references users.id. ON DELETE RESTRICT.
- `pk_insurance_documents` - Primary key on `id`.
- `uq_insurance_documents_owner_id_id` - Unique on `owner_id, id`.
- `uq_insurance_documents_policy_id_document_id_kind` - Unique on `policy_id, document_id, kind`.
- `ix_insurance_documents_document` - Index on `owner_id, document_id`.
- `ix_insurance_documents_owner_page` - Index on `owner_id, created_at, id`.

### `insurance_renewals`

| Column | PostgreSQL type | Null | Default |
| --- | --- | --- | --- |
| `policy_id` | `UUID` | no | ? |
| `period_starts_on` | `DATE` | no | ? |
| `period_ends_on` | `DATE` | no | ? |
| `renewed_at` | `TIMESTAMP WITH TIME ZONE` | yes | ? |
| `premium` | `NUMERIC(19, 4)` | no | ? |
| `currency` | `VARCHAR(3)` | no | ? |
| `status` | `VARCHAR(48)` | no | `pending` |
| `owner_id` | `UUID` | no | ? |
| `id` | `UUID` | no | `gen_random_uuid()` |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | no | `now()` |

Constraints and indexes

- `ck_insurance_renewals_currency_code` - CHECK `currency ~ '^[A-Z]{3}$'`.
- `ck_insurance_renewals_period_ends_on_order` - CHECK `period_ends_on >= period_starts_on`.
- `ck_insurance_renewals_premium_nonnegative` - CHECK `premium >= 0 AND premium < 'Infinity'::numeric`.
- `ck_insurance_renewals_status` - CHECK `status IN ('pending', 'renewed', 'declined', 'expired')`.
- `fk_insurance_renewals_owner_id_policy_id_insurance_policies` - owner_id, policy_id references insurance_policies.owner_id, insurance_policies.id. ON DELETE RESTRICT.
- `fk_insurance_renewals_owner_id_users` - owner_id references users.id. ON DELETE RESTRICT.
- `pk_insurance_renewals` - Primary key on `id`.
- `uq_insurance_renewals_owner_id_id` - Unique on `owner_id, id`.
- `uq_insurance_renewals_policy_id_period_starts_on` - Unique on `policy_id, period_starts_on`.
- `ix_insurance_renewals_owner_page` - Index on `owner_id, created_at, id`.

## Financial tracking

### `bill_categories`

| Column | PostgreSQL type | Null | Default |
| --- | --- | --- | --- |
| `code` | `VARCHAR(48)` | no | ? |
| `label` | `VARCHAR(120)` | no | ? |
| `id` | `UUID` | no | `gen_random_uuid()` |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | no | `now()` |

Constraints and indexes

- `pk_bill_categories` - Primary key on `id`.
- `uq_bill_categories_code` - Unique on `code`.

### `bills`

| Column | PostgreSQL type | Null | Default |
| --- | --- | --- | --- |
| `category_id` | `UUID` | no | ? |
| `invoice_document_id` | `UUID` | yes | ? |
| `title_ciphertext` | `BYTEA` | no | ? |
| `vendor_ciphertext` | `BYTEA` | yes | ? |
| `external_lookup_digest` | `BYTEA` | yes | ? |
| `amount` | `NUMERIC(19, 4)` | no | ? |
| `currency` | `VARCHAR(3)` | no | ? |
| `due_on` | `DATE` | no | ? |
| `status` | `VARCHAR(48)` | no | `pending` |
| `recurrence_rule` | `VARCHAR(160)` | yes | ? |
| `recurrence_timezone` | `VARCHAR(64)` | yes | ? |
| `deleted_at` | `TIMESTAMP WITH TIME ZONE` | yes | ? |
| `owner_id` | `UUID` | no | ? |
| `id` | `UUID` | no | `gen_random_uuid()` |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | no | `now()` |

Constraints and indexes

- `ck_bills_amount_nonnegative` - CHECK `amount >= 0 AND amount < 'Infinity'::numeric`.
- `ck_bills_currency_code` - CHECK `currency ~ '^[A-Z]{3}$'`.
- `ck_bills_external_lookup_digest_length` - CHECK `octet_length(external_lookup_digest) = 32`.
- `ck_bills_recurrence_rule_pair` - CHECK `(recurrence_rule IS NULL) = (recurrence_timezone IS NULL)`.
- `ck_bills_status` - CHECK `status IN ('pending', 'partial', 'paid', 'cancelled')`.
- `fk_bills_category_id_bill_categories` - category_id references bill_categories.id. ON DELETE RESTRICT.
- `fk_bills_owner_id_invoice_document_id_documents` - owner_id, invoice_document_id references documents.owner_id, documents.id. ON DELETE RESTRICT.
- `fk_bills_owner_id_users` - owner_id references users.id. ON DELETE RESTRICT.
- `pk_bills` - Primary key on `id`.
- `uq_bills_owner_id_id` - Unique on `owner_id, id`.
- `uq_bills_owner_id_id_currency` - Unique on `owner_id, id, currency`.
- `ix_bills_due` - Index on `owner_id, due_on` where `deleted_at IS NULL AND status IN ('pending','partial')`.
- `ix_bills_owner_page` - Index on `owner_id, created_at, id`.
- `uq_bills_external` - Unique index on `owner_id, external_lookup_digest` where `external_lookup_digest IS NOT NULL`.

### `bill_payments`

| Column | PostgreSQL type | Null | Default |
| --- | --- | --- | --- |
| `bill_id` | `UUID` | no | ? |
| `receipt_document_id` | `UUID` | yes | ? |
| `amount` | `NUMERIC(19, 4)` | no | ? |
| `currency` | `VARCHAR(3)` | no | ? |
| `paid_at` | `TIMESTAMP WITH TIME ZONE` | yes | ? |
| `status` | `VARCHAR(48)` | no | `pending` |
| `idempotency_key` | `UUID` | no | ? |
| `owner_id` | `UUID` | no | ? |
| `id` | `UUID` | no | `gen_random_uuid()` |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | no | `now()` |

Constraints and indexes

- `ck_bill_payments_amount_nonnegative` - CHECK `amount >= 0 AND amount < 'Infinity'::numeric`.
- `ck_bill_payments_amount_positive` - CHECK `amount > 0`.
- `ck_bill_payments_currency_code` - CHECK `currency ~ '^[A-Z]{3}$'`.
- `ck_bill_payments_paid_time` - CHECK `status <> 'completed' OR paid_at IS NOT NULL`.
- `ck_bill_payments_status` - CHECK `status IN ('pending', 'completed', 'void')`.
- `fk_bill_payments_owner_id_bill_id_currency_bills` - owner_id, bill_id, currency references bills.owner_id, bills.id, bills.currency. ON DELETE RESTRICT.
- `fk_bill_payments_owner_id_receipt_document_id_documents` - owner_id, receipt_document_id references documents.owner_id, documents.id. ON DELETE RESTRICT.
- `fk_bill_payments_owner_id_users` - owner_id references users.id. ON DELETE RESTRICT.
- `pk_bill_payments` - Primary key on `id`.
- `uq_bill_payments_owner_id_id` - Unique on `owner_id, id`.
- `uq_bill_payments_owner_id_id_currency` - Unique on `owner_id, id, currency`.
- `uq_bill_payments_owner_id_idempotency_key` - Unique on `owner_id, idempotency_key`.
- `ix_bill_payments_bill` - Index on `owner_id, bill_id, paid_at`.
- `ix_bill_payments_owner_page` - Index on `owner_id, created_at, id`.

### `subscriptions`

| Column | PostgreSQL type | Null | Default |
| --- | --- | --- | --- |
| `name_ciphertext` | `BYTEA` | no | ? |
| `vendor_ciphertext` | `BYTEA` | yes | ? |
| `amount` | `NUMERIC(19, 4)` | no | ? |
| `currency` | `VARCHAR(3)` | no | ? |
| `renewal_on` | `DATE` | yes | ? |
| `recurrence_rule` | `VARCHAR(160)` | no | ? |
| `timezone` | `VARCHAR(64)` | no | ? |
| `status` | `VARCHAR(48)` | no | `active` |
| `cancelled_at` | `TIMESTAMP WITH TIME ZONE` | yes | ? |
| `deleted_at` | `TIMESTAMP WITH TIME ZONE` | yes | ? |
| `owner_id` | `UUID` | no | ? |
| `id` | `UUID` | no | `gen_random_uuid()` |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | no | `now()` |

Constraints and indexes

- `ck_subscriptions_amount_nonnegative` - CHECK `amount >= 0 AND amount < 'Infinity'::numeric`.
- `ck_subscriptions_currency_code` - CHECK `currency ~ '^[A-Z]{3}$'`.
- `ck_subscriptions_status` - CHECK `status IN ('active', 'paused', 'cancelled', 'expired')`.
- `fk_subscriptions_owner_id_users` - owner_id references users.id. ON DELETE RESTRICT.
- `pk_subscriptions` - Primary key on `id`.
- `uq_subscriptions_owner_id_id` - Unique on `owner_id, id`.
- `uq_subscriptions_owner_id_id_currency` - Unique on `owner_id, id, currency`.
- `ix_subscriptions_owner_page` - Index on `owner_id, created_at, id`.
- `ix_subscriptions_renewal` - Index on `owner_id, renewal_on` where `deleted_at IS NULL AND status = 'active'`.

### `subscription_payments`

| Column | PostgreSQL type | Null | Default |
| --- | --- | --- | --- |
| `subscription_id` | `UUID` | no | ? |
| `invoice_document_id` | `UUID` | yes | ? |
| `amount` | `NUMERIC(19, 4)` | no | ? |
| `currency` | `VARCHAR(3)` | no | ? |
| `paid_at` | `TIMESTAMP WITH TIME ZONE` | yes | ? |
| `status` | `VARCHAR(48)` | no | `pending` |
| `occurrence_on` | `DATE` | no | ? |
| `idempotency_key` | `UUID` | no | ? |
| `owner_id` | `UUID` | no | ? |
| `id` | `UUID` | no | `gen_random_uuid()` |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | no | `now()` |

Constraints and indexes

- `ck_subscription_payments_amount_nonnegative` - CHECK `amount >= 0 AND amount < 'Infinity'::numeric`.
- `ck_subscription_payments_currency_code` - CHECK `currency ~ '^[A-Z]{3}$'`.
- `ck_subscription_payments_paid_time` - CHECK `status <> 'completed' OR paid_at IS NOT NULL`.
- `ck_subscription_payments_status` - CHECK `status IN ('pending', 'completed', 'void')`.
- `fk_subscription_payments_owner_id_invoice_document_id_documents` - owner_id, invoice_document_id references documents.owner_id, documents.id. ON DELETE RESTRICT.
- `fk_subscription_payments_owner_id_subscription_id_currency_subscriptions` - owner_id, subscription_id, currency references subscriptions.owner_id, subscriptions.id, subscriptions.currency. ON DELETE RESTRICT.
- `fk_subscription_payments_owner_id_users` - owner_id references users.id. ON DELETE RESTRICT.
- `pk_subscription_payments` - Primary key on `id`.
- `uq_subscription_payments_owner_id_id` - Unique on `owner_id, id`.
- `uq_subscription_payments_owner_id_id_currency` - Unique on `owner_id, id, currency`.
- `uq_subscription_payments_owner_id_idempotency_key` - Unique on `owner_id, idempotency_key`.
- `ix_subscription_payments_cycle` - Index on `owner_id, subscription_id, occurrence_on`.
- `ix_subscription_payments_owner_page` - Index on `owner_id, created_at, id`.

### `expense_categories`

| Column | PostgreSQL type | Null | Default |
| --- | --- | --- | --- |
| `code` | `VARCHAR(48)` | no | ? |
| `label` | `VARCHAR(120)` | no | ? |
| `id` | `UUID` | no | `gen_random_uuid()` |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | no | `now()` |

Constraints and indexes

- `pk_expense_categories` - Primary key on `id`.
- `uq_expense_categories_code` - Unique on `code`.

### `expenses`

| Column | PostgreSQL type | Null | Default |
| --- | --- | --- | --- |
| `category_id` | `UUID` | no | ? |
| `invoice_document_id` | `UUID` | yes | ? |
| `bill_payment_id` | `UUID` | yes | ? |
| `subscription_payment_id` | `UUID` | yes | ? |
| `description_ciphertext` | `BYTEA` | yes | ? |
| `amount` | `NUMERIC(19, 4)` | no | ? |
| `currency` | `VARCHAR(3)` | no | ? |
| `occurred_on` | `DATE` | no | ? |
| `posting_key` | `UUID` | no | ? |
| `deleted_at` | `TIMESTAMP WITH TIME ZONE` | yes | ? |
| `owner_id` | `UUID` | no | ? |
| `id` | `UUID` | no | `gen_random_uuid()` |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | no | `now()` |

Constraints and indexes

- `ck_expenses_amount_nonnegative` - CHECK `amount >= 0 AND amount < 'Infinity'::numeric`.
- `ck_expenses_currency_code` - CHECK `currency ~ '^[A-Z]{3}$'`.
- `ck_expenses_one_payment` - CHECK `num_nonnulls(bill_payment_id,subscription_payment_id) <= 1`.
- `fk_expenses_category_id_expense_categories` - category_id references expense_categories.id. ON DELETE RESTRICT.
- `fk_expenses_owner_id_bill_payment_id_currency_bill_payments` - owner_id, bill_payment_id, currency references bill_payments.owner_id, bill_payments.id, bill_payments.currency. ON DELETE RESTRICT.
- `fk_expenses_owner_id_invoice_document_id_documents` - owner_id, invoice_document_id references documents.owner_id, documents.id. ON DELETE RESTRICT.
- `fk_expenses_owner_id_subscription_payment_id_currency_subscription_payments` - owner_id, subscription_payment_id, currency references subscription_payments.owner_id, subscription_payments.id, subscription_payments.currency. ON DELETE RESTRICT.
- `fk_expenses_owner_id_users` - owner_id references users.id. ON DELETE RESTRICT.
- `pk_expenses` - Primary key on `id`.
- `uq_expenses_owner_id_id` - Unique on `owner_id, id`.
- `uq_expenses_owner_id_posting_key` - Unique on `owner_id, posting_key`.
- `ix_expenses_analytics` - Index on `owner_id, currency, occurred_on` where `deleted_at IS NULL`.
- `ix_expenses_owner_page` - Index on `owner_id, created_at, id`.
- `uq_expenses_bill_payment` - Unique index on `owner_id, bill_payment_id` where `bill_payment_id IS NOT NULL`.
- `uq_expenses_invoice` - Unique index on `owner_id, invoice_document_id` where `invoice_document_id IS NOT NULL`.
- `uq_expenses_subscription_payment` - Unique index on `owner_id, subscription_payment_id` where `subscription_payment_id IS NOT NULL`.

## Reminders and execution

### `reminders`

| Column | PostgreSQL type | Null | Default |
| --- | --- | --- | --- |
| `label_ciphertext` | `BYTEA` | no | ? |
| `status` | `VARCHAR(48)` | no | `active` |
| `document_id` | `UUID` | yes | ? |
| `warranty_id` | `UUID` | yes | ? |
| `policy_id` | `UUID` | yes | ? |
| `bill_id` | `UUID` | yes | ? |
| `subscription_id` | `UUID` | yes | ? |
| `maintenance_id` | `UUID` | yes | ? |
| `cancelled_at` | `TIMESTAMP WITH TIME ZONE` | yes | ? |
| `owner_id` | `UUID` | no | ? |
| `id` | `UUID` | no | `gen_random_uuid()` |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | no | `now()` |

Constraints and indexes

- `ck_reminders_status` - CHECK `status IN ('active', 'paused', 'completed', 'cancelled')`.
- `ck_reminders_target` - CHECK `num_nonnulls(document_id,warranty_id,policy_id,bill_id,subscription_id,maintenance_id) <= 1`.
- `fk_reminders_owner_id_bill_id_bills` - owner_id, bill_id references bills.owner_id, bills.id. ON DELETE RESTRICT.
- `fk_reminders_owner_id_document_id_documents` - owner_id, document_id references documents.owner_id, documents.id. ON DELETE RESTRICT.
- `fk_reminders_owner_id_maintenance_id_maintenance_schedules` - owner_id, maintenance_id references maintenance_schedules.owner_id, maintenance_schedules.id. ON DELETE RESTRICT.
- `fk_reminders_owner_id_policy_id_insurance_policies` - owner_id, policy_id references insurance_policies.owner_id, insurance_policies.id. ON DELETE RESTRICT.
- `fk_reminders_owner_id_subscription_id_subscriptions` - owner_id, subscription_id references subscriptions.owner_id, subscriptions.id. ON DELETE RESTRICT.
- `fk_reminders_owner_id_users` - owner_id references users.id. ON DELETE RESTRICT.
- `fk_reminders_owner_id_warranty_id_warranties` - owner_id, warranty_id references warranties.owner_id, warranties.id. ON DELETE RESTRICT.
- `pk_reminders` - Primary key on `id`.
- `uq_reminders_owner_id_id` - Unique on `owner_id, id`.
- `ix_reminders_owner_page` - Index on `owner_id, created_at, id`.

### `reminder_rules`

| Column | PostgreSQL type | Null | Default |
| --- | --- | --- | --- |
| `reminder_id` | `UUID` | no | ? |
| `timezone` | `VARCHAR(64)` | no | ? |
| `recurrence_rule` | `VARCHAR(160)` | yes | ? |
| `anchor_at` | `TIMESTAMP WITH TIME ZONE` | no | ? |
| `lead_minutes` | `INTEGER` | no | `0` |
| `enabled` | `BOOLEAN` | no | `true` |
| `owner_id` | `UUID` | no | ? |
| `id` | `UUID` | no | `gen_random_uuid()` |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | no | `now()` |

Constraints and indexes

- `ck_reminder_rules_lead_minutes` - CHECK `lead_minutes >= 0`.
- `fk_reminder_rules_owner_id_reminder_id_reminders` - owner_id, reminder_id references reminders.owner_id, reminders.id. ON DELETE CASCADE.
- `fk_reminder_rules_owner_id_users` - owner_id references users.id. ON DELETE RESTRICT.
- `pk_reminder_rules` - Primary key on `id`.
- `uq_reminder_rules_owner_id_id` - Unique on `owner_id, id`.
- `ix_reminder_rules_owner_page` - Index on `owner_id, created_at, id`.
- `ix_reminder_rules_reminder` - Index on `owner_id, reminder_id`.

### `reminder_occurrences`

| Column | PostgreSQL type | Null | Default |
| --- | --- | --- | --- |
| `rule_id` | `UUID` | no | ? |
| `scheduled_at` | `TIMESTAMP WITH TIME ZONE` | no | ? |
| `available_at` | `TIMESTAMP WITH TIME ZONE` | no | ? |
| `status` | `VARCHAR(48)` | no | `pending` |
| `snoozed_until` | `TIMESTAMP WITH TIME ZONE` | yes | ? |
| `dismissed_at` | `TIMESTAMP WITH TIME ZONE` | yes | ? |
| `completed_at` | `TIMESTAMP WITH TIME ZONE` | yes | ? |
| `owner_id` | `UUID` | no | ? |
| `id` | `UUID` | no | `gen_random_uuid()` |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | no | `now()` |

Constraints and indexes

- `ck_reminder_occurrences_completion_state` - CHECK `status <> 'completed' OR completed_at IS NOT NULL`.
- `ck_reminder_occurrences_dismissal_state` - CHECK `status <> 'dismissed' OR dismissed_at IS NOT NULL`.
- `ck_reminder_occurrences_snooze_state` - CHECK `status <> 'snoozed' OR snoozed_until IS NOT NULL`.
- `ck_reminder_occurrences_status` - CHECK `status IN ('pending', 'snoozed', 'completed', 'dismissed', 'cancelled')`.
- `fk_reminder_occurrences_owner_id_rule_id_reminder_rules` - owner_id, rule_id references reminder_rules.owner_id, reminder_rules.id. ON DELETE CASCADE.
- `fk_reminder_occurrences_owner_id_users` - owner_id references users.id. ON DELETE RESTRICT.
- `pk_reminder_occurrences` - Primary key on `id`.
- `uq_reminder_occurrences_owner_id_id` - Unique on `owner_id, id`.
- `uq_reminder_occurrences_rule_id_scheduled_at` - Unique on `rule_id, scheduled_at`.
- `ix_reminder_occurrences_due` - Index on `available_at` where `status IN ('pending','snoozed')`.
- `ix_reminder_occurrences_owner_page` - Index on `owner_id, created_at, id`.

### `notification_channels`

| Column | PostgreSQL type | Null | Default |
| --- | --- | --- | --- |
| `code` | `VARCHAR(48)` | no | ? |
| `label` | `VARCHAR(120)` | no | ? |
| `id` | `UUID` | no | `gen_random_uuid()` |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | no | `now()` |

Constraints and indexes

- `pk_notification_channels` - Primary key on `id`.
- `uq_notification_channels_code` - Unique on `code`.

### `notifications`

| Column | PostgreSQL type | Null | Default |
| --- | --- | --- | --- |
| `occurrence_id` | `UUID` | yes | ? |
| `channel_id` | `UUID` | no | ? |
| `notification_type` | `VARCHAR(48)` | no | ? |
| `payload_ciphertext` | `BYTEA` | yes | ? |
| `read_at` | `TIMESTAMP WITH TIME ZONE` | yes | ? |
| `delivered_at` | `TIMESTAMP WITH TIME ZONE` | yes | ? |
| `dedupe_key` | `UUID` | no | ? |
| `owner_id` | `UUID` | no | ? |
| `id` | `UUID` | no | `gen_random_uuid()` |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | no | `now()` |

Constraints and indexes

- `ck_notifications_read_at_order` - CHECK `read_at >= created_at`.
- `fk_notifications_channel_id_notification_channels` - channel_id references notification_channels.id. ON DELETE RESTRICT.
- `fk_notifications_owner_id_occurrence_id_reminder_occurrences` - owner_id, occurrence_id references reminder_occurrences.owner_id, reminder_occurrences.id. ON DELETE RESTRICT.
- `fk_notifications_owner_id_users` - owner_id references users.id. ON DELETE RESTRICT.
- `pk_notifications` - Primary key on `id`.
- `uq_notifications_owner_id_dedupe_key` - Unique on `owner_id, dedupe_key`.
- `uq_notifications_owner_id_id` - Unique on `owner_id, id`.
- `ix_notifications_owner_page` - Index on `owner_id, created_at, id`.
- `ix_notifications_unread` - Index on `owner_id, created_at, id` where `read_at IS NULL`.
- `uq_notifications_occurrence_channel` - Unique index on `occurrence_id, channel_id` where `occurrence_id IS NOT NULL`.

### `notification_preferences`

| Column | PostgreSQL type | Null | Default |
| --- | --- | --- | --- |
| `channel_id` | `UUID` | no | ? |
| `notification_type` | `VARCHAR(48)` | no | ? |
| `enabled` | `BOOLEAN` | no | `true` |
| `owner_id` | `UUID` | no | ? |
| `id` | `UUID` | no | `gen_random_uuid()` |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | no | `now()` |

Constraints and indexes

- `fk_notification_preferences_channel_id_notification_channels` - channel_id references notification_channels.id. ON DELETE RESTRICT.
- `fk_notification_preferences_owner_id_users` - owner_id references users.id. ON DELETE RESTRICT.
- `pk_notification_preferences` - Primary key on `id`.
- `uq_notification_preferences_owner_id_channel_id_notification_type` - Unique on `owner_id, channel_id, notification_type`.
- `uq_notification_preferences_owner_id_id` - Unique on `owner_id, id`.
- `ix_notification_preferences_owner_page` - Index on `owner_id, created_at, id`.

### `notification_delivery_attempts`

| Column | PostgreSQL type | Null | Default |
| --- | --- | --- | --- |
| `notification_id` | `UUID` | no | ? |
| `attempt_number` | `INTEGER` | no | ? |
| `status` | `VARCHAR(48)` | no | `pending` |
| `available_at` | `TIMESTAMP WITH TIME ZONE` | no | `now()` |
| `attempted_at` | `TIMESTAMP WITH TIME ZONE` | yes | ? |
| `failure_code` | `VARCHAR(48)` | yes | ? |
| `provider_idempotency_key` | `UUID` | no | ? |
| `owner_id` | `UUID` | no | ? |
| `id` | `UUID` | no | `gen_random_uuid()` |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | no | `now()` |

Constraints and indexes

- `ck_notification_delivery_attempts_attempt_number_positive` - CHECK `attempt_number > 0`.
- `ck_notification_delivery_attempts_failure_code_machine` - CHECK `failure_code ~ '^[a-z][a-z0-9_]{0,47}$'`.
- `ck_notification_delivery_attempts_status` - CHECK `status IN ('pending', 'sending', 'delivered', 'failed', 'retry')`.
- `fk_notification_delivery_attempts_owner_id_notification_id_notifications` - owner_id, notification_id references notifications.owner_id, notifications.id. ON DELETE CASCADE.
- `fk_notification_delivery_attempts_owner_id_users` - owner_id references users.id. ON DELETE RESTRICT.
- `pk_notification_delivery_attempts` - Primary key on `id`.
- `uq_notification_delivery_attempts_notification_id_attempt_number` - Unique on `notification_id, attempt_number`.
- `uq_notification_delivery_attempts_owner_id_id` - Unique on `owner_id, id`.
- `uq_notification_delivery_attempts_provider_idempotency_key` - Unique on `provider_idempotency_key`.
- `ix_notification_delivery_attempts_owner_page` - Index on `owner_id, created_at, id`.
- `ix_notification_delivery_attempts_retry` - Index on `available_at` where `status IN ('pending','retry')`.

### `background_jobs`

| Column | PostgreSQL type | Null | Default |
| --- | --- | --- | --- |
| `occurrence_id` | `UUID` | yes | ? |
| `ocr_job_id` | `UUID` | yes | ? |
| `kind` | `VARCHAR(48)` | no | ? |
| `status` | `VARCHAR(48)` | no | `queued` |
| `idempotency_key` | `UUID` | no | ? |
| `due_at` | `TIMESTAMP WITH TIME ZONE` | no | ? |
| `attempt_count` | `INTEGER` | no | `0` |
| `max_attempts` | `INTEGER` | no | `3` |
| `lease_until` | `TIMESTAMP WITH TIME ZONE` | yes | ? |
| `claim_token` | `UUID` | yes | ? |
| `last_failure_code` | `VARCHAR(48)` | yes | ? |
| `owner_id` | `UUID` | no | ? |
| `id` | `UUID` | no | `gen_random_uuid()` |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | no | `now()` |

Constraints and indexes

- `ck_background_jobs_attempts` - CHECK `max_attempts > 0 AND attempt_count BETWEEN 0 AND max_attempts`.
- `ck_background_jobs_last_failure_code_machine` - CHECK `last_failure_code ~ '^[a-z][a-z0-9_]{0,47}$'`.
- `ck_background_jobs_lease_until_pair` - CHECK `(lease_until IS NULL) = (claim_token IS NULL)`.
- `ck_background_jobs_one_target` - CHECK `num_nonnulls(occurrence_id,ocr_job_id) <= 1`.
- `ck_background_jobs_status` - CHECK `status IN ('queued', 'running', 'retry', 'completed', 'failed', 'cancelled')`.
- `fk_background_jobs_owner_id_occurrence_id_reminder_occurrences` - owner_id, occurrence_id references reminder_occurrences.owner_id, reminder_occurrences.id. ON DELETE RESTRICT.
- `fk_background_jobs_owner_id_ocr_job_id_ocr_jobs` - owner_id, ocr_job_id references ocr_jobs.owner_id, ocr_jobs.id. ON DELETE RESTRICT.
- `fk_background_jobs_owner_id_users` - owner_id references users.id. ON DELETE RESTRICT.
- `pk_background_jobs` - Primary key on `id`.
- `uq_background_jobs_owner_id_id` - Unique on `owner_id, id`.
- `uq_background_jobs_owner_id_idempotency_key` - Unique on `owner_id, idempotency_key`.
- `ix_background_jobs_due` - Index on `status, due_at`.
- `ix_background_jobs_lease` - Index on `lease_until` where `status = 'running'`.
- `ix_background_jobs_owner_page` - Index on `owner_id, created_at, id`.

### `job_execution_ledger`

| Column | PostgreSQL type | Null | Default |
| --- | --- | --- | --- |
| `job_id` | `UUID` | no | ? |
| `execution_key` | `UUID` | no | ? |
| `attempt_number` | `INTEGER` | no | ? |
| `status` | `VARCHAR(48)` | no | ? |
| `started_at` | `TIMESTAMP WITH TIME ZONE` | no | `now()` |
| `ended_at` | `TIMESTAMP WITH TIME ZONE` | yes | ? |
| `failure_code` | `VARCHAR(48)` | yes | ? |
| `owner_id` | `UUID` | no | ? |
| `id` | `UUID` | no | `gen_random_uuid()` |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | no | `now()` |

Constraints and indexes

- `ck_job_execution_ledger_attempt_number_positive` - CHECK `attempt_number > 0`.
- `ck_job_execution_ledger_ended_at_order` - CHECK `ended_at >= started_at`.
- `ck_job_execution_ledger_failure_code_machine` - CHECK `failure_code ~ '^[a-z][a-z0-9_]{0,47}$'`.
- `ck_job_execution_ledger_status` - CHECK `status IN ('running', 'completed', 'failed', 'expired')`.
- `fk_job_execution_ledger_owner_id_job_id_background_jobs` - owner_id, job_id references background_jobs.owner_id, background_jobs.id. ON DELETE CASCADE.
- `fk_job_execution_ledger_owner_id_users` - owner_id references users.id. ON DELETE RESTRICT.
- `pk_job_execution_ledger` - Primary key on `id`.
- `uq_job_execution_ledger_execution_key` - Unique on `execution_key`.
- `uq_job_execution_ledger_job_id_attempt_number` - Unique on `job_id, attempt_number`.
- `uq_job_execution_ledger_owner_id_id` - Unique on `owner_id, id`.
- `ix_job_execution_ledger_owner_page` - Index on `owner_id, created_at, id`.
- `uq_job_execution_ledger_completed_once` - Unique index on `job_id` where `status = 'completed'`.

### `scheduler_jobs`

| Column | PostgreSQL type | Null | Default |
| --- | --- | --- | --- |
| `id` | `VARCHAR(191)` | no | ? |
| `next_run_time` | `FLOAT(25)` | yes | ? |
| `job_state` | `BYTEA` | no | ? |

Constraints and indexes

- `pk_scheduler_jobs` - Primary key on `id`.
- `ix_scheduler_jobs_next_run_time` - Index on `next_run_time`.

## Secure sharing

### `shared_links`

| Column | PostgreSQL type | Null | Default |
| --- | --- | --- | --- |
| `document_id` | `UUID` | no | ? |
| `token_digest` | `BYTEA` | no | ? |
| `access_password_hash` | `VARCHAR(160)` | yes | ? |
| `permission` | `VARCHAR(48)` | no | `view` |
| `expires_at` | `TIMESTAMP WITH TIME ZONE` | no | ? |
| `max_access_count` | `INTEGER` | yes | ? |
| `access_count` | `INTEGER` | no | `0` |
| `last_access_at` | `TIMESTAMP WITH TIME ZONE` | yes | ? |
| `revoked_at` | `TIMESTAMP WITH TIME ZONE` | yes | ? |
| `owner_id` | `UUID` | no | ? |
| `id` | `UUID` | no | `gen_random_uuid()` |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | no | `now()` |

Constraints and indexes

- `ck_shared_links_access_limit` - CHECK `access_count >= 0 AND (max_access_count IS NULL OR (max_access_count > 0 AND access_count <= max_access_count))`.
- `ck_shared_links_expiry` - CHECK `expires_at > created_at`.
- `ck_shared_links_password_hash` - CHECK `access_password_hash IS NULL OR access_password_hash LIKE '$argon2id$%'`.
- `ck_shared_links_permission` - CHECK `permission IN ('view', 'download')`.
- `ck_shared_links_token_digest_length` - CHECK `octet_length(token_digest) = 32`.
- `fk_shared_links_owner_id_document_id_documents` - owner_id, document_id references documents.owner_id, documents.id. ON DELETE RESTRICT.
- `fk_shared_links_owner_id_users` - owner_id references users.id. ON DELETE RESTRICT.
- `pk_shared_links` - Primary key on `id`.
- `uq_shared_links_owner_id_id` - Unique on `owner_id, id`.
- `uq_shared_links_token_digest` - Unique on `token_digest`.
- `ix_shared_links_document` - Index on `owner_id, document_id`.
- `ix_shared_links_owner_page` - Index on `owner_id, created_at, id`.

### `document_access_grants`

| Column | PostgreSQL type | Null | Default |
| --- | --- | --- | --- |
| `document_id` | `UUID` | no | ? |
| `recipient_id` | `UUID` | no | ? |
| `permission` | `VARCHAR(48)` | no | `view` |
| `expires_at` | `TIMESTAMP WITH TIME ZONE` | yes | ? |
| `revoked_at` | `TIMESTAMP WITH TIME ZONE` | yes | ? |
| `owner_id` | `UUID` | no | ? |
| `id` | `UUID` | no | `gen_random_uuid()` |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | no | `now()` |

Constraints and indexes

- `ck_document_access_grants_expiry` - CHECK `expires_at IS NULL OR expires_at > created_at`.
- `ck_document_access_grants_not_owner` - CHECK `recipient_id <> owner_id`.
- `ck_document_access_grants_permission` - CHECK `permission IN ('view', 'download')`.
- `fk_document_access_grants_owner_id_document_id_documents` - owner_id, document_id references documents.owner_id, documents.id. ON DELETE RESTRICT.
- `fk_document_access_grants_owner_id_users` - owner_id references users.id. ON DELETE RESTRICT.
- `fk_document_access_grants_recipient_id_users` - recipient_id references users.id. ON DELETE RESTRICT.
- `pk_document_access_grants` - Primary key on `id`.
- `uq_document_access_grants_owner_id_id` - Unique on `owner_id, id`.
- `ix_document_access_grants_owner_page` - Index on `owner_id, created_at, id`.
- `ix_document_access_grants_recipient` - Index on `recipient_id, created_at`.
- `uq_document_access_grants_active` - Unique index on `document_id, recipient_id` where `revoked_at IS NULL`.

### `share_access_events`

| Column | PostgreSQL type | Null | Default |
| --- | --- | --- | --- |
| `shared_link_id` | `UUID` | yes | ? |
| `grant_id` | `UUID` | yes | ? |
| `actor_id` | `UUID` | yes | ? |
| `action` | `VARCHAR(48)` | no | ? |
| `outcome` | `VARCHAR(48)` | no | ? |
| `owner_id` | `UUID` | no | ? |
| `id` | `UUID` | no | `gen_random_uuid()` |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | no | `now()` |

Constraints and indexes

- `ck_share_access_events_action` - CHECK `action IN ('view', 'download')`.
- `ck_share_access_events_one_source` - CHECK `num_nonnulls(shared_link_id,grant_id) = 1`.
- `ck_share_access_events_outcome` - CHECK `outcome IN ('granted', 'denied')`.
- `fk_share_access_events_actor_id_users` - actor_id references users.id. ON DELETE SET NULL.
- `fk_share_access_events_owner_id_grant_id_document_access_grants` - owner_id, grant_id references document_access_grants.owner_id, document_access_grants.id. ON DELETE RESTRICT.
- `fk_share_access_events_owner_id_shared_link_id_shared_links` - owner_id, shared_link_id references shared_links.owner_id, shared_links.id. ON DELETE RESTRICT.
- `fk_share_access_events_owner_id_users` - owner_id references users.id. ON DELETE RESTRICT.
- `pk_share_access_events` - Primary key on `id`.
- `uq_share_access_events_owner_id_id` - Unique on `owner_id, id`.
- `ix_share_access_events_grant` - Index on `owner_id, grant_id`.
- `ix_share_access_events_link` - Index on `owner_id, shared_link_id`.
- `ix_share_access_events_owner_page` - Index on `owner_id, created_at, id`.

## Advanced operations

### `document_health_checks`

| Column | PostgreSQL type | Null | Default |
| --- | --- | --- | --- |
| `version_id` | `UUID` | no | ? |
| `check_kind` | `VARCHAR(48)` | no | ? |
| `status` | `VARCHAR(48)` | no | ? |
| `evidence_ciphertext` | `BYTEA` | yes | ? |
| `checked_at` | `TIMESTAMP WITH TIME ZONE` | no | `now()` |
| `owner_id` | `UUID` | no | ? |
| `id` | `UUID` | no | `gen_random_uuid()` |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | no | `now()` |

Constraints and indexes

- `ck_document_health_checks_check_kind_machine` - CHECK `check_kind ~ '^[a-z][a-z0-9_]{0,47}$'`.
- `ck_document_health_checks_status` - CHECK `status IN ('passed', 'failed', 'skipped')`.
- `fk_document_health_checks_owner_id_users` - owner_id references users.id. ON DELETE RESTRICT.
- `fk_document_health_checks_owner_id_version_id_document_versions` - owner_id, version_id references document_versions.owner_id, document_versions.id. ON DELETE CASCADE.
- `pk_document_health_checks` - Primary key on `id`.
- `uq_document_health_checks_owner_id_id` - Unique on `owner_id, id`.
- `ix_document_health_checks_owner_page` - Index on `owner_id, created_at, id`.
- `ix_document_health_checks_version` - Index on `owner_id, version_id, checked_at`.

### `sensitive_information_detections`

| Column | PostgreSQL type | Null | Default |
| --- | --- | --- | --- |
| `version_id` | `UUID` | no | ? |
| `finding_type` | `VARCHAR(48)` | no | ? |
| `detection_version` | `VARCHAR(48)` | no | ? |
| `count` | `INTEGER` | no | ? |
| `confidence` | `NUMERIC(5, 4)` | yes | ? |
| `findings_ciphertext` | `BYTEA` | yes | ? |
| `review_status` | `VARCHAR(48)` | no | `pending` |
| `owner_id` | `UUID` | no | ? |
| `id` | `UUID` | no | `gen_random_uuid()` |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | no | `now()` |

Constraints and indexes

- `ck_sensitive_information_detections_confidence` - CHECK `confidence BETWEEN 0 AND 1`.
- `ck_sensitive_information_detections_count_positive` - CHECK `count > 0`.
- `ck_sensitive_information_detections_finding_type_machine` - CHECK `finding_type ~ '^[a-z][a-z0-9_]{0,47}$'`.
- `ck_sensitive_information_detections_review_status` - CHECK `review_status IN ('pending', 'verified', 'dismissed')`.
- `fk_sensitive_information_detections_owner_id_users` - owner_id references users.id. ON DELETE RESTRICT.
- `fk_sensitive_information_detections_owner_id_version_id_document_versions` - owner_id, version_id references document_versions.owner_id, document_versions.id. ON DELETE CASCADE.
- `pk_sensitive_information_detections` - Primary key on `id`.
- `uq_sensitive_information_detections_owner_id_id` - Unique on `owner_id, id`.
- `uq_sensitive_information_detections_version_id_detection_version_finding_type` - Unique on `version_id, detection_version, finding_type`.
- `ix_sensitive_information_detections_owner_page` - Index on `owner_id, created_at, id`.

### `document_redaction_jobs`

| Column | PostgreSQL type | Null | Default |
| --- | --- | --- | --- |
| `source_version_id` | `UUID` | no | ? |
| `result_version_id` | `UUID` | yes | ? |
| `instructions_ciphertext` | `BYTEA` | no | ? |
| `status` | `VARCHAR(48)` | no | `queued` |
| `completed_at` | `TIMESTAMP WITH TIME ZONE` | yes | ? |
| `failure_code` | `VARCHAR(48)` | yes | ? |
| `owner_id` | `UUID` | no | ? |
| `id` | `UUID` | no | `gen_random_uuid()` |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | no | `now()` |

Constraints and indexes

- `ck_document_redaction_jobs_completion` - CHECK `status <> 'completed' OR (result_version_id IS NOT NULL AND completed_at IS NOT NULL)`.
- `ck_document_redaction_jobs_failure_code_machine` - CHECK `failure_code ~ '^[a-z][a-z0-9_]{0,47}$'`.
- `ck_document_redaction_jobs_independent_result` - CHECK `result_version_id IS NULL OR result_version_id <> source_version_id`.
- `ck_document_redaction_jobs_status` - CHECK `status IN ('queued', 'running', 'completed', 'failed', 'cancelled')`.
- `fk_document_redaction_jobs_owner_id_result_version_id_document_versions` - owner_id, result_version_id references document_versions.owner_id, document_versions.id. ON DELETE RESTRICT.
- `fk_document_redaction_jobs_owner_id_source_version_id_document_versions` - owner_id, source_version_id references document_versions.owner_id, document_versions.id. ON DELETE RESTRICT.
- `fk_document_redaction_jobs_owner_id_users` - owner_id references users.id. ON DELETE RESTRICT.
- `pk_document_redaction_jobs` - Primary key on `id`.
- `uq_document_redaction_jobs_owner_id_id` - Unique on `owner_id, id`.
- `uq_document_redaction_jobs_result_version_id` - Unique on `result_version_id`.
- `ix_document_redaction_jobs_owner_page` - Index on `owner_id, created_at, id`.
- `ix_document_redaction_jobs_source` - Index on `owner_id, source_version_id`.

### `emergency_access_grants`

| Column | PostgreSQL type | Null | Default |
| --- | --- | --- | --- |
| `grantee_id` | `UUID` | no | ? |
| `document_id` | `UUID` | no | ? |
| `permission` | `VARCHAR(48)` | no | `view` |
| `wait_seconds` | `INTEGER` | no | `0` |
| `authorized_at` | `TIMESTAMP WITH TIME ZONE` | no | ? |
| `expires_at` | `TIMESTAMP WITH TIME ZONE` | yes | ? |
| `revoked_at` | `TIMESTAMP WITH TIME ZONE` | yes | ? |
| `owner_id` | `UUID` | no | ? |
| `id` | `UUID` | no | `gen_random_uuid()` |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | no | `now()` |

Constraints and indexes

- `ck_emergency_access_grants_expiry` - CHECK `expires_at IS NULL OR expires_at > authorized_at`.
- `ck_emergency_access_grants_not_owner` - CHECK `grantee_id <> owner_id`.
- `ck_emergency_access_grants_permission` - CHECK `permission IN ('view', 'download')`.
- `ck_emergency_access_grants_waiting_period` - CHECK `wait_seconds >= 0`.
- `fk_emergency_access_grants_grantee_id_users` - grantee_id references users.id. ON DELETE RESTRICT.
- `fk_emergency_access_grants_owner_id_document_id_documents` - owner_id, document_id references documents.owner_id, documents.id. ON DELETE RESTRICT.
- `fk_emergency_access_grants_owner_id_users` - owner_id references users.id. ON DELETE RESTRICT.
- `pk_emergency_access_grants` - Primary key on `id`.
- `uq_emergency_access_grants_owner_id_id` - Unique on `owner_id, id`.
- `uq_emergency_access_grants_owner_id_id_grantee_id` - Unique on `owner_id, id, grantee_id`.
- `ix_emergency_access_grants_grantee` - Index on `grantee_id, created_at`.
- `ix_emergency_access_grants_owner_page` - Index on `owner_id, created_at, id`.

### `emergency_access_requests`

| Column | PostgreSQL type | Null | Default |
| --- | --- | --- | --- |
| `grant_id` | `UUID` | no | ? |
| `requester_id` | `UUID` | no | ? |
| `status` | `VARCHAR(48)` | no | `pending` |
| `eligible_at` | `TIMESTAMP WITH TIME ZONE` | no | ? |
| `expires_at` | `TIMESTAMP WITH TIME ZONE` | no | ? |
| `reviewed_at` | `TIMESTAMP WITH TIME ZONE` | yes | ? |
| `reviewed_by_id` | `UUID` | yes | ? |
| `revoked_at` | `TIMESTAMP WITH TIME ZONE` | yes | ? |
| `owner_id` | `UUID` | no | ? |
| `id` | `UUID` | no | `gen_random_uuid()` |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | no | `now()` |

Constraints and indexes

- `ck_emergency_access_requests_explicit_approval` - CHECK `status <> 'approved' OR (reviewed_by_id IS NOT NULL AND reviewed_by_id <> requester_id AND reviewed_at >= eligible_at AND reviewed_at < expires_at AND revoked_at IS NULL)`.
- `ck_emergency_access_requests_reviewed_at_pair` - CHECK `(reviewed_at IS NULL) = (reviewed_by_id IS NULL)`.
- `ck_emergency_access_requests_status` - CHECK `status IN ('pending', 'approved', 'denied', 'revoked', 'expired')`.
- `ck_emergency_access_requests_window` - CHECK `eligible_at >= created_at AND expires_at > eligible_at`.
- `fk_emergency_access_requests_owner_id_grant_id_requester_id_emergency_access_grants` - owner_id, grant_id, requester_id references emergency_access_grants.owner_id, emergency_access_grants.id, emergency_access_grants.grantee_id. ON DELETE RESTRICT.
- `fk_emergency_access_requests_owner_id_users` - owner_id references users.id. ON DELETE RESTRICT.
- `fk_emergency_access_requests_reviewed_by_id_users` - reviewed_by_id references users.id. ON DELETE RESTRICT.
- `pk_emergency_access_requests` - Primary key on `id`.
- `uq_emergency_access_requests_owner_id_id` - Unique on `owner_id, id`.
- `ix_emergency_access_requests_owner_page` - Index on `owner_id, created_at, id`.
- `uq_emergency_access_requests_pending` - Unique index on `grant_id` where `status = 'pending'`.

### `backup_metadata`

| Column | PostgreSQL type | Null | Default |
| --- | --- | --- | --- |
| `storage_object_id` | `UUID` | no | ? |
| `format_version` | `INTEGER` | no | ? |
| `bytes_total` | `BIGINT` | no | ? |
| `algorithm` | `VARCHAR(48)` | no | `AES-256-GCM` |
| `key_provider_ref` | `VARCHAR(160)` | no | ? |
| `key_version` | `VARCHAR(48)` | no | ? |
| `expires_at` | `TIMESTAMP WITH TIME ZONE` | yes | ? |
| `verified_at` | `TIMESTAMP WITH TIME ZONE` | yes | ? |
| `deleted_at` | `TIMESTAMP WITH TIME ZONE` | yes | ? |
| `owner_id` | `UUID` | no | ? |
| `id` | `UUID` | no | `gen_random_uuid()` |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | no | `now()` |

Constraints and indexes

- `ck_backup_metadata_algorithm` - CHECK `algorithm IN ('AES-256-GCM')`.
- `ck_backup_metadata_bytes_total_positive` - CHECK `bytes_total > 0`.
- `ck_backup_metadata_format_version_positive` - CHECK `format_version > 0`.
- `fk_backup_metadata_owner_id_users` - owner_id references users.id. ON DELETE RESTRICT.
- `pk_backup_metadata` - Primary key on `id`.
- `uq_backup_metadata_owner_id_id` - Unique on `owner_id, id`.
- `uq_backup_metadata_storage_object_id` - Unique on `storage_object_id`.
- `ix_backup_metadata_expiry` - Index on `expires_at` where `deleted_at IS NULL`.
- `ix_backup_metadata_owner_page` - Index on `owner_id, created_at, id`.

### `security_events`

| Column | PostgreSQL type | Null | Default |
| --- | --- | --- | --- |
| `subject_id` | `UUID` | yes | ? |
| `event_code` | `VARCHAR(48)` | no | ? |
| `outcome` | `VARCHAR(48)` | no | ? |
| `severity` | `VARCHAR(48)` | no | ? |
| `request_id` | `UUID` | yes | ? |
| `id` | `UUID` | no | `gen_random_uuid()` |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | no | `now()` |

Constraints and indexes

- `ck_security_events_event_code_machine` - CHECK `event_code ~ '^[a-z][a-z0-9_]{0,47}$'`.
- `ck_security_events_outcome` - CHECK `outcome IN ('allowed', 'denied', 'failed', 'observed')`.
- `ck_security_events_severity` - CHECK `severity IN ('info', 'warning', 'critical')`.
- `fk_security_events_subject_id_users` - subject_id references users.id. ON DELETE SET NULL.
- `pk_security_events` - Primary key on `id`.
- `ix_security_events_retention` - Index on `created_at, id`.
- `ix_security_events_subject` - Index on `subject_id, created_at`.

### `audit_logs`

| Column | PostgreSQL type | Null | Default |
| --- | --- | --- | --- |
| `actor_id` | `UUID` | yes | ? |
| `subject_id` | `UUID` | yes | ? |
| `resource_id` | `UUID` | yes | ? |
| `resource_kind` | `VARCHAR(48)` | no | ? |
| `event_code` | `VARCHAR(48)` | no | ? |
| `outcome` | `VARCHAR(48)` | no | ? |
| `request_id` | `UUID` | yes | ? |
| `id` | `UUID` | no | `gen_random_uuid()` |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | no | `now()` |

Constraints and indexes

- `ck_audit_logs_event_code_machine` - CHECK `event_code ~ '^[a-z][a-z0-9_]{0,47}$'`.
- `ck_audit_logs_outcome` - CHECK `outcome IN ('allowed', 'denied', 'failed')`.
- `ck_audit_logs_resource_kind_machine` - CHECK `resource_kind ~ '^[a-z][a-z0-9_]{0,47}$'`.
- `fk_audit_logs_actor_id_users` - actor_id references users.id. ON DELETE SET NULL.
- `fk_audit_logs_subject_id_users` - subject_id references users.id. ON DELETE SET NULL.
- `pk_audit_logs` - Primary key on `id`.
- `ix_audit_logs_retention` - Index on `created_at, id`.
- `ix_audit_logs_subject` - Index on `subject_id, created_at`.

## Phase 03

Revision `20261212_02` adds authentication state and persistent rate buckets. After upgrade the intended schema contains 66 application tables plus Alembic tracking. Review `backend/app/models/authentication.py` and the revision for definitions and grants.

## Phase 04

Revision `20261212_03` adds `encryption_status` and `ciphertext_size` to `document_versions`. Legacy rows are preserved. New v1 rows start pending and become available after ciphertext publication. Existing `document_version_keys` stores provider reference, version and authenticated wrapped DEKs.

## Phase 05

Revision `20261212_04` adds encrypted document details and version notes, document date and version scan status. Existing category IDs are preserved. Additional category reference codes are seeded idempotently.
