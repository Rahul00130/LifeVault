"""Native PostgreSQL schema and runtime grants."""

from alembic import op
from sqlalchemy import text

revision = "20261211_01"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE lifevault.asset_categories (
            code VARCHAR(48) NOT NULL,
            label VARCHAR(120) NOT NULL,
            id UUID DEFAULT gen_random_uuid() NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            CONSTRAINT pk_asset_categories PRIMARY KEY (id),
            CONSTRAINT uq_asset_categories_code UNIQUE (code)
        )
    """)

    op.execute("""
        CREATE TABLE lifevault.bill_categories (
            code VARCHAR(48) NOT NULL,
            label VARCHAR(120) NOT NULL,
            id UUID DEFAULT gen_random_uuid() NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            CONSTRAINT pk_bill_categories PRIMARY KEY (id),
            CONSTRAINT uq_bill_categories_code UNIQUE (code)
        )
    """)

    op.execute("""
        CREATE TABLE lifevault.categories (
            code VARCHAR(48) NOT NULL,
            label VARCHAR(120) NOT NULL,
            id UUID DEFAULT gen_random_uuid() NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            CONSTRAINT pk_categories PRIMARY KEY (id),
            CONSTRAINT uq_categories_code UNIQUE (code)
        )
    """)

    op.execute("""
        CREATE TABLE lifevault.expense_categories (
            code VARCHAR(48) NOT NULL,
            label VARCHAR(120) NOT NULL,
            id UUID DEFAULT gen_random_uuid() NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            CONSTRAINT pk_expense_categories PRIMARY KEY (id),
            CONSTRAINT uq_expense_categories_code UNIQUE (code)
        )
    """)

    op.execute("""
        CREATE TABLE lifevault.insurance_types (
            code VARCHAR(48) NOT NULL,
            label VARCHAR(120) NOT NULL,
            id UUID DEFAULT gen_random_uuid() NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            CONSTRAINT pk_insurance_types PRIMARY KEY (id),
            CONSTRAINT uq_insurance_types_code UNIQUE (code)
        )
    """)

    op.execute("""
        CREATE TABLE lifevault.notification_channels (
            code VARCHAR(48) NOT NULL,
            label VARCHAR(120) NOT NULL,
            id UUID DEFAULT gen_random_uuid() NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            CONSTRAINT pk_notification_channels PRIMARY KEY (id),
            CONSTRAINT uq_notification_channels_code UNIQUE (code)
        )
    """)

    op.execute("""
        CREATE TABLE lifevault.roles (
            code VARCHAR(48) NOT NULL,
            label VARCHAR(120) NOT NULL,
            id UUID DEFAULT gen_random_uuid() NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            CONSTRAINT pk_roles PRIMARY KEY (id),
            CONSTRAINT uq_roles_code UNIQUE (code)
        )
    """)

    op.execute("""
        CREATE TABLE lifevault.scheduler_jobs (
            id VARCHAR(191) NOT NULL,
            next_run_time FLOAT(25),
            job_state BYTEA NOT NULL,
            CONSTRAINT pk_scheduler_jobs PRIMARY KEY (id)
        )
    """)
    op.execute('CREATE INDEX ix_scheduler_jobs_next_run_time ON lifevault.scheduler_jobs (next_run_time)')

    op.execute("""
        CREATE TABLE lifevault.users (
            email_normalized VARCHAR(320) NOT NULL,
            password_hash VARCHAR(160) NOT NULL,
            status VARCHAR(48) DEFAULT 'pending' NOT NULL,
            email_verified_at TIMESTAMP WITH TIME ZONE,
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            last_login_at TIMESTAMP WITH TIME ZONE,
            deleted_at TIMESTAMP WITH TIME ZONE,
            id UUID DEFAULT gen_random_uuid() NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            CONSTRAINT pk_users PRIMARY KEY (id),
            CONSTRAINT uq_users_email_normalized UNIQUE (email_normalized),
            CONSTRAINT ck_users_email_normalized CHECK (email_normalized = lower(btrim(email_normalized)) AND position('@' in email_normalized) > 1),
            CONSTRAINT ck_users_argon2id CHECK (password_hash LIKE '$argon2id$%'),
            CONSTRAINT ck_users_status CHECK (status IN ('pending', 'active', 'suspended', 'deleted')),
            CONSTRAINT ck_users_deleted_state CHECK ((status = 'deleted') = (deleted_at IS NOT NULL))
        )
    """)

    op.execute("""
        CREATE TABLE lifevault.assets (
            category_id UUID,
            name_ciphertext BYTEA NOT NULL,
            manufacturer_ciphertext BYTEA,
            model_ciphertext BYTEA,
            serial_ciphertext BYTEA,
            merchant_ciphertext BYTEA,
            purchased_on DATE,
            purchase_price NUMERIC(19, 4),
            currency VARCHAR(3),
            status VARCHAR(48) DEFAULT 'active' NOT NULL,
            disposed_on DATE,
            replacement_asset_id UUID,
            deleted_at TIMESTAMP WITH TIME ZONE,
            owner_id UUID NOT NULL,
            id UUID DEFAULT gen_random_uuid() NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            CONSTRAINT pk_assets PRIMARY KEY (id),
            CONSTRAINT uq_assets_owner_id_id UNIQUE (owner_id, id),
            CONSTRAINT fk_assets_category_id_asset_categories FOREIGN KEY(category_id) REFERENCES lifevault.asset_categories (id) ON DELETE RESTRICT,
            CONSTRAINT fk_assets_owner_id_replacement_asset_id_assets FOREIGN KEY(owner_id, replacement_asset_id) REFERENCES lifevault.assets (owner_id, id) ON DELETE RESTRICT,
            CONSTRAINT ck_assets_purchase_price_nonnegative CHECK (purchase_price >= 0 AND purchase_price < 'Infinity'::numeric),
            CONSTRAINT ck_assets_currency_code CHECK (currency ~ '^[A-Z]{3}$'),
            CONSTRAINT ck_assets_purchase_price_pair CHECK ((purchase_price IS NULL) = (currency IS NULL)),
            CONSTRAINT ck_assets_status CHECK (status IN ('active', 'in_service', 'sold', 'disposed', 'lost', 'replaced')),
            CONSTRAINT ck_assets_not_self CHECK (replacement_asset_id IS NULL OR replacement_asset_id <> id),
            CONSTRAINT ck_assets_disposed_on_order CHECK (disposed_on >= purchased_on),
            CONSTRAINT fk_assets_owner_id_users FOREIGN KEY(owner_id) REFERENCES lifevault.users (id) ON DELETE RESTRICT
        )
    """)
    op.execute('CREATE INDEX ix_assets_owner_page ON lifevault.assets (owner_id, created_at, id)')

    op.execute("""
        CREATE TABLE lifevault.audit_logs (
            actor_id UUID,
            subject_id UUID,
            resource_id UUID,
            resource_kind VARCHAR(48) NOT NULL,
            event_code VARCHAR(48) NOT NULL,
            outcome VARCHAR(48) NOT NULL,
            request_id UUID,
            id UUID DEFAULT gen_random_uuid() NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            CONSTRAINT pk_audit_logs PRIMARY KEY (id),
            CONSTRAINT fk_audit_logs_actor_id_users FOREIGN KEY(actor_id) REFERENCES lifevault.users (id) ON DELETE SET NULL,
            CONSTRAINT fk_audit_logs_subject_id_users FOREIGN KEY(subject_id) REFERENCES lifevault.users (id) ON DELETE SET NULL,
            CONSTRAINT ck_audit_logs_resource_kind_machine CHECK (resource_kind ~ '^[a-z][a-z0-9_]{0,47}$'),
            CONSTRAINT ck_audit_logs_event_code_machine CHECK (event_code ~ '^[a-z][a-z0-9_]{0,47}$'),
            CONSTRAINT ck_audit_logs_outcome CHECK (outcome IN ('allowed', 'denied', 'failed'))
        )
    """)
    op.execute('CREATE INDEX ix_audit_logs_retention ON lifevault.audit_logs (created_at, id)')
    op.execute('CREATE INDEX ix_audit_logs_subject ON lifevault.audit_logs (subject_id, created_at)')

    op.execute("""
        CREATE TABLE lifevault.backup_metadata (
            storage_object_id UUID NOT NULL,
            format_version INTEGER NOT NULL,
            bytes_total BIGINT NOT NULL,
            algorithm VARCHAR(48) DEFAULT 'AES-256-GCM' NOT NULL,
            key_provider_ref VARCHAR(160) NOT NULL,
            key_version VARCHAR(48) NOT NULL,
            expires_at TIMESTAMP WITH TIME ZONE,
            verified_at TIMESTAMP WITH TIME ZONE,
            deleted_at TIMESTAMP WITH TIME ZONE,
            owner_id UUID NOT NULL,
            id UUID DEFAULT gen_random_uuid() NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            CONSTRAINT pk_backup_metadata PRIMARY KEY (id),
            CONSTRAINT uq_backup_metadata_owner_id_id UNIQUE (owner_id, id),
            CONSTRAINT uq_backup_metadata_storage_object_id UNIQUE (storage_object_id),
            CONSTRAINT ck_backup_metadata_format_version_positive CHECK (format_version > 0),
            CONSTRAINT ck_backup_metadata_bytes_total_positive CHECK (bytes_total > 0),
            CONSTRAINT ck_backup_metadata_algorithm CHECK (algorithm IN ('AES-256-GCM')),
            CONSTRAINT fk_backup_metadata_owner_id_users FOREIGN KEY(owner_id) REFERENCES lifevault.users (id) ON DELETE RESTRICT
        )
    """)
    op.execute('CREATE INDEX ix_backup_metadata_expiry ON lifevault.backup_metadata (expires_at) WHERE deleted_at IS NULL')
    op.execute('CREATE INDEX ix_backup_metadata_owner_page ON lifevault.backup_metadata (owner_id, created_at, id)')

    op.execute("""
        CREATE TABLE lifevault.email_verification_tokens (
            user_id UUID NOT NULL,
            token_digest BYTEA NOT NULL,
            expires_at TIMESTAMP WITH TIME ZONE NOT NULL,
            consumed_at TIMESTAMP WITH TIME ZONE,
            revoked_at TIMESTAMP WITH TIME ZONE,
            id UUID DEFAULT gen_random_uuid() NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            CONSTRAINT pk_email_verification_tokens PRIMARY KEY (id),
            CONSTRAINT fk_email_verification_tokens_user_id_users FOREIGN KEY(user_id) REFERENCES lifevault.users (id) ON DELETE CASCADE,
            CONSTRAINT uq_email_verification_tokens_token_digest UNIQUE (token_digest),
            CONSTRAINT ck_email_verification_tokens_token_digest_length CHECK (octet_length(token_digest) = 32),
            CONSTRAINT ck_email_verification_tokens_expiry CHECK (expires_at > created_at),
            CONSTRAINT ck_email_verification_tokens_consumed_at_order CHECK (consumed_at >= created_at),
            CONSTRAINT ck_email_verification_tokens_revoked_at_order CHECK (revoked_at >= created_at)
        )
    """)
    op.execute('CREATE INDEX ix_email_verification_tokens_user_expiry ON lifevault.email_verification_tokens (user_id, expires_at)')

    op.execute("""
        CREATE TABLE lifevault.family_groups (
            name_ciphertext BYTEA NOT NULL,
            archived_at TIMESTAMP WITH TIME ZONE,
            owner_id UUID NOT NULL,
            id UUID DEFAULT gen_random_uuid() NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            CONSTRAINT pk_family_groups PRIMARY KEY (id),
            CONSTRAINT uq_family_groups_owner_id_id UNIQUE (owner_id, id),
            CONSTRAINT fk_family_groups_owner_id_users FOREIGN KEY(owner_id) REFERENCES lifevault.users (id) ON DELETE RESTRICT
        )
    """)
    op.execute('CREATE INDEX ix_family_groups_owner_page ON lifevault.family_groups (owner_id, created_at, id)')

    op.execute("""
        CREATE TABLE lifevault.folders (
            parent_id UUID,
            name_ciphertext BYTEA NOT NULL,
            deleted_at TIMESTAMP WITH TIME ZONE,
            owner_id UUID NOT NULL,
            id UUID DEFAULT gen_random_uuid() NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            CONSTRAINT pk_folders PRIMARY KEY (id),
            CONSTRAINT uq_folders_owner_id_id UNIQUE (owner_id, id),
            CONSTRAINT fk_folders_owner_id_parent_id_folders FOREIGN KEY(owner_id, parent_id) REFERENCES lifevault.folders (owner_id, id) ON DELETE RESTRICT,
            CONSTRAINT ck_folders_not_self CHECK (parent_id IS NULL OR parent_id <> id),
            CONSTRAINT fk_folders_owner_id_users FOREIGN KEY(owner_id) REFERENCES lifevault.users (id) ON DELETE RESTRICT
        )
    """)
    op.execute('CREATE INDEX ix_folders_owner_page ON lifevault.folders (owner_id, created_at, id)')
    op.execute('CREATE INDEX ix_folders_parent ON lifevault.folders (owner_id, parent_id) WHERE deleted_at IS NULL')

    op.execute("""
        CREATE TABLE lifevault.insurance_policies (
            type_id UUID NOT NULL,
            provider_ciphertext BYTEA NOT NULL,
            policy_number_ciphertext BYTEA NOT NULL,
            holder_ciphertext BYTEA NOT NULL,
            coverage_ciphertext BYTEA,
            premium NUMERIC(19, 4) NOT NULL,
            currency VARCHAR(3) NOT NULL,
            starts_on DATE NOT NULL,
            expires_on DATE NOT NULL,
            renewal_on DATE,
            status VARCHAR(48) DEFAULT 'active' NOT NULL,
            deleted_at TIMESTAMP WITH TIME ZONE,
            owner_id UUID NOT NULL,
            id UUID DEFAULT gen_random_uuid() NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            CONSTRAINT pk_insurance_policies PRIMARY KEY (id),
            CONSTRAINT uq_insurance_policies_owner_id_id UNIQUE (owner_id, id),
            CONSTRAINT fk_insurance_policies_type_id_insurance_types FOREIGN KEY(type_id) REFERENCES lifevault.insurance_types (id) ON DELETE RESTRICT,
            CONSTRAINT ck_insurance_policies_premium_nonnegative CHECK (premium >= 0 AND premium < 'Infinity'::numeric),
            CONSTRAINT ck_insurance_policies_currency_code CHECK (currency ~ '^[A-Z]{3}$'),
            CONSTRAINT ck_insurance_policies_expires_on_order CHECK (expires_on >= starts_on),
            CONSTRAINT ck_insurance_policies_renewal_on_order CHECK (renewal_on >= starts_on),
            CONSTRAINT ck_insurance_policies_status CHECK (status IN ('draft', 'active', 'expired', 'cancelled')),
            CONSTRAINT fk_insurance_policies_owner_id_users FOREIGN KEY(owner_id) REFERENCES lifevault.users (id) ON DELETE RESTRICT
        )
    """)
    op.execute('CREATE INDEX ix_insurance_policies_owner_page ON lifevault.insurance_policies (owner_id, created_at, id)')
    op.execute('CREATE INDEX ix_insurance_policies_renewal ON lifevault.insurance_policies (owner_id, renewal_on) WHERE deleted_at IS NULL')

    op.execute("""
        CREATE TABLE lifevault.notification_preferences (
            channel_id UUID NOT NULL,
            notification_type VARCHAR(48) NOT NULL,
            enabled BOOLEAN DEFAULT 'true' NOT NULL,
            owner_id UUID NOT NULL,
            id UUID DEFAULT gen_random_uuid() NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            CONSTRAINT pk_notification_preferences PRIMARY KEY (id),
            CONSTRAINT uq_notification_preferences_owner_id_id UNIQUE (owner_id, id),
            CONSTRAINT fk_notification_preferences_channel_id_notification_channels FOREIGN KEY(channel_id) REFERENCES lifevault.notification_channels (id) ON DELETE RESTRICT,
            CONSTRAINT uq_notification_preferences_owner_id_channel_id_notific_ffe7 UNIQUE (owner_id, channel_id, notification_type),
            CONSTRAINT fk_notification_preferences_owner_id_users FOREIGN KEY(owner_id) REFERENCES lifevault.users (id) ON DELETE RESTRICT
        )
    """)
    op.execute('CREATE INDEX ix_notification_preferences_owner_page ON lifevault.notification_preferences (owner_id, created_at, id)')

    op.execute("""
        CREATE TABLE lifevault.password_reset_tokens (
            user_id UUID NOT NULL,
            token_digest BYTEA NOT NULL,
            expires_at TIMESTAMP WITH TIME ZONE NOT NULL,
            consumed_at TIMESTAMP WITH TIME ZONE,
            revoked_at TIMESTAMP WITH TIME ZONE,
            id UUID DEFAULT gen_random_uuid() NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            CONSTRAINT pk_password_reset_tokens PRIMARY KEY (id),
            CONSTRAINT fk_password_reset_tokens_user_id_users FOREIGN KEY(user_id) REFERENCES lifevault.users (id) ON DELETE CASCADE,
            CONSTRAINT uq_password_reset_tokens_token_digest UNIQUE (token_digest),
            CONSTRAINT ck_password_reset_tokens_token_digest_length CHECK (octet_length(token_digest) = 32),
            CONSTRAINT ck_password_reset_tokens_expiry CHECK (expires_at > created_at),
            CONSTRAINT ck_password_reset_tokens_consumed_at_order CHECK (consumed_at >= created_at),
            CONSTRAINT ck_password_reset_tokens_revoked_at_order CHECK (revoked_at >= created_at)
        )
    """)
    op.execute('CREATE INDEX ix_password_reset_tokens_user_expiry ON lifevault.password_reset_tokens (user_id, expires_at)')

    op.execute("""
        CREATE TABLE lifevault.recovery_codes (
            user_id UUID NOT NULL,
            code_digest BYTEA NOT NULL,
            consumed_at TIMESTAMP WITH TIME ZONE,
            revoked_at TIMESTAMP WITH TIME ZONE,
            id UUID DEFAULT gen_random_uuid() NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            CONSTRAINT pk_recovery_codes PRIMARY KEY (id),
            CONSTRAINT fk_recovery_codes_user_id_users FOREIGN KEY(user_id) REFERENCES lifevault.users (id) ON DELETE CASCADE,
            CONSTRAINT uq_recovery_codes_user_id_code_digest UNIQUE (user_id, code_digest),
            CONSTRAINT ck_recovery_codes_code_digest_length CHECK (octet_length(code_digest) = 32),
            CONSTRAINT ck_recovery_codes_consumed_at_order CHECK (consumed_at >= created_at),
            CONSTRAINT ck_recovery_codes_revoked_at_order CHECK (revoked_at >= created_at)
        )
    """)

    op.execute("""
        CREATE TABLE lifevault.security_events (
            subject_id UUID,
            event_code VARCHAR(48) NOT NULL,
            outcome VARCHAR(48) NOT NULL,
            severity VARCHAR(48) NOT NULL,
            request_id UUID,
            id UUID DEFAULT gen_random_uuid() NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            CONSTRAINT pk_security_events PRIMARY KEY (id),
            CONSTRAINT fk_security_events_subject_id_users FOREIGN KEY(subject_id) REFERENCES lifevault.users (id) ON DELETE SET NULL,
            CONSTRAINT ck_security_events_event_code_machine CHECK (event_code ~ '^[a-z][a-z0-9_]{0,47}$'),
            CONSTRAINT ck_security_events_outcome CHECK (outcome IN ('allowed', 'denied', 'failed', 'observed')),
            CONSTRAINT ck_security_events_severity CHECK (severity IN ('info', 'warning', 'critical'))
        )
    """)
    op.execute('CREATE INDEX ix_security_events_retention ON lifevault.security_events (created_at, id)')
    op.execute('CREATE INDEX ix_security_events_subject ON lifevault.security_events (subject_id, created_at)')

    op.execute("""
        CREATE TABLE lifevault.subscriptions (
            name_ciphertext BYTEA NOT NULL,
            vendor_ciphertext BYTEA,
            amount NUMERIC(19, 4) NOT NULL,
            currency VARCHAR(3) NOT NULL,
            renewal_on DATE,
            recurrence_rule VARCHAR(160) NOT NULL,
            timezone VARCHAR(64) NOT NULL,
            status VARCHAR(48) DEFAULT 'active' NOT NULL,
            cancelled_at TIMESTAMP WITH TIME ZONE,
            deleted_at TIMESTAMP WITH TIME ZONE,
            owner_id UUID NOT NULL,
            id UUID DEFAULT gen_random_uuid() NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            CONSTRAINT pk_subscriptions PRIMARY KEY (id),
            CONSTRAINT uq_subscriptions_owner_id_id UNIQUE (owner_id, id),
            CONSTRAINT ck_subscriptions_amount_nonnegative CHECK (amount >= 0 AND amount < 'Infinity'::numeric),
            CONSTRAINT ck_subscriptions_currency_code CHECK (currency ~ '^[A-Z]{3}$'),
            CONSTRAINT uq_subscriptions_owner_id_id_currency UNIQUE (owner_id, id, currency),
            CONSTRAINT ck_subscriptions_status CHECK (status IN ('active', 'paused', 'cancelled', 'expired')),
            CONSTRAINT fk_subscriptions_owner_id_users FOREIGN KEY(owner_id) REFERENCES lifevault.users (id) ON DELETE RESTRICT
        )
    """)
    op.execute('CREATE INDEX ix_subscriptions_owner_page ON lifevault.subscriptions (owner_id, created_at, id)')
    op.execute("CREATE INDEX ix_subscriptions_renewal ON lifevault.subscriptions (owner_id, renewal_on) WHERE deleted_at IS NULL AND status = 'active'")

    op.execute("""
        CREATE TABLE lifevault.tags (
            name_ciphertext BYTEA NOT NULL,
            label_lookup_digest BYTEA NOT NULL,
            owner_id UUID NOT NULL,
            id UUID DEFAULT gen_random_uuid() NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            CONSTRAINT pk_tags PRIMARY KEY (id),
            CONSTRAINT uq_tags_owner_id_id UNIQUE (owner_id, id),
            CONSTRAINT uq_tags_owner_id_label_lookup_digest UNIQUE (owner_id, label_lookup_digest),
            CONSTRAINT ck_tags_label_lookup_digest_length CHECK (octet_length(label_lookup_digest) = 32),
            CONSTRAINT fk_tags_owner_id_users FOREIGN KEY(owner_id) REFERENCES lifevault.users (id) ON DELETE RESTRICT
        )
    """)
    op.execute('CREATE INDEX ix_tags_owner_page ON lifevault.tags (owner_id, created_at, id)')

    op.execute("""
        CREATE TABLE lifevault.user_roles (
            user_id UUID NOT NULL,
            role_id UUID NOT NULL,
            granted_by_id UUID,
            revoked_at TIMESTAMP WITH TIME ZONE,
            id UUID DEFAULT gen_random_uuid() NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            CONSTRAINT pk_user_roles PRIMARY KEY (id),
            CONSTRAINT fk_user_roles_user_id_users FOREIGN KEY(user_id) REFERENCES lifevault.users (id) ON DELETE CASCADE,
            CONSTRAINT fk_user_roles_role_id_roles FOREIGN KEY(role_id) REFERENCES lifevault.roles (id) ON DELETE RESTRICT,
            CONSTRAINT fk_user_roles_granted_by_id_users FOREIGN KEY(granted_by_id) REFERENCES lifevault.users (id) ON DELETE SET NULL
        )
    """)
    op.execute('CREATE UNIQUE INDEX uq_user_roles_active ON lifevault.user_roles (user_id, role_id) WHERE revoked_at IS NULL')

    op.execute("""
        CREATE TABLE lifevault.user_security_settings (
            user_id UUID NOT NULL,
            totp_enabled BOOLEAN DEFAULT 'false' NOT NULL,
            totp_ciphertext BYTEA,
            totp_key_ref VARCHAR(160),
            security_alerts_enabled BOOLEAN DEFAULT 'true' NOT NULL,
            require_sensitive_reauth BOOLEAN DEFAULT 'true' NOT NULL,
            id UUID DEFAULT gen_random_uuid() NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            CONSTRAINT pk_user_security_settings PRIMARY KEY (id),
            CONSTRAINT fk_user_security_settings_user_id_users FOREIGN KEY(user_id) REFERENCES lifevault.users (id) ON DELETE CASCADE,
            CONSTRAINT uq_user_security_settings_user_id UNIQUE (user_id),
            CONSTRAINT ck_user_security_settings_totp_ciphertext_pair CHECK ((totp_ciphertext IS NULL) = (totp_key_ref IS NULL)),
            CONSTRAINT ck_user_security_settings_totp_enabled CHECK (NOT totp_enabled OR totp_ciphertext IS NOT NULL)
        )
    """)

    op.execute("""
        CREATE TABLE lifevault.user_sessions (
            user_id UUID NOT NULL,
            token_digest BYTEA NOT NULL,
            token_family_id UUID NOT NULL,
            device_label_ciphertext BYTEA,
            expires_at TIMESTAMP WITH TIME ZONE NOT NULL,
            last_activity_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            revoked_at TIMESTAMP WITH TIME ZONE,
            revocation_reason VARCHAR(48),
            id UUID DEFAULT gen_random_uuid() NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            CONSTRAINT pk_user_sessions PRIMARY KEY (id),
            CONSTRAINT fk_user_sessions_user_id_users FOREIGN KEY(user_id) REFERENCES lifevault.users (id) ON DELETE CASCADE,
            CONSTRAINT uq_user_sessions_token_digest UNIQUE (token_digest),
            CONSTRAINT ck_user_sessions_token_digest_length CHECK (octet_length(token_digest) = 32),
            CONSTRAINT ck_user_sessions_revoked_at_pair CHECK ((revoked_at IS NULL) = (revocation_reason IS NULL)),
            CONSTRAINT ck_user_sessions_expires_order CHECK (expires_at > created_at),
            CONSTRAINT ck_user_sessions_last_activity_at_order CHECK (last_activity_at >= created_at),
            CONSTRAINT ck_user_sessions_revoked_at_order CHECK (revoked_at >= created_at)
        )
    """)
    op.execute('CREATE INDEX ix_user_sessions_family ON lifevault.user_sessions (user_id, token_family_id)')
    op.execute('CREATE INDEX ix_user_sessions_live_expiration ON lifevault.user_sessions (expires_at) WHERE revoked_at IS NULL')

    op.execute("""
        CREATE TABLE lifevault.family_invitations (
            family_group_id UUID NOT NULL,
            invitee_ciphertext BYTEA NOT NULL,
            token_digest BYTEA NOT NULL,
            expires_at TIMESTAMP WITH TIME ZONE NOT NULL,
            accepted_at TIMESTAMP WITH TIME ZONE,
            revoked_at TIMESTAMP WITH TIME ZONE,
            owner_id UUID NOT NULL,
            id UUID DEFAULT gen_random_uuid() NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            CONSTRAINT pk_family_invitations PRIMARY KEY (id),
            CONSTRAINT uq_family_invitations_owner_id_id UNIQUE (owner_id, id),
            CONSTRAINT fk_family_invitations_owner_id_family_group_id_family_groups FOREIGN KEY(owner_id, family_group_id) REFERENCES lifevault.family_groups (owner_id, id) ON DELETE CASCADE,
            CONSTRAINT uq_family_invitations_token_digest UNIQUE (token_digest),
            CONSTRAINT ck_family_invitations_token_digest_length CHECK (octet_length(token_digest) = 32),
            CONSTRAINT ck_family_invitations_expiry CHECK (expires_at > created_at),
            CONSTRAINT fk_family_invitations_owner_id_users FOREIGN KEY(owner_id) REFERENCES lifevault.users (id) ON DELETE RESTRICT
        )
    """)
    op.execute('CREATE INDEX ix_family_invitations_expires ON lifevault.family_invitations (expires_at) WHERE accepted_at IS NULL AND revoked_at IS NULL')
    op.execute('CREATE INDEX ix_family_invitations_owner_page ON lifevault.family_invitations (owner_id, created_at, id)')

    op.execute("""
        CREATE TABLE lifevault.family_members (
            family_group_id UUID NOT NULL,
            user_id UUID NOT NULL,
            member_role VARCHAR(48) DEFAULT 'member' NOT NULL,
            joined_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            revoked_at TIMESTAMP WITH TIME ZONE,
            id UUID DEFAULT gen_random_uuid() NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            CONSTRAINT pk_family_members PRIMARY KEY (id),
            CONSTRAINT fk_family_members_family_group_id_family_groups FOREIGN KEY(family_group_id) REFERENCES lifevault.family_groups (id) ON DELETE CASCADE,
            CONSTRAINT fk_family_members_user_id_users FOREIGN KEY(user_id) REFERENCES lifevault.users (id) ON DELETE RESTRICT,
            CONSTRAINT uq_family_members_family_group_id_user_id UNIQUE (family_group_id, user_id),
            CONSTRAINT ck_family_members_member_role CHECK (member_role IN ('manager', 'member'))
        )
    """)
    op.execute('CREATE INDEX ix_family_members_user ON lifevault.family_members (user_id, family_group_id)')

    op.execute("""
        CREATE TABLE lifevault.insurance_renewals (
            policy_id UUID NOT NULL,
            period_starts_on DATE NOT NULL,
            period_ends_on DATE NOT NULL,
            renewed_at TIMESTAMP WITH TIME ZONE,
            premium NUMERIC(19, 4) NOT NULL,
            currency VARCHAR(3) NOT NULL,
            status VARCHAR(48) DEFAULT 'pending' NOT NULL,
            owner_id UUID NOT NULL,
            id UUID DEFAULT gen_random_uuid() NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            CONSTRAINT pk_insurance_renewals PRIMARY KEY (id),
            CONSTRAINT uq_insurance_renewals_owner_id_id UNIQUE (owner_id, id),
            CONSTRAINT fk_insurance_renewals_owner_id_policy_id_insurance_policies FOREIGN KEY(owner_id, policy_id) REFERENCES lifevault.insurance_policies (owner_id, id) ON DELETE RESTRICT,
            CONSTRAINT uq_insurance_renewals_policy_id_period_starts_on UNIQUE (policy_id, period_starts_on),
            CONSTRAINT ck_insurance_renewals_period_ends_on_order CHECK (period_ends_on >= period_starts_on),
            CONSTRAINT ck_insurance_renewals_premium_nonnegative CHECK (premium >= 0 AND premium < 'Infinity'::numeric),
            CONSTRAINT ck_insurance_renewals_currency_code CHECK (currency ~ '^[A-Z]{3}$'),
            CONSTRAINT ck_insurance_renewals_status CHECK (status IN ('pending', 'renewed', 'declined', 'expired')),
            CONSTRAINT fk_insurance_renewals_owner_id_users FOREIGN KEY(owner_id) REFERENCES lifevault.users (id) ON DELETE RESTRICT
        )
    """)
    op.execute('CREATE INDEX ix_insurance_renewals_owner_page ON lifevault.insurance_renewals (owner_id, created_at, id)')

    op.execute("""
        CREATE TABLE lifevault.maintenance_schedules (
            asset_id UUID NOT NULL,
            next_due_at TIMESTAMP WITH TIME ZONE NOT NULL,
            timezone VARCHAR(64) NOT NULL,
            recurrence_rule VARCHAR(160),
            active BOOLEAN DEFAULT 'true' NOT NULL,
            label_ciphertext BYTEA NOT NULL,
            owner_id UUID NOT NULL,
            id UUID DEFAULT gen_random_uuid() NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            CONSTRAINT pk_maintenance_schedules PRIMARY KEY (id),
            CONSTRAINT uq_maintenance_schedules_owner_id_id UNIQUE (owner_id, id),
            CONSTRAINT fk_maintenance_schedules_owner_id_asset_id_assets FOREIGN KEY(owner_id, asset_id) REFERENCES lifevault.assets (owner_id, id) ON DELETE RESTRICT,
            CONSTRAINT fk_maintenance_schedules_owner_id_users FOREIGN KEY(owner_id) REFERENCES lifevault.users (id) ON DELETE RESTRICT
        )
    """)
    op.execute('CREATE INDEX ix_maintenance_schedules_asset ON lifevault.maintenance_schedules (owner_id, asset_id)')
    op.execute('CREATE INDEX ix_maintenance_schedules_due ON lifevault.maintenance_schedules (next_due_at) WHERE active')
    op.execute('CREATE INDEX ix_maintenance_schedules_owner_page ON lifevault.maintenance_schedules (owner_id, created_at, id)')

    op.execute("""
        CREATE TABLE lifevault.family_profiles (
            family_group_id UUID NOT NULL,
            linked_user_id UUID,
            display_name_ciphertext BYTEA NOT NULL,
            consent_recorded_at TIMESTAMP WITH TIME ZONE,
            archived_at TIMESTAMP WITH TIME ZONE,
            owner_id UUID NOT NULL,
            id UUID DEFAULT gen_random_uuid() NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            CONSTRAINT pk_family_profiles PRIMARY KEY (id),
            CONSTRAINT uq_family_profiles_owner_id_id UNIQUE (owner_id, id),
            CONSTRAINT fk_family_profiles_owner_id_family_group_id_family_groups FOREIGN KEY(owner_id, family_group_id) REFERENCES lifevault.family_groups (owner_id, id) ON DELETE RESTRICT,
            CONSTRAINT fk_family_profiles_family_group_id_linked_user_id_famil_5aef FOREIGN KEY(family_group_id, linked_user_id) REFERENCES lifevault.family_members (family_group_id, user_id) ON DELETE RESTRICT,
            CONSTRAINT uq_family_profiles_family_group_id_id UNIQUE (family_group_id, id),
            CONSTRAINT fk_family_profiles_owner_id_users FOREIGN KEY(owner_id) REFERENCES lifevault.users (id) ON DELETE RESTRICT
        )
    """)
    op.execute('CREATE INDEX ix_family_profiles_owner_page ON lifevault.family_profiles (owner_id, created_at, id)')

    op.execute("""
        CREATE TABLE lifevault.documents (
            folder_id UUID,
            category_id UUID,
            family_profile_id UUID,
            title_ciphertext BYTEA NOT NULL,
            status VARCHAR(48) DEFAULT 'pending' NOT NULL,
            expires_on DATE,
            deleted_at TIMESTAMP WITH TIME ZONE,
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            owner_id UUID NOT NULL,
            id UUID DEFAULT gen_random_uuid() NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            CONSTRAINT pk_documents PRIMARY KEY (id),
            CONSTRAINT uq_documents_owner_id_id UNIQUE (owner_id, id),
            CONSTRAINT fk_documents_owner_id_folder_id_folders FOREIGN KEY(owner_id, folder_id) REFERENCES lifevault.folders (owner_id, id) ON DELETE RESTRICT,
            CONSTRAINT fk_documents_category_id_categories FOREIGN KEY(category_id) REFERENCES lifevault.categories (id) ON DELETE RESTRICT,
            CONSTRAINT fk_documents_owner_id_family_profile_id_family_profiles FOREIGN KEY(owner_id, family_profile_id) REFERENCES lifevault.family_profiles (owner_id, id) ON DELETE RESTRICT,
            CONSTRAINT ck_documents_status CHECK (status IN ('pending', 'available', 'quarantined', 'archived')),
            CONSTRAINT fk_documents_owner_id_users FOREIGN KEY(owner_id) REFERENCES lifevault.users (id) ON DELETE RESTRICT
        )
    """)
    op.execute('CREATE INDEX ix_documents_expiry ON lifevault.documents (owner_id, expires_on) WHERE deleted_at IS NULL AND expires_on IS NOT NULL')
    op.execute('CREATE INDEX ix_documents_folder ON lifevault.documents (owner_id, folder_id) WHERE deleted_at IS NULL')
    op.execute('CREATE INDEX ix_documents_owner_page ON lifevault.documents (owner_id, created_at, id)')
    op.execute('CREATE INDEX ix_documents_trash ON lifevault.documents (owner_id, deleted_at) WHERE deleted_at IS NOT NULL')

    op.execute("""
        CREATE TABLE lifevault.family_permissions (
            family_group_id UUID NOT NULL,
            profile_id UUID NOT NULL,
            grantee_user_id UUID NOT NULL,
            scope VARCHAR(48) NOT NULL,
            expires_at TIMESTAMP WITH TIME ZONE,
            revoked_at TIMESTAMP WITH TIME ZONE,
            owner_id UUID NOT NULL,
            id UUID DEFAULT gen_random_uuid() NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            CONSTRAINT pk_family_permissions PRIMARY KEY (id),
            CONSTRAINT uq_family_permissions_owner_id_id UNIQUE (owner_id, id),
            CONSTRAINT fk_family_permissions_owner_id_family_group_id_family_groups FOREIGN KEY(owner_id, family_group_id) REFERENCES lifevault.family_groups (owner_id, id) ON DELETE CASCADE,
            CONSTRAINT fk_family_permissions_family_group_id_profile_id_family_b4cf FOREIGN KEY(family_group_id, profile_id) REFERENCES lifevault.family_profiles (family_group_id, id) ON DELETE CASCADE,
            CONSTRAINT fk_family_permissions_family_group_id_grantee_user_id_f_ea3f FOREIGN KEY(family_group_id, grantee_user_id) REFERENCES lifevault.family_members (family_group_id, user_id) ON DELETE RESTRICT,
            CONSTRAINT ck_family_permissions_scope CHECK (scope IN ('view_profile', 'manage_profile')),
            CONSTRAINT ck_family_permissions_expiry CHECK (expires_at IS NULL OR expires_at > created_at),
            CONSTRAINT fk_family_permissions_owner_id_users FOREIGN KEY(owner_id) REFERENCES lifevault.users (id) ON DELETE RESTRICT
        )
    """)
    op.execute('CREATE INDEX ix_family_permissions_owner_page ON lifevault.family_permissions (owner_id, created_at, id)')
    op.execute('CREATE UNIQUE INDEX uq_family_permissions_active ON lifevault.family_permissions (profile_id, grantee_user_id, scope) WHERE revoked_at IS NULL')

    op.execute("""
        CREATE TABLE lifevault.asset_documents (
            asset_id UUID NOT NULL,
            document_id UUID NOT NULL,
            kind VARCHAR(48) NOT NULL,
            owner_id UUID NOT NULL,
            id UUID DEFAULT gen_random_uuid() NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            CONSTRAINT pk_asset_documents PRIMARY KEY (id),
            CONSTRAINT uq_asset_documents_owner_id_id UNIQUE (owner_id, id),
            CONSTRAINT fk_asset_documents_owner_id_asset_id_assets FOREIGN KEY(owner_id, asset_id) REFERENCES lifevault.assets (owner_id, id) ON DELETE CASCADE,
            CONSTRAINT fk_asset_documents_owner_id_document_id_documents FOREIGN KEY(owner_id, document_id) REFERENCES lifevault.documents (owner_id, id) ON DELETE RESTRICT,
            CONSTRAINT uq_asset_documents_asset_id_document_id_kind UNIQUE (asset_id, document_id, kind),
            CONSTRAINT ck_asset_documents_kind CHECK (kind IN ('invoice', 'warranty', 'policy', 'receipt', 'service', 'other')),
            CONSTRAINT fk_asset_documents_owner_id_users FOREIGN KEY(owner_id) REFERENCES lifevault.users (id) ON DELETE RESTRICT
        )
    """)
    op.execute('CREATE INDEX ix_asset_documents_document ON lifevault.asset_documents (owner_id, document_id)')
    op.execute('CREATE INDEX ix_asset_documents_owner_page ON lifevault.asset_documents (owner_id, created_at, id)')

    op.execute("""
        CREATE TABLE lifevault.bills (
            category_id UUID NOT NULL,
            invoice_document_id UUID,
            title_ciphertext BYTEA NOT NULL,
            vendor_ciphertext BYTEA,
            external_lookup_digest BYTEA,
            amount NUMERIC(19, 4) NOT NULL,
            currency VARCHAR(3) NOT NULL,
            due_on DATE NOT NULL,
            status VARCHAR(48) DEFAULT 'pending' NOT NULL,
            recurrence_rule VARCHAR(160),
            recurrence_timezone VARCHAR(64),
            deleted_at TIMESTAMP WITH TIME ZONE,
            owner_id UUID NOT NULL,
            id UUID DEFAULT gen_random_uuid() NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            CONSTRAINT pk_bills PRIMARY KEY (id),
            CONSTRAINT uq_bills_owner_id_id UNIQUE (owner_id, id),
            CONSTRAINT fk_bills_category_id_bill_categories FOREIGN KEY(category_id) REFERENCES lifevault.bill_categories (id) ON DELETE RESTRICT,
            CONSTRAINT fk_bills_owner_id_invoice_document_id_documents FOREIGN KEY(owner_id, invoice_document_id) REFERENCES lifevault.documents (owner_id, id) ON DELETE RESTRICT,
            CONSTRAINT uq_bills_owner_id_id_currency UNIQUE (owner_id, id, currency),
            CONSTRAINT ck_bills_external_lookup_digest_length CHECK (octet_length(external_lookup_digest) = 32),
            CONSTRAINT ck_bills_amount_nonnegative CHECK (amount >= 0 AND amount < 'Infinity'::numeric),
            CONSTRAINT ck_bills_currency_code CHECK (currency ~ '^[A-Z]{3}$'),
            CONSTRAINT ck_bills_status CHECK (status IN ('pending', 'partial', 'paid', 'cancelled')),
            CONSTRAINT ck_bills_recurrence_rule_pair CHECK ((recurrence_rule IS NULL) = (recurrence_timezone IS NULL)),
            CONSTRAINT fk_bills_owner_id_users FOREIGN KEY(owner_id) REFERENCES lifevault.users (id) ON DELETE RESTRICT
        )
    """)
    op.execute("CREATE INDEX ix_bills_due ON lifevault.bills (owner_id, due_on) WHERE deleted_at IS NULL AND status IN ('pending','partial')")
    op.execute('CREATE INDEX ix_bills_owner_page ON lifevault.bills (owner_id, created_at, id)')
    op.execute('CREATE UNIQUE INDEX uq_bills_external ON lifevault.bills (owner_id, external_lookup_digest) WHERE external_lookup_digest IS NOT NULL')

    op.execute("""
        CREATE TABLE lifevault.document_access_grants (
            document_id UUID NOT NULL,
            recipient_id UUID NOT NULL,
            permission VARCHAR(48) DEFAULT 'view' NOT NULL,
            expires_at TIMESTAMP WITH TIME ZONE,
            revoked_at TIMESTAMP WITH TIME ZONE,
            owner_id UUID NOT NULL,
            id UUID DEFAULT gen_random_uuid() NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            CONSTRAINT pk_document_access_grants PRIMARY KEY (id),
            CONSTRAINT uq_document_access_grants_owner_id_id UNIQUE (owner_id, id),
            CONSTRAINT fk_document_access_grants_owner_id_document_id_documents FOREIGN KEY(owner_id, document_id) REFERENCES lifevault.documents (owner_id, id) ON DELETE RESTRICT,
            CONSTRAINT fk_document_access_grants_recipient_id_users FOREIGN KEY(recipient_id) REFERENCES lifevault.users (id) ON DELETE RESTRICT,
            CONSTRAINT ck_document_access_grants_permission CHECK (permission IN ('view', 'download')),
            CONSTRAINT ck_document_access_grants_not_owner CHECK (recipient_id <> owner_id),
            CONSTRAINT ck_document_access_grants_expiry CHECK (expires_at IS NULL OR expires_at > created_at),
            CONSTRAINT fk_document_access_grants_owner_id_users FOREIGN KEY(owner_id) REFERENCES lifevault.users (id) ON DELETE RESTRICT
        )
    """)
    op.execute('CREATE INDEX ix_document_access_grants_owner_page ON lifevault.document_access_grants (owner_id, created_at, id)')
    op.execute('CREATE INDEX ix_document_access_grants_recipient ON lifevault.document_access_grants (recipient_id, created_at)')
    op.execute('CREATE UNIQUE INDEX uq_document_access_grants_active ON lifevault.document_access_grants (document_id, recipient_id) WHERE revoked_at IS NULL')

    op.execute("""
        CREATE TABLE lifevault.document_favorites (
            document_id UUID NOT NULL,
            owner_id UUID NOT NULL,
            id UUID DEFAULT gen_random_uuid() NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            CONSTRAINT pk_document_favorites PRIMARY KEY (id),
            CONSTRAINT uq_document_favorites_owner_id_id UNIQUE (owner_id, id),
            CONSTRAINT fk_document_favorites_owner_id_document_id_documents FOREIGN KEY(owner_id, document_id) REFERENCES lifevault.documents (owner_id, id) ON DELETE CASCADE,
            CONSTRAINT uq_document_favorites_owner_id_document_id UNIQUE (owner_id, document_id),
            CONSTRAINT fk_document_favorites_owner_id_users FOREIGN KEY(owner_id) REFERENCES lifevault.users (id) ON DELETE RESTRICT
        )
    """)
    op.execute('CREATE INDEX ix_document_favorites_owner_page ON lifevault.document_favorites (owner_id, created_at, id)')

    op.execute("""
        CREATE TABLE lifevault.document_tags (
            document_id UUID NOT NULL,
            tag_id UUID NOT NULL,
            owner_id UUID NOT NULL,
            id UUID DEFAULT gen_random_uuid() NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            CONSTRAINT pk_document_tags PRIMARY KEY (id),
            CONSTRAINT uq_document_tags_owner_id_id UNIQUE (owner_id, id),
            CONSTRAINT fk_document_tags_owner_id_document_id_documents FOREIGN KEY(owner_id, document_id) REFERENCES lifevault.documents (owner_id, id) ON DELETE CASCADE,
            CONSTRAINT fk_document_tags_owner_id_tag_id_tags FOREIGN KEY(owner_id, tag_id) REFERENCES lifevault.tags (owner_id, id) ON DELETE CASCADE,
            CONSTRAINT uq_document_tags_document_id_tag_id UNIQUE (document_id, tag_id),
            CONSTRAINT fk_document_tags_owner_id_users FOREIGN KEY(owner_id) REFERENCES lifevault.users (id) ON DELETE RESTRICT
        )
    """)
    op.execute('CREATE INDEX ix_document_tags_owner_page ON lifevault.document_tags (owner_id, created_at, id)')
    op.execute('CREATE INDEX ix_document_tags_tag ON lifevault.document_tags (owner_id, tag_id)')

    op.execute("""
        CREATE TABLE lifevault.document_versions (
            document_id UUID NOT NULL,
            version_number INTEGER NOT NULL,
            storage_object_id UUID NOT NULL,
            original_filename_ciphertext BYTEA NOT NULL,
            mime_type VARCHAR(160) NOT NULL,
            size_bytes BIGINT NOT NULL,
            content_lookup_digest BYTEA,
            encryption_nonce BYTEA NOT NULL,
            uploaded_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            derivative_of_id UUID,
            owner_id UUID NOT NULL,
            id UUID DEFAULT gen_random_uuid() NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            CONSTRAINT pk_document_versions PRIMARY KEY (id),
            CONSTRAINT uq_document_versions_owner_id_id UNIQUE (owner_id, id),
            CONSTRAINT fk_document_versions_owner_id_document_id_documents FOREIGN KEY(owner_id, document_id) REFERENCES lifevault.documents (owner_id, id) ON DELETE CASCADE,
            CONSTRAINT fk_document_versions_owner_id_derivative_of_id_document_e9c5 FOREIGN KEY(owner_id, derivative_of_id) REFERENCES lifevault.document_versions (owner_id, id) ON DELETE RESTRICT,
            CONSTRAINT uq_document_versions_document_id_version_number UNIQUE (document_id, version_number),
            CONSTRAINT uq_document_versions_storage_object_id UNIQUE (storage_object_id),
            CONSTRAINT ck_document_versions_version_number_positive CHECK (version_number > 0),
            CONSTRAINT ck_document_versions_size_bytes_positive CHECK (size_bytes > 0),
            CONSTRAINT ck_document_versions_content_lookup_digest_length CHECK (octet_length(content_lookup_digest) = 32),
            CONSTRAINT ck_document_versions_nonce_length CHECK (octet_length(encryption_nonce) = 12),
            CONSTRAINT ck_document_versions_not_self CHECK (derivative_of_id IS NULL OR derivative_of_id <> id),
            CONSTRAINT fk_document_versions_owner_id_users FOREIGN KEY(owner_id) REFERENCES lifevault.users (id) ON DELETE RESTRICT
        )
    """)
    op.execute('CREATE INDEX ix_document_versions_lookup ON lifevault.document_versions (owner_id, content_lookup_digest) WHERE content_lookup_digest IS NOT NULL')
    op.execute('CREATE INDEX ix_document_versions_owner_page ON lifevault.document_versions (owner_id, created_at, id)')

    op.execute("""
        CREATE TABLE lifevault.emergency_access_grants (
            grantee_id UUID NOT NULL,
            document_id UUID NOT NULL,
            permission VARCHAR(48) DEFAULT 'view' NOT NULL,
            wait_seconds INTEGER DEFAULT '0' NOT NULL,
            authorized_at TIMESTAMP WITH TIME ZONE NOT NULL,
            expires_at TIMESTAMP WITH TIME ZONE,
            revoked_at TIMESTAMP WITH TIME ZONE,
            owner_id UUID NOT NULL,
            id UUID DEFAULT gen_random_uuid() NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            CONSTRAINT pk_emergency_access_grants PRIMARY KEY (id),
            CONSTRAINT uq_emergency_access_grants_owner_id_id UNIQUE (owner_id, id),
            CONSTRAINT fk_emergency_access_grants_owner_id_document_id_documents FOREIGN KEY(owner_id, document_id) REFERENCES lifevault.documents (owner_id, id) ON DELETE RESTRICT,
            CONSTRAINT fk_emergency_access_grants_grantee_id_users FOREIGN KEY(grantee_id) REFERENCES lifevault.users (id) ON DELETE RESTRICT,
            CONSTRAINT uq_emergency_access_grants_owner_id_id_grantee_id UNIQUE (owner_id, id, grantee_id),
            CONSTRAINT ck_emergency_access_grants_not_owner CHECK (grantee_id <> owner_id),
            CONSTRAINT ck_emergency_access_grants_permission CHECK (permission IN ('view', 'download')),
            CONSTRAINT ck_emergency_access_grants_waiting_period CHECK (wait_seconds >= 0),
            CONSTRAINT ck_emergency_access_grants_expiry CHECK (expires_at IS NULL OR expires_at > authorized_at),
            CONSTRAINT fk_emergency_access_grants_owner_id_users FOREIGN KEY(owner_id) REFERENCES lifevault.users (id) ON DELETE RESTRICT
        )
    """)
    op.execute('CREATE INDEX ix_emergency_access_grants_grantee ON lifevault.emergency_access_grants (grantee_id, created_at)')
    op.execute('CREATE INDEX ix_emergency_access_grants_owner_page ON lifevault.emergency_access_grants (owner_id, created_at, id)')

    op.execute("""
        CREATE TABLE lifevault.insurance_documents (
            policy_id UUID NOT NULL,
            document_id UUID NOT NULL,
            kind VARCHAR(48) NOT NULL,
            owner_id UUID NOT NULL,
            id UUID DEFAULT gen_random_uuid() NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            CONSTRAINT pk_insurance_documents PRIMARY KEY (id),
            CONSTRAINT uq_insurance_documents_owner_id_id UNIQUE (owner_id, id),
            CONSTRAINT fk_insurance_documents_owner_id_policy_id_insurance_policies FOREIGN KEY(owner_id, policy_id) REFERENCES lifevault.insurance_policies (owner_id, id) ON DELETE CASCADE,
            CONSTRAINT fk_insurance_documents_owner_id_document_id_documents FOREIGN KEY(owner_id, document_id) REFERENCES lifevault.documents (owner_id, id) ON DELETE RESTRICT,
            CONSTRAINT uq_insurance_documents_policy_id_document_id_kind UNIQUE (policy_id, document_id, kind),
            CONSTRAINT ck_insurance_documents_kind CHECK (kind IN ('invoice', 'warranty', 'policy', 'receipt', 'service', 'other')),
            CONSTRAINT fk_insurance_documents_owner_id_users FOREIGN KEY(owner_id) REFERENCES lifevault.users (id) ON DELETE RESTRICT
        )
    """)
    op.execute('CREATE INDEX ix_insurance_documents_document ON lifevault.insurance_documents (owner_id, document_id)')
    op.execute('CREATE INDEX ix_insurance_documents_owner_page ON lifevault.insurance_documents (owner_id, created_at, id)')

    op.execute("""
        CREATE TABLE lifevault.service_records (
            asset_id UUID NOT NULL,
            document_id UUID,
            serviced_on DATE NOT NULL,
            provider_ciphertext BYTEA,
            description_ciphertext BYTEA,
            expense_amount NUMERIC(19, 4),
            currency VARCHAR(3),
            owner_id UUID NOT NULL,
            id UUID DEFAULT gen_random_uuid() NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            CONSTRAINT pk_service_records PRIMARY KEY (id),
            CONSTRAINT uq_service_records_owner_id_id UNIQUE (owner_id, id),
            CONSTRAINT fk_service_records_owner_id_asset_id_assets FOREIGN KEY(owner_id, asset_id) REFERENCES lifevault.assets (owner_id, id) ON DELETE RESTRICT,
            CONSTRAINT fk_service_records_owner_id_document_id_documents FOREIGN KEY(owner_id, document_id) REFERENCES lifevault.documents (owner_id, id) ON DELETE RESTRICT,
            CONSTRAINT ck_service_records_expense_amount_nonnegative CHECK (expense_amount >= 0 AND expense_amount < 'Infinity'::numeric),
            CONSTRAINT ck_service_records_currency_code CHECK (currency ~ '^[A-Z]{3}$'),
            CONSTRAINT ck_service_records_expense_amount_pair CHECK ((expense_amount IS NULL) = (currency IS NULL)),
            CONSTRAINT fk_service_records_owner_id_users FOREIGN KEY(owner_id) REFERENCES lifevault.users (id) ON DELETE RESTRICT
        )
    """)
    op.execute('CREATE INDEX ix_service_records_history ON lifevault.service_records (owner_id, asset_id, serviced_on)')
    op.execute('CREATE INDEX ix_service_records_owner_page ON lifevault.service_records (owner_id, created_at, id)')

    op.execute("""
        CREATE TABLE lifevault.shared_links (
            document_id UUID NOT NULL,
            token_digest BYTEA NOT NULL,
            access_password_hash VARCHAR(160),
            permission VARCHAR(48) DEFAULT 'view' NOT NULL,
            expires_at TIMESTAMP WITH TIME ZONE NOT NULL,
            max_access_count INTEGER,
            access_count INTEGER DEFAULT '0' NOT NULL,
            last_access_at TIMESTAMP WITH TIME ZONE,
            revoked_at TIMESTAMP WITH TIME ZONE,
            owner_id UUID NOT NULL,
            id UUID DEFAULT gen_random_uuid() NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            CONSTRAINT pk_shared_links PRIMARY KEY (id),
            CONSTRAINT uq_shared_links_owner_id_id UNIQUE (owner_id, id),
            CONSTRAINT fk_shared_links_owner_id_document_id_documents FOREIGN KEY(owner_id, document_id) REFERENCES lifevault.documents (owner_id, id) ON DELETE RESTRICT,
            CONSTRAINT uq_shared_links_token_digest UNIQUE (token_digest),
            CONSTRAINT ck_shared_links_token_digest_length CHECK (octet_length(token_digest) = 32),
            CONSTRAINT ck_shared_links_permission CHECK (permission IN ('view', 'download')),
            CONSTRAINT ck_shared_links_password_hash CHECK (access_password_hash IS NULL OR access_password_hash LIKE '$argon2id$%'),
            CONSTRAINT ck_shared_links_expiry CHECK (expires_at > created_at),
            CONSTRAINT ck_shared_links_access_limit CHECK (access_count >= 0 AND (max_access_count IS NULL OR (max_access_count > 0 AND access_count <= max_access_count))),
            CONSTRAINT fk_shared_links_owner_id_users FOREIGN KEY(owner_id) REFERENCES lifevault.users (id) ON DELETE RESTRICT
        )
    """)
    op.execute('CREATE INDEX ix_shared_links_document ON lifevault.shared_links (owner_id, document_id)')
    op.execute('CREATE INDEX ix_shared_links_owner_page ON lifevault.shared_links (owner_id, created_at, id)')

    op.execute("""
        CREATE TABLE lifevault.subscription_payments (
            subscription_id UUID NOT NULL,
            invoice_document_id UUID,
            amount NUMERIC(19, 4) NOT NULL,
            currency VARCHAR(3) NOT NULL,
            paid_at TIMESTAMP WITH TIME ZONE,
            status VARCHAR(48) DEFAULT 'pending' NOT NULL,
            occurrence_on DATE NOT NULL,
            idempotency_key UUID NOT NULL,
            owner_id UUID NOT NULL,
            id UUID DEFAULT gen_random_uuid() NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            CONSTRAINT pk_subscription_payments PRIMARY KEY (id),
            CONSTRAINT uq_subscription_payments_owner_id_id UNIQUE (owner_id, id),
            CONSTRAINT fk_subscription_payments_owner_id_subscription_id_curre_79db FOREIGN KEY(owner_id, subscription_id, currency) REFERENCES lifevault.subscriptions (owner_id, id, currency) ON DELETE RESTRICT,
            CONSTRAINT fk_subscription_payments_owner_id_invoice_document_id_documents FOREIGN KEY(owner_id, invoice_document_id) REFERENCES lifevault.documents (owner_id, id) ON DELETE RESTRICT,
            CONSTRAINT uq_subscription_payments_owner_id_idempotency_key UNIQUE (owner_id, idempotency_key),
            CONSTRAINT ck_subscription_payments_amount_nonnegative CHECK (amount >= 0 AND amount < 'Infinity'::numeric),
            CONSTRAINT ck_subscription_payments_currency_code CHECK (currency ~ '^[A-Z]{3}$'),
            CONSTRAINT ck_subscription_payments_status CHECK (status IN ('pending', 'completed', 'void')),
            CONSTRAINT ck_subscription_payments_paid_time CHECK (status <> 'completed' OR paid_at IS NOT NULL),
            CONSTRAINT uq_subscription_payments_owner_id_id_currency UNIQUE (owner_id, id, currency),
            CONSTRAINT fk_subscription_payments_owner_id_users FOREIGN KEY(owner_id) REFERENCES lifevault.users (id) ON DELETE RESTRICT
        )
    """)
    op.execute('CREATE INDEX ix_subscription_payments_cycle ON lifevault.subscription_payments (owner_id, subscription_id, occurrence_on)')
    op.execute('CREATE INDEX ix_subscription_payments_owner_page ON lifevault.subscription_payments (owner_id, created_at, id)')

    op.execute("""
        CREATE TABLE lifevault.warranties (
            asset_id UUID NOT NULL,
            warranty_document_id UUID,
            provider_ciphertext BYTEA,
            starts_on DATE,
            expires_on DATE,
            verification_status VARCHAR(48) DEFAULT 'unverified' NOT NULL,
            deleted_at TIMESTAMP WITH TIME ZONE,
            owner_id UUID NOT NULL,
            id UUID DEFAULT gen_random_uuid() NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            CONSTRAINT pk_warranties PRIMARY KEY (id),
            CONSTRAINT uq_warranties_owner_id_id UNIQUE (owner_id, id),
            CONSTRAINT fk_warranties_owner_id_asset_id_assets FOREIGN KEY(owner_id, asset_id) REFERENCES lifevault.assets (owner_id, id) ON DELETE RESTRICT,
            CONSTRAINT fk_warranties_owner_id_warranty_document_id_documents FOREIGN KEY(owner_id, warranty_document_id) REFERENCES lifevault.documents (owner_id, id) ON DELETE RESTRICT,
            CONSTRAINT ck_warranties_verification_status CHECK (verification_status IN ('unverified', 'verified', 'rejected')),
            CONSTRAINT ck_warranties_expires_on_order CHECK (expires_on >= starts_on),
            CONSTRAINT fk_warranties_owner_id_users FOREIGN KEY(owner_id) REFERENCES lifevault.users (id) ON DELETE RESTRICT
        )
    """)
    op.execute('CREATE INDEX ix_warranties_asset ON lifevault.warranties (owner_id, asset_id)')
    op.execute('CREATE INDEX ix_warranties_expiry ON lifevault.warranties (owner_id, expires_on) WHERE deleted_at IS NULL AND expires_on IS NOT NULL')
    op.execute('CREATE INDEX ix_warranties_owner_page ON lifevault.warranties (owner_id, created_at, id)')

    op.execute("""
        CREATE TABLE lifevault.bill_payments (
            bill_id UUID NOT NULL,
            receipt_document_id UUID,
            amount NUMERIC(19, 4) NOT NULL,
            currency VARCHAR(3) NOT NULL,
            paid_at TIMESTAMP WITH TIME ZONE,
            status VARCHAR(48) DEFAULT 'pending' NOT NULL,
            idempotency_key UUID NOT NULL,
            owner_id UUID NOT NULL,
            id UUID DEFAULT gen_random_uuid() NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            CONSTRAINT pk_bill_payments PRIMARY KEY (id),
            CONSTRAINT uq_bill_payments_owner_id_id UNIQUE (owner_id, id),
            CONSTRAINT fk_bill_payments_owner_id_bill_id_currency_bills FOREIGN KEY(owner_id, bill_id, currency) REFERENCES lifevault.bills (owner_id, id, currency) ON DELETE RESTRICT,
            CONSTRAINT fk_bill_payments_owner_id_receipt_document_id_documents FOREIGN KEY(owner_id, receipt_document_id) REFERENCES lifevault.documents (owner_id, id) ON DELETE RESTRICT,
            CONSTRAINT uq_bill_payments_owner_id_idempotency_key UNIQUE (owner_id, idempotency_key),
            CONSTRAINT ck_bill_payments_amount_positive CHECK (amount > 0),
            CONSTRAINT ck_bill_payments_amount_nonnegative CHECK (amount >= 0 AND amount < 'Infinity'::numeric),
            CONSTRAINT ck_bill_payments_currency_code CHECK (currency ~ '^[A-Z]{3}$'),
            CONSTRAINT ck_bill_payments_status CHECK (status IN ('pending', 'completed', 'void')),
            CONSTRAINT ck_bill_payments_paid_time CHECK (status <> 'completed' OR paid_at IS NOT NULL),
            CONSTRAINT uq_bill_payments_owner_id_id_currency UNIQUE (owner_id, id, currency),
            CONSTRAINT fk_bill_payments_owner_id_users FOREIGN KEY(owner_id) REFERENCES lifevault.users (id) ON DELETE RESTRICT
        )
    """)
    op.execute('CREATE INDEX ix_bill_payments_bill ON lifevault.bill_payments (owner_id, bill_id, paid_at)')
    op.execute('CREATE INDEX ix_bill_payments_owner_page ON lifevault.bill_payments (owner_id, created_at, id)')

    op.execute("""
        CREATE TABLE lifevault.document_health_checks (
            version_id UUID NOT NULL,
            check_kind VARCHAR(48) NOT NULL,
            status VARCHAR(48) NOT NULL,
            evidence_ciphertext BYTEA,
            checked_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            owner_id UUID NOT NULL,
            id UUID DEFAULT gen_random_uuid() NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            CONSTRAINT pk_document_health_checks PRIMARY KEY (id),
            CONSTRAINT uq_document_health_checks_owner_id_id UNIQUE (owner_id, id),
            CONSTRAINT fk_document_health_checks_owner_id_version_id_document_versions FOREIGN KEY(owner_id, version_id) REFERENCES lifevault.document_versions (owner_id, id) ON DELETE CASCADE,
            CONSTRAINT ck_document_health_checks_status CHECK (status IN ('passed', 'failed', 'skipped')),
            CONSTRAINT ck_document_health_checks_check_kind_machine CHECK (check_kind ~ '^[a-z][a-z0-9_]{0,47}$'),
            CONSTRAINT fk_document_health_checks_owner_id_users FOREIGN KEY(owner_id) REFERENCES lifevault.users (id) ON DELETE RESTRICT
        )
    """)
    op.execute('CREATE INDEX ix_document_health_checks_owner_page ON lifevault.document_health_checks (owner_id, created_at, id)')
    op.execute('CREATE INDEX ix_document_health_checks_version ON lifevault.document_health_checks (owner_id, version_id, checked_at)')

    op.execute("""
        CREATE TABLE lifevault.document_redaction_jobs (
            source_version_id UUID NOT NULL,
            result_version_id UUID,
            instructions_ciphertext BYTEA NOT NULL,
            status VARCHAR(48) DEFAULT 'queued' NOT NULL,
            completed_at TIMESTAMP WITH TIME ZONE,
            failure_code VARCHAR(48),
            owner_id UUID NOT NULL,
            id UUID DEFAULT gen_random_uuid() NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            CONSTRAINT pk_document_redaction_jobs PRIMARY KEY (id),
            CONSTRAINT uq_document_redaction_jobs_owner_id_id UNIQUE (owner_id, id),
            CONSTRAINT fk_document_redaction_jobs_owner_id_source_version_id_d_c36e FOREIGN KEY(owner_id, source_version_id) REFERENCES lifevault.document_versions (owner_id, id) ON DELETE RESTRICT,
            CONSTRAINT fk_document_redaction_jobs_owner_id_result_version_id_d_9be6 FOREIGN KEY(owner_id, result_version_id) REFERENCES lifevault.document_versions (owner_id, id) ON DELETE RESTRICT,
            CONSTRAINT uq_document_redaction_jobs_result_version_id UNIQUE (result_version_id),
            CONSTRAINT ck_document_redaction_jobs_status CHECK (status IN ('queued', 'running', 'completed', 'failed', 'cancelled')),
            CONSTRAINT ck_document_redaction_jobs_independent_result CHECK (result_version_id IS NULL OR result_version_id <> source_version_id),
            CONSTRAINT ck_document_redaction_jobs_completion CHECK (status <> 'completed' OR (result_version_id IS NOT NULL AND completed_at IS NOT NULL)),
            CONSTRAINT ck_document_redaction_jobs_failure_code_machine CHECK (failure_code ~ '^[a-z][a-z0-9_]{0,47}$'),
            CONSTRAINT fk_document_redaction_jobs_owner_id_users FOREIGN KEY(owner_id) REFERENCES lifevault.users (id) ON DELETE RESTRICT
        )
    """)
    op.execute('CREATE INDEX ix_document_redaction_jobs_owner_page ON lifevault.document_redaction_jobs (owner_id, created_at, id)')
    op.execute('CREATE INDEX ix_document_redaction_jobs_source ON lifevault.document_redaction_jobs (owner_id, source_version_id)')

    op.execute("""
        CREATE TABLE lifevault.document_version_keys (
            version_id UUID NOT NULL,
            wrapped_data_key BYTEA NOT NULL,
            algorithm VARCHAR(48) DEFAULT 'AES-256-GCM' NOT NULL,
            key_provider_ref VARCHAR(160) NOT NULL,
            key_version VARCHAR(48) NOT NULL,
            format_version INTEGER DEFAULT '1' NOT NULL,
            retired_at TIMESTAMP WITH TIME ZONE,
            owner_id UUID NOT NULL,
            id UUID DEFAULT gen_random_uuid() NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            CONSTRAINT pk_document_version_keys PRIMARY KEY (id),
            CONSTRAINT uq_document_version_keys_owner_id_id UNIQUE (owner_id, id),
            CONSTRAINT fk_document_version_keys_owner_id_version_id_document_versions FOREIGN KEY(owner_id, version_id) REFERENCES lifevault.document_versions (owner_id, id) ON DELETE CASCADE,
            CONSTRAINT uq_document_version_keys_version_id_key_provider_ref_ke_0c15 UNIQUE (version_id, key_provider_ref, key_version),
            CONSTRAINT ck_document_version_keys_algorithm CHECK (algorithm IN ('AES-256-GCM')),
            CONSTRAINT ck_document_version_keys_format_version_positive CHECK (format_version > 0),
            CONSTRAINT ck_document_version_keys_wrapped_length CHECK (octet_length(wrapped_data_key) > 32),
            CONSTRAINT ck_document_version_keys_retired_at_order CHECK (retired_at >= created_at),
            CONSTRAINT fk_document_version_keys_owner_id_users FOREIGN KEY(owner_id) REFERENCES lifevault.users (id) ON DELETE RESTRICT
        )
    """)
    op.execute('CREATE INDEX ix_document_version_keys_owner_page ON lifevault.document_version_keys (owner_id, created_at, id)')
    op.execute('CREATE UNIQUE INDEX uq_document_version_keys_active ON lifevault.document_version_keys (version_id) WHERE retired_at IS NULL')

    op.execute("""
        CREATE TABLE lifevault.emergency_access_requests (
            grant_id UUID NOT NULL,
            requester_id UUID NOT NULL,
            status VARCHAR(48) DEFAULT 'pending' NOT NULL,
            eligible_at TIMESTAMP WITH TIME ZONE NOT NULL,
            expires_at TIMESTAMP WITH TIME ZONE NOT NULL,
            reviewed_at TIMESTAMP WITH TIME ZONE,
            reviewed_by_id UUID,
            revoked_at TIMESTAMP WITH TIME ZONE,
            owner_id UUID NOT NULL,
            id UUID DEFAULT gen_random_uuid() NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            CONSTRAINT pk_emergency_access_requests PRIMARY KEY (id),
            CONSTRAINT uq_emergency_access_requests_owner_id_id UNIQUE (owner_id, id),
            CONSTRAINT fk_emergency_access_requests_owner_id_grant_id_requeste_3328 FOREIGN KEY(owner_id, grant_id, requester_id) REFERENCES lifevault.emergency_access_grants (owner_id, id, grantee_id) ON DELETE RESTRICT,
            CONSTRAINT fk_emergency_access_requests_reviewed_by_id_users FOREIGN KEY(reviewed_by_id) REFERENCES lifevault.users (id) ON DELETE RESTRICT,
            CONSTRAINT ck_emergency_access_requests_status CHECK (status IN ('pending', 'approved', 'denied', 'revoked', 'expired')),
            CONSTRAINT ck_emergency_access_requests_window CHECK (eligible_at >= created_at AND expires_at > eligible_at),
            CONSTRAINT ck_emergency_access_requests_reviewed_at_pair CHECK ((reviewed_at IS NULL) = (reviewed_by_id IS NULL)),
            CONSTRAINT ck_emergency_access_requests_explicit_approval CHECK (status <> 'approved' OR (reviewed_by_id IS NOT NULL AND reviewed_by_id <> requester_id AND reviewed_at >= eligible_at AND reviewed_at < expires_at AND revoked_at IS NULL)),
            CONSTRAINT fk_emergency_access_requests_owner_id_users FOREIGN KEY(owner_id) REFERENCES lifevault.users (id) ON DELETE RESTRICT
        )
    """)
    op.execute('CREATE INDEX ix_emergency_access_requests_owner_page ON lifevault.emergency_access_requests (owner_id, created_at, id)')
    op.execute("CREATE UNIQUE INDEX uq_emergency_access_requests_pending ON lifevault.emergency_access_requests (grant_id) WHERE status = 'pending'")

    op.execute("""
        CREATE TABLE lifevault.ocr_jobs (
            version_id UUID NOT NULL,
            status VARCHAR(48) DEFAULT 'queued' NOT NULL,
            attempts INTEGER DEFAULT '0' NOT NULL,
            max_attempts INTEGER DEFAULT '3' NOT NULL,
            queued_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            started_at TIMESTAMP WITH TIME ZONE,
            completed_at TIMESTAMP WITH TIME ZONE,
            retry_at TIMESTAMP WITH TIME ZONE,
            error_code VARCHAR(48),
            engine_code VARCHAR(48) NOT NULL,
            processing_version VARCHAR(48) NOT NULL,
            owner_id UUID NOT NULL,
            id UUID DEFAULT gen_random_uuid() NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            CONSTRAINT pk_ocr_jobs PRIMARY KEY (id),
            CONSTRAINT uq_ocr_jobs_owner_id_id UNIQUE (owner_id, id),
            CONSTRAINT fk_ocr_jobs_owner_id_version_id_document_versions FOREIGN KEY(owner_id, version_id) REFERENCES lifevault.document_versions (owner_id, id) ON DELETE CASCADE,
            CONSTRAINT uq_ocr_jobs_version_id_engine_code_processing_version UNIQUE (version_id, engine_code, processing_version),
            CONSTRAINT ck_ocr_jobs_status CHECK (status IN ('queued', 'running', 'retry', 'failed', 'completed', 'cancelled')),
            CONSTRAINT ck_ocr_jobs_attempts CHECK (max_attempts > 0 AND attempts BETWEEN 0 AND max_attempts),
            CONSTRAINT ck_ocr_jobs_started_at_order CHECK (started_at >= queued_at),
            CONSTRAINT ck_ocr_jobs_completed_at_order CHECK (completed_at >= started_at),
            CONSTRAINT fk_ocr_jobs_owner_id_users FOREIGN KEY(owner_id) REFERENCES lifevault.users (id) ON DELETE RESTRICT
        )
    """)
    op.execute('CREATE INDEX ix_ocr_jobs_owner_page ON lifevault.ocr_jobs (owner_id, created_at, id)')
    op.execute('CREATE INDEX ix_ocr_jobs_queue ON lifevault.ocr_jobs (status, retry_at, queued_at)')

    op.execute("""
        CREATE TABLE lifevault.reminders (
            label_ciphertext BYTEA NOT NULL,
            status VARCHAR(48) DEFAULT 'active' NOT NULL,
            document_id UUID,
            warranty_id UUID,
            policy_id UUID,
            bill_id UUID,
            subscription_id UUID,
            maintenance_id UUID,
            cancelled_at TIMESTAMP WITH TIME ZONE,
            owner_id UUID NOT NULL,
            id UUID DEFAULT gen_random_uuid() NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            CONSTRAINT pk_reminders PRIMARY KEY (id),
            CONSTRAINT uq_reminders_owner_id_id UNIQUE (owner_id, id),
            CONSTRAINT fk_reminders_owner_id_document_id_documents FOREIGN KEY(owner_id, document_id) REFERENCES lifevault.documents (owner_id, id) ON DELETE RESTRICT,
            CONSTRAINT fk_reminders_owner_id_warranty_id_warranties FOREIGN KEY(owner_id, warranty_id) REFERENCES lifevault.warranties (owner_id, id) ON DELETE RESTRICT,
            CONSTRAINT fk_reminders_owner_id_policy_id_insurance_policies FOREIGN KEY(owner_id, policy_id) REFERENCES lifevault.insurance_policies (owner_id, id) ON DELETE RESTRICT,
            CONSTRAINT fk_reminders_owner_id_bill_id_bills FOREIGN KEY(owner_id, bill_id) REFERENCES lifevault.bills (owner_id, id) ON DELETE RESTRICT,
            CONSTRAINT fk_reminders_owner_id_subscription_id_subscriptions FOREIGN KEY(owner_id, subscription_id) REFERENCES lifevault.subscriptions (owner_id, id) ON DELETE RESTRICT,
            CONSTRAINT fk_reminders_owner_id_maintenance_id_maintenance_schedules FOREIGN KEY(owner_id, maintenance_id) REFERENCES lifevault.maintenance_schedules (owner_id, id) ON DELETE RESTRICT,
            CONSTRAINT ck_reminders_status CHECK (status IN ('active', 'paused', 'completed', 'cancelled')),
            CONSTRAINT ck_reminders_target CHECK (num_nonnulls(document_id,warranty_id,policy_id,bill_id,subscription_id,maintenance_id) <= 1),
            CONSTRAINT fk_reminders_owner_id_users FOREIGN KEY(owner_id) REFERENCES lifevault.users (id) ON DELETE RESTRICT
        )
    """)
    op.execute('CREATE INDEX ix_reminders_owner_page ON lifevault.reminders (owner_id, created_at, id)')

    op.execute("""
        CREATE TABLE lifevault.sensitive_information_detections (
            version_id UUID NOT NULL,
            finding_type VARCHAR(48) NOT NULL,
            detection_version VARCHAR(48) NOT NULL,
            count INTEGER NOT NULL,
            confidence NUMERIC(5, 4),
            findings_ciphertext BYTEA,
            review_status VARCHAR(48) DEFAULT 'pending' NOT NULL,
            owner_id UUID NOT NULL,
            id UUID DEFAULT gen_random_uuid() NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            CONSTRAINT pk_sensitive_information_detections PRIMARY KEY (id),
            CONSTRAINT uq_sensitive_information_detections_owner_id_id UNIQUE (owner_id, id),
            CONSTRAINT fk_sensitive_information_detections_owner_id_version_id_2566 FOREIGN KEY(owner_id, version_id) REFERENCES lifevault.document_versions (owner_id, id) ON DELETE CASCADE,
            CONSTRAINT uq_sensitive_information_detections_version_id_detectio_8169 UNIQUE (version_id, detection_version, finding_type),
            CONSTRAINT ck_sensitive_information_detections_count_positive CHECK (count > 0),
            CONSTRAINT ck_sensitive_information_detections_finding_type_machine CHECK (finding_type ~ '^[a-z][a-z0-9_]{0,47}$'),
            CONSTRAINT ck_sensitive_information_detections_confidence CHECK (confidence BETWEEN 0 AND 1),
            CONSTRAINT ck_sensitive_information_detections_review_status CHECK (review_status IN ('pending', 'verified', 'dismissed')),
            CONSTRAINT fk_sensitive_information_detections_owner_id_users FOREIGN KEY(owner_id) REFERENCES lifevault.users (id) ON DELETE RESTRICT
        )
    """)
    op.execute('CREATE INDEX ix_sensitive_information_detections_owner_page ON lifevault.sensitive_information_detections (owner_id, created_at, id)')

    op.execute("""
        CREATE TABLE lifevault.share_access_events (
            shared_link_id UUID,
            grant_id UUID,
            actor_id UUID,
            action VARCHAR(48) NOT NULL,
            outcome VARCHAR(48) NOT NULL,
            owner_id UUID NOT NULL,
            id UUID DEFAULT gen_random_uuid() NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            CONSTRAINT pk_share_access_events PRIMARY KEY (id),
            CONSTRAINT uq_share_access_events_owner_id_id UNIQUE (owner_id, id),
            CONSTRAINT fk_share_access_events_owner_id_shared_link_id_shared_links FOREIGN KEY(owner_id, shared_link_id) REFERENCES lifevault.shared_links (owner_id, id) ON DELETE RESTRICT,
            CONSTRAINT fk_share_access_events_owner_id_grant_id_document_access_grants FOREIGN KEY(owner_id, grant_id) REFERENCES lifevault.document_access_grants (owner_id, id) ON DELETE RESTRICT,
            CONSTRAINT fk_share_access_events_actor_id_users FOREIGN KEY(actor_id) REFERENCES lifevault.users (id) ON DELETE SET NULL,
            CONSTRAINT ck_share_access_events_one_source CHECK (num_nonnulls(shared_link_id,grant_id) = 1),
            CONSTRAINT ck_share_access_events_action CHECK (action IN ('view', 'download')),
            CONSTRAINT ck_share_access_events_outcome CHECK (outcome IN ('granted', 'denied')),
            CONSTRAINT fk_share_access_events_owner_id_users FOREIGN KEY(owner_id) REFERENCES lifevault.users (id) ON DELETE RESTRICT
        )
    """)
    op.execute('CREATE INDEX ix_share_access_events_grant ON lifevault.share_access_events (owner_id, grant_id)')
    op.execute('CREATE INDEX ix_share_access_events_link ON lifevault.share_access_events (owner_id, shared_link_id)')
    op.execute('CREATE INDEX ix_share_access_events_owner_page ON lifevault.share_access_events (owner_id, created_at, id)')

    op.execute("""
        CREATE TABLE lifevault.user_profiles (
            display_name VARCHAR(160) NOT NULL,
            profile_image_version_id UUID,
            language VARCHAR(35) DEFAULT 'en' NOT NULL,
            timezone VARCHAR(64) DEFAULT 'UTC' NOT NULL,
            theme VARCHAR(48) DEFAULT 'system' NOT NULL,
            preferred_currency VARCHAR(3) NOT NULL,
            notification_enabled BOOLEAN DEFAULT 'true' NOT NULL,
            owner_id UUID NOT NULL,
            id UUID DEFAULT gen_random_uuid() NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            CONSTRAINT pk_user_profiles PRIMARY KEY (id),
            CONSTRAINT uq_user_profiles_owner_id_id UNIQUE (owner_id, id),
            CONSTRAINT uq_user_profiles_owner_id UNIQUE (owner_id),
            CONSTRAINT fk_user_profiles_owner_id_profile_image_version_id_docu_55ab FOREIGN KEY(owner_id, profile_image_version_id) REFERENCES lifevault.document_versions (owner_id, id) ON DELETE RESTRICT,
            CONSTRAINT ck_user_profiles_preferred_currency_code CHECK (preferred_currency ~ '^[A-Z]{3}$'),
            CONSTRAINT ck_user_profiles_theme CHECK (theme IN ('system', 'light', 'dark')),
            CONSTRAINT fk_user_profiles_owner_id_users FOREIGN KEY(owner_id) REFERENCES lifevault.users (id) ON DELETE RESTRICT
        )
    """)
    op.execute('CREATE INDEX ix_user_profiles_owner_page ON lifevault.user_profiles (owner_id, created_at, id)')

    op.execute("""
        CREATE TABLE lifevault.warranty_claims (
            warranty_id UUID NOT NULL,
            status VARCHAR(48) DEFAULT 'submitted' NOT NULL,
            claim_reference_ciphertext BYTEA,
            submitted_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            closed_at TIMESTAMP WITH TIME ZONE,
            outcomes_ciphertext BYTEA,
            owner_id UUID NOT NULL,
            id UUID DEFAULT gen_random_uuid() NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            CONSTRAINT pk_warranty_claims PRIMARY KEY (id),
            CONSTRAINT uq_warranty_claims_owner_id_id UNIQUE (owner_id, id),
            CONSTRAINT fk_warranty_claims_owner_id_warranty_id_warranties FOREIGN KEY(owner_id, warranty_id) REFERENCES lifevault.warranties (owner_id, id) ON DELETE RESTRICT,
            CONSTRAINT ck_warranty_claims_status CHECK (status IN ('submitted', 'review', 'approved', 'denied', 'closed')),
            CONSTRAINT ck_warranty_claims_closed_at_order CHECK (closed_at >= submitted_at),
            CONSTRAINT fk_warranty_claims_owner_id_users FOREIGN KEY(owner_id) REFERENCES lifevault.users (id) ON DELETE RESTRICT
        )
    """)
    op.execute('CREATE INDEX ix_warranty_claims_owner_page ON lifevault.warranty_claims (owner_id, created_at, id)')
    op.execute('CREATE INDEX ix_warranty_claims_warranty ON lifevault.warranty_claims (owner_id, warranty_id)')

    op.execute("""
        CREATE TABLE lifevault.expenses (
            category_id UUID NOT NULL,
            invoice_document_id UUID,
            bill_payment_id UUID,
            subscription_payment_id UUID,
            description_ciphertext BYTEA,
            amount NUMERIC(19, 4) NOT NULL,
            currency VARCHAR(3) NOT NULL,
            occurred_on DATE NOT NULL,
            posting_key UUID NOT NULL,
            deleted_at TIMESTAMP WITH TIME ZONE,
            owner_id UUID NOT NULL,
            id UUID DEFAULT gen_random_uuid() NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            CONSTRAINT pk_expenses PRIMARY KEY (id),
            CONSTRAINT uq_expenses_owner_id_id UNIQUE (owner_id, id),
            CONSTRAINT fk_expenses_category_id_expense_categories FOREIGN KEY(category_id) REFERENCES lifevault.expense_categories (id) ON DELETE RESTRICT,
            CONSTRAINT fk_expenses_owner_id_invoice_document_id_documents FOREIGN KEY(owner_id, invoice_document_id) REFERENCES lifevault.documents (owner_id, id) ON DELETE RESTRICT,
            CONSTRAINT fk_expenses_owner_id_bill_payment_id_currency_bill_payments FOREIGN KEY(owner_id, bill_payment_id, currency) REFERENCES lifevault.bill_payments (owner_id, id, currency) ON DELETE RESTRICT,
            CONSTRAINT fk_expenses_owner_id_subscription_payment_id_currency_s_de70 FOREIGN KEY(owner_id, subscription_payment_id, currency) REFERENCES lifevault.subscription_payments (owner_id, id, currency) ON DELETE RESTRICT,
            CONSTRAINT ck_expenses_amount_nonnegative CHECK (amount >= 0 AND amount < 'Infinity'::numeric),
            CONSTRAINT ck_expenses_currency_code CHECK (currency ~ '^[A-Z]{3}$'),
            CONSTRAINT ck_expenses_one_payment CHECK (num_nonnulls(bill_payment_id,subscription_payment_id) <= 1),
            CONSTRAINT uq_expenses_owner_id_posting_key UNIQUE (owner_id, posting_key),
            CONSTRAINT fk_expenses_owner_id_users FOREIGN KEY(owner_id) REFERENCES lifevault.users (id) ON DELETE RESTRICT
        )
    """)
    op.execute('CREATE INDEX ix_expenses_analytics ON lifevault.expenses (owner_id, currency, occurred_on) WHERE deleted_at IS NULL')
    op.execute('CREATE INDEX ix_expenses_owner_page ON lifevault.expenses (owner_id, created_at, id)')
    op.execute('CREATE UNIQUE INDEX uq_expenses_bill_payment ON lifevault.expenses (owner_id, bill_payment_id) WHERE bill_payment_id IS NOT NULL')
    op.execute('CREATE UNIQUE INDEX uq_expenses_invoice ON lifevault.expenses (owner_id, invoice_document_id) WHERE invoice_document_id IS NOT NULL')
    op.execute('CREATE UNIQUE INDEX uq_expenses_subscription_payment ON lifevault.expenses (owner_id, subscription_payment_id) WHERE subscription_payment_id IS NOT NULL')

    op.execute("""
        CREATE TABLE lifevault.ocr_results (
            job_id UUID NOT NULL,
            extracted_text_ciphertext BYTEA,
            structured_data_ciphertext BYTEA,
            confidence NUMERIC(5, 4),
            extraction_schema_version INTEGER NOT NULL,
            review_status VARCHAR(48) DEFAULT 'pending' NOT NULL,
            verified_at TIMESTAMP WITH TIME ZONE,
            owner_id UUID NOT NULL,
            id UUID DEFAULT gen_random_uuid() NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            CONSTRAINT pk_ocr_results PRIMARY KEY (id),
            CONSTRAINT uq_ocr_results_owner_id_id UNIQUE (owner_id, id),
            CONSTRAINT fk_ocr_results_owner_id_job_id_ocr_jobs FOREIGN KEY(owner_id, job_id) REFERENCES lifevault.ocr_jobs (owner_id, id) ON DELETE CASCADE,
            CONSTRAINT uq_ocr_results_job_id UNIQUE (job_id),
            CONSTRAINT ck_ocr_results_extraction_schema_version_positive CHECK (extraction_schema_version > 0),
            CONSTRAINT ck_ocr_results_confidence CHECK (confidence BETWEEN 0 AND 1),
            CONSTRAINT ck_ocr_results_review_status CHECK (review_status IN ('pending', 'verified', 'rejected')),
            CONSTRAINT ck_ocr_results_content CHECK (extracted_text_ciphertext IS NOT NULL OR structured_data_ciphertext IS NOT NULL),
            CONSTRAINT fk_ocr_results_owner_id_users FOREIGN KEY(owner_id) REFERENCES lifevault.users (id) ON DELETE RESTRICT
        )
    """)
    op.execute('CREATE INDEX ix_ocr_results_owner_page ON lifevault.ocr_results (owner_id, created_at, id)')

    op.execute("""
        CREATE TABLE lifevault.reminder_rules (
            reminder_id UUID NOT NULL,
            timezone VARCHAR(64) NOT NULL,
            recurrence_rule VARCHAR(160),
            anchor_at TIMESTAMP WITH TIME ZONE NOT NULL,
            lead_minutes INTEGER DEFAULT '0' NOT NULL,
            enabled BOOLEAN DEFAULT 'true' NOT NULL,
            owner_id UUID NOT NULL,
            id UUID DEFAULT gen_random_uuid() NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            CONSTRAINT pk_reminder_rules PRIMARY KEY (id),
            CONSTRAINT uq_reminder_rules_owner_id_id UNIQUE (owner_id, id),
            CONSTRAINT fk_reminder_rules_owner_id_reminder_id_reminders FOREIGN KEY(owner_id, reminder_id) REFERENCES lifevault.reminders (owner_id, id) ON DELETE CASCADE,
            CONSTRAINT ck_reminder_rules_lead_minutes CHECK (lead_minutes >= 0),
            CONSTRAINT fk_reminder_rules_owner_id_users FOREIGN KEY(owner_id) REFERENCES lifevault.users (id) ON DELETE RESTRICT
        )
    """)
    op.execute('CREATE INDEX ix_reminder_rules_owner_page ON lifevault.reminder_rules (owner_id, created_at, id)')
    op.execute('CREATE INDEX ix_reminder_rules_reminder ON lifevault.reminder_rules (owner_id, reminder_id)')

    op.execute("""
        CREATE TABLE lifevault.ocr_corrections (
            result_id UUID NOT NULL,
            editor_id UUID NOT NULL,
            revised_data_ciphertext BYTEA NOT NULL,
            owner_id UUID NOT NULL,
            id UUID DEFAULT gen_random_uuid() NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            CONSTRAINT pk_ocr_corrections PRIMARY KEY (id),
            CONSTRAINT uq_ocr_corrections_owner_id_id UNIQUE (owner_id, id),
            CONSTRAINT fk_ocr_corrections_owner_id_result_id_ocr_results FOREIGN KEY(owner_id, result_id) REFERENCES lifevault.ocr_results (owner_id, id) ON DELETE CASCADE,
            CONSTRAINT fk_ocr_corrections_editor_id_users FOREIGN KEY(editor_id) REFERENCES lifevault.users (id) ON DELETE RESTRICT,
            CONSTRAINT fk_ocr_corrections_owner_id_users FOREIGN KEY(owner_id) REFERENCES lifevault.users (id) ON DELETE RESTRICT
        )
    """)
    op.execute('CREATE INDEX ix_ocr_corrections_owner_page ON lifevault.ocr_corrections (owner_id, created_at, id)')
    op.execute('CREATE INDEX ix_ocr_corrections_result ON lifevault.ocr_corrections (owner_id, result_id)')

    op.execute("""
        CREATE TABLE lifevault.reminder_occurrences (
            rule_id UUID NOT NULL,
            scheduled_at TIMESTAMP WITH TIME ZONE NOT NULL,
            available_at TIMESTAMP WITH TIME ZONE NOT NULL,
            status VARCHAR(48) DEFAULT 'pending' NOT NULL,
            snoozed_until TIMESTAMP WITH TIME ZONE,
            dismissed_at TIMESTAMP WITH TIME ZONE,
            completed_at TIMESTAMP WITH TIME ZONE,
            owner_id UUID NOT NULL,
            id UUID DEFAULT gen_random_uuid() NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            CONSTRAINT pk_reminder_occurrences PRIMARY KEY (id),
            CONSTRAINT uq_reminder_occurrences_owner_id_id UNIQUE (owner_id, id),
            CONSTRAINT fk_reminder_occurrences_owner_id_rule_id_reminder_rules FOREIGN KEY(owner_id, rule_id) REFERENCES lifevault.reminder_rules (owner_id, id) ON DELETE CASCADE,
            CONSTRAINT uq_reminder_occurrences_rule_id_scheduled_at UNIQUE (rule_id, scheduled_at),
            CONSTRAINT ck_reminder_occurrences_status CHECK (status IN ('pending', 'snoozed', 'completed', 'dismissed', 'cancelled')),
            CONSTRAINT ck_reminder_occurrences_snooze_state CHECK (status <> 'snoozed' OR snoozed_until IS NOT NULL),
            CONSTRAINT ck_reminder_occurrences_completion_state CHECK (status <> 'completed' OR completed_at IS NOT NULL),
            CONSTRAINT ck_reminder_occurrences_dismissal_state CHECK (status <> 'dismissed' OR dismissed_at IS NOT NULL),
            CONSTRAINT fk_reminder_occurrences_owner_id_users FOREIGN KEY(owner_id) REFERENCES lifevault.users (id) ON DELETE RESTRICT
        )
    """)
    op.execute("CREATE INDEX ix_reminder_occurrences_due ON lifevault.reminder_occurrences (available_at) WHERE status IN ('pending','snoozed')")
    op.execute('CREATE INDEX ix_reminder_occurrences_owner_page ON lifevault.reminder_occurrences (owner_id, created_at, id)')

    op.execute("""
        CREATE TABLE lifevault.background_jobs (
            occurrence_id UUID,
            ocr_job_id UUID,
            kind VARCHAR(48) NOT NULL,
            status VARCHAR(48) DEFAULT 'queued' NOT NULL,
            idempotency_key UUID NOT NULL,
            due_at TIMESTAMP WITH TIME ZONE NOT NULL,
            attempt_count INTEGER DEFAULT '0' NOT NULL,
            max_attempts INTEGER DEFAULT '3' NOT NULL,
            lease_until TIMESTAMP WITH TIME ZONE,
            claim_token UUID,
            last_failure_code VARCHAR(48),
            owner_id UUID NOT NULL,
            id UUID DEFAULT gen_random_uuid() NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            CONSTRAINT pk_background_jobs PRIMARY KEY (id),
            CONSTRAINT uq_background_jobs_owner_id_id UNIQUE (owner_id, id),
            CONSTRAINT fk_background_jobs_owner_id_occurrence_id_reminder_occurrences FOREIGN KEY(owner_id, occurrence_id) REFERENCES lifevault.reminder_occurrences (owner_id, id) ON DELETE RESTRICT,
            CONSTRAINT fk_background_jobs_owner_id_ocr_job_id_ocr_jobs FOREIGN KEY(owner_id, ocr_job_id) REFERENCES lifevault.ocr_jobs (owner_id, id) ON DELETE RESTRICT,
            CONSTRAINT uq_background_jobs_owner_id_idempotency_key UNIQUE (owner_id, idempotency_key),
            CONSTRAINT ck_background_jobs_one_target CHECK (num_nonnulls(occurrence_id,ocr_job_id) <= 1),
            CONSTRAINT ck_background_jobs_attempts CHECK (max_attempts > 0 AND attempt_count BETWEEN 0 AND max_attempts),
            CONSTRAINT ck_background_jobs_lease_until_pair CHECK ((lease_until IS NULL) = (claim_token IS NULL)),
            CONSTRAINT ck_background_jobs_last_failure_code_machine CHECK (last_failure_code ~ '^[a-z][a-z0-9_]{0,47}$'),
            CONSTRAINT ck_background_jobs_status CHECK (status IN ('queued', 'running', 'retry', 'completed', 'failed', 'cancelled')),
            CONSTRAINT fk_background_jobs_owner_id_users FOREIGN KEY(owner_id) REFERENCES lifevault.users (id) ON DELETE RESTRICT
        )
    """)
    op.execute('CREATE INDEX ix_background_jobs_due ON lifevault.background_jobs (status, due_at)')
    op.execute("CREATE INDEX ix_background_jobs_lease ON lifevault.background_jobs (lease_until) WHERE status = 'running'")
    op.execute('CREATE INDEX ix_background_jobs_owner_page ON lifevault.background_jobs (owner_id, created_at, id)')

    op.execute("""
        CREATE TABLE lifevault.notifications (
            occurrence_id UUID,
            channel_id UUID NOT NULL,
            notification_type VARCHAR(48) NOT NULL,
            payload_ciphertext BYTEA,
            read_at TIMESTAMP WITH TIME ZONE,
            delivered_at TIMESTAMP WITH TIME ZONE,
            dedupe_key UUID NOT NULL,
            owner_id UUID NOT NULL,
            id UUID DEFAULT gen_random_uuid() NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            CONSTRAINT pk_notifications PRIMARY KEY (id),
            CONSTRAINT uq_notifications_owner_id_id UNIQUE (owner_id, id),
            CONSTRAINT fk_notifications_owner_id_occurrence_id_reminder_occurrences FOREIGN KEY(owner_id, occurrence_id) REFERENCES lifevault.reminder_occurrences (owner_id, id) ON DELETE RESTRICT,
            CONSTRAINT fk_notifications_channel_id_notification_channels FOREIGN KEY(channel_id) REFERENCES lifevault.notification_channels (id) ON DELETE RESTRICT,
            CONSTRAINT uq_notifications_owner_id_dedupe_key UNIQUE (owner_id, dedupe_key),
            CONSTRAINT ck_notifications_read_at_order CHECK (read_at >= created_at),
            CONSTRAINT fk_notifications_owner_id_users FOREIGN KEY(owner_id) REFERENCES lifevault.users (id) ON DELETE RESTRICT
        )
    """)
    op.execute('CREATE INDEX ix_notifications_owner_page ON lifevault.notifications (owner_id, created_at, id)')
    op.execute('CREATE INDEX ix_notifications_unread ON lifevault.notifications (owner_id, created_at, id) WHERE read_at IS NULL')
    op.execute('CREATE UNIQUE INDEX uq_notifications_occurrence_channel ON lifevault.notifications (occurrence_id, channel_id) WHERE occurrence_id IS NOT NULL')

    op.execute("""
        CREATE TABLE lifevault.job_execution_ledger (
            job_id UUID NOT NULL,
            execution_key UUID NOT NULL,
            attempt_number INTEGER NOT NULL,
            status VARCHAR(48) NOT NULL,
            started_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            ended_at TIMESTAMP WITH TIME ZONE,
            failure_code VARCHAR(48),
            owner_id UUID NOT NULL,
            id UUID DEFAULT gen_random_uuid() NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            CONSTRAINT pk_job_execution_ledger PRIMARY KEY (id),
            CONSTRAINT uq_job_execution_ledger_owner_id_id UNIQUE (owner_id, id),
            CONSTRAINT fk_job_execution_ledger_owner_id_job_id_background_jobs FOREIGN KEY(owner_id, job_id) REFERENCES lifevault.background_jobs (owner_id, id) ON DELETE CASCADE,
            CONSTRAINT uq_job_execution_ledger_execution_key UNIQUE (execution_key),
            CONSTRAINT uq_job_execution_ledger_job_id_attempt_number UNIQUE (job_id, attempt_number),
            CONSTRAINT ck_job_execution_ledger_attempt_number_positive CHECK (attempt_number > 0),
            CONSTRAINT ck_job_execution_ledger_status CHECK (status IN ('running', 'completed', 'failed', 'expired')),
            CONSTRAINT ck_job_execution_ledger_ended_at_order CHECK (ended_at >= started_at),
            CONSTRAINT ck_job_execution_ledger_failure_code_machine CHECK (failure_code ~ '^[a-z][a-z0-9_]{0,47}$'),
            CONSTRAINT fk_job_execution_ledger_owner_id_users FOREIGN KEY(owner_id) REFERENCES lifevault.users (id) ON DELETE RESTRICT
        )
    """)
    op.execute('CREATE INDEX ix_job_execution_ledger_owner_page ON lifevault.job_execution_ledger (owner_id, created_at, id)')
    op.execute("CREATE UNIQUE INDEX uq_job_execution_ledger_completed_once ON lifevault.job_execution_ledger (job_id) WHERE status = 'completed'")

    op.execute("""
        CREATE TABLE lifevault.notification_delivery_attempts (
            notification_id UUID NOT NULL,
            attempt_number INTEGER NOT NULL,
            status VARCHAR(48) DEFAULT 'pending' NOT NULL,
            available_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            attempted_at TIMESTAMP WITH TIME ZONE,
            failure_code VARCHAR(48),
            provider_idempotency_key UUID NOT NULL,
            owner_id UUID NOT NULL,
            id UUID DEFAULT gen_random_uuid() NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            CONSTRAINT pk_notification_delivery_attempts PRIMARY KEY (id),
            CONSTRAINT uq_notification_delivery_attempts_owner_id_id UNIQUE (owner_id, id),
            CONSTRAINT fk_notification_delivery_attempts_owner_id_notification_c42a FOREIGN KEY(owner_id, notification_id) REFERENCES lifevault.notifications (owner_id, id) ON DELETE CASCADE,
            CONSTRAINT uq_notification_delivery_attempts_notification_id_attem_3355 UNIQUE (notification_id, attempt_number),
            CONSTRAINT uq_notification_delivery_attempts_provider_idempotency_key UNIQUE (provider_idempotency_key),
            CONSTRAINT ck_notification_delivery_attempts_attempt_number_positive CHECK (attempt_number > 0),
            CONSTRAINT ck_notification_delivery_attempts_status CHECK (status IN ('pending', 'sending', 'delivered', 'failed', 'retry')),
            CONSTRAINT ck_notification_delivery_attempts_failure_code_machine CHECK (failure_code ~ '^[a-z][a-z0-9_]{0,47}$'),
            CONSTRAINT fk_notification_delivery_attempts_owner_id_users FOREIGN KEY(owner_id) REFERENCES lifevault.users (id) ON DELETE RESTRICT
        )
    """)
    op.execute('CREATE INDEX ix_notification_delivery_attempts_owner_page ON lifevault.notification_delivery_attempts (owner_id, created_at, id)')
    op.execute("CREATE INDEX ix_notification_delivery_attempts_retry ON lifevault.notification_delivery_attempts (available_at) WHERE status IN ('pending','retry')")

    op.execute(
        'GRANT SELECT ON TABLE '
        'lifevault.asset_categories, '
        'lifevault.bill_categories, '
        'lifevault.categories, '
        'lifevault.expense_categories, '
        'lifevault.insurance_types, '
        'lifevault.notification_channels, '
        'lifevault.roles TO lifevault_app'
    )
    op.execute(
        'GRANT SELECT, INSERT ON TABLE '
        'lifevault.audit_logs, '
        'lifevault.security_events, '
        'lifevault.share_access_events TO lifevault_app'
    )
    op.execute(
        'GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE '
        'lifevault.asset_documents, '
        'lifevault.assets, '
        'lifevault.background_jobs, '
        'lifevault.backup_metadata, '
        'lifevault.bill_payments, '
        'lifevault.bills, '
        'lifevault.document_access_grants, '
        'lifevault.document_favorites, '
        'lifevault.document_health_checks, '
        'lifevault.document_redaction_jobs, '
        'lifevault.document_tags, '
        'lifevault.document_version_keys, '
        'lifevault.document_versions, '
        'lifevault.documents, '
        'lifevault.email_verification_tokens, '
        'lifevault.emergency_access_grants, '
        'lifevault.emergency_access_requests, '
        'lifevault.expenses, '
        'lifevault.family_groups, '
        'lifevault.family_invitations, '
        'lifevault.family_members, '
        'lifevault.family_permissions, '
        'lifevault.family_profiles, '
        'lifevault.folders, '
        'lifevault.insurance_documents, '
        'lifevault.insurance_policies, '
        'lifevault.insurance_renewals, '
        'lifevault.job_execution_ledger, '
        'lifevault.maintenance_schedules, '
        'lifevault.notification_delivery_attempts, '
        'lifevault.notification_preferences, '
        'lifevault.notifications, '
        'lifevault.ocr_corrections, '
        'lifevault.ocr_jobs, '
        'lifevault.ocr_results, '
        'lifevault.password_reset_tokens, '
        'lifevault.recovery_codes, '
        'lifevault.reminder_occurrences, '
        'lifevault.reminder_rules, '
        'lifevault.reminders, '
        'lifevault.sensitive_information_detections, '
        'lifevault.service_records, '
        'lifevault.shared_links, '
        'lifevault.subscription_payments, '
        'lifevault.subscriptions, '
        'lifevault.tags, '
        'lifevault.user_profiles, '
        'lifevault.user_roles, '
        'lifevault.user_security_settings, '
        'lifevault.user_sessions, '
        'lifevault.users, '
        'lifevault.warranties, '
        'lifevault.warranty_claims TO lifevault_app'
    )


def downgrade() -> None:
    if op.get_context().as_sql:
        raise RuntimeError("Offline downgrade is disabled.")
    database = op.get_bind().scalar(text("SELECT current_database()"))
    if not database.startswith("lifevault_test_"):
        raise RuntimeError("Downgrade is restricted to disposable LifeVault databases.")
    op.drop_table("notification_delivery_attempts", schema="lifevault")
    op.drop_table("job_execution_ledger", schema="lifevault")
    op.drop_table("notifications", schema="lifevault")
    op.drop_table("background_jobs", schema="lifevault")
    op.drop_table("reminder_occurrences", schema="lifevault")
    op.drop_table("ocr_corrections", schema="lifevault")
    op.drop_table("reminder_rules", schema="lifevault")
    op.drop_table("ocr_results", schema="lifevault")
    op.drop_table("expenses", schema="lifevault")
    op.drop_table("warranty_claims", schema="lifevault")
    op.drop_table("user_profiles", schema="lifevault")
    op.drop_table("share_access_events", schema="lifevault")
    op.drop_table("sensitive_information_detections", schema="lifevault")
    op.drop_table("reminders", schema="lifevault")
    op.drop_table("ocr_jobs", schema="lifevault")
    op.drop_table("emergency_access_requests", schema="lifevault")
    op.drop_table("document_version_keys", schema="lifevault")
    op.drop_table("document_redaction_jobs", schema="lifevault")
    op.drop_table("document_health_checks", schema="lifevault")
    op.drop_table("bill_payments", schema="lifevault")
    op.drop_table("warranties", schema="lifevault")
    op.drop_table("subscription_payments", schema="lifevault")
    op.drop_table("shared_links", schema="lifevault")
    op.drop_table("service_records", schema="lifevault")
    op.drop_table("insurance_documents", schema="lifevault")
    op.drop_table("emergency_access_grants", schema="lifevault")
    op.drop_table("document_versions", schema="lifevault")
    op.drop_table("document_tags", schema="lifevault")
    op.drop_table("document_favorites", schema="lifevault")
    op.drop_table("document_access_grants", schema="lifevault")
    op.drop_table("bills", schema="lifevault")
    op.drop_table("asset_documents", schema="lifevault")
    op.drop_table("family_permissions", schema="lifevault")
    op.drop_table("documents", schema="lifevault")
    op.drop_table("family_profiles", schema="lifevault")
    op.drop_table("maintenance_schedules", schema="lifevault")
    op.drop_table("insurance_renewals", schema="lifevault")
    op.drop_table("family_members", schema="lifevault")
    op.drop_table("family_invitations", schema="lifevault")
    op.drop_table("user_sessions", schema="lifevault")
    op.drop_table("user_security_settings", schema="lifevault")
    op.drop_table("user_roles", schema="lifevault")
    op.drop_table("tags", schema="lifevault")
    op.drop_table("subscriptions", schema="lifevault")
    op.drop_table("security_events", schema="lifevault")
    op.drop_table("recovery_codes", schema="lifevault")
    op.drop_table("password_reset_tokens", schema="lifevault")
    op.drop_table("notification_preferences", schema="lifevault")
    op.drop_table("insurance_policies", schema="lifevault")
    op.drop_table("folders", schema="lifevault")
    op.drop_table("family_groups", schema="lifevault")
    op.drop_table("email_verification_tokens", schema="lifevault")
    op.drop_table("backup_metadata", schema="lifevault")
    op.drop_table("audit_logs", schema="lifevault")
    op.drop_table("assets", schema="lifevault")
    op.drop_table("users", schema="lifevault")
    op.drop_table("scheduler_jobs", schema="lifevault")
    op.drop_table("roles", schema="lifevault")
    op.drop_table("notification_channels", schema="lifevault")
    op.drop_table("insurance_types", schema="lifevault")
    op.drop_table("expense_categories", schema="lifevault")
    op.drop_table("categories", schema="lifevault")
    op.drop_table("bill_categories", schema="lifevault")
    op.drop_table("asset_categories", schema="lifevault")
