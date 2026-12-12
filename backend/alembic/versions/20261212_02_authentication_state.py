"""Account authentication state and persisted abuse limits."""
import sqlalchemy as sa

from alembic import op

revision = "20261212_02"
down_revision = "20261211_01"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "auth_state",
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("lifevault.users.id", name="fk_auth_state_user_id_users", ondelete="CASCADE"), primary_key=True),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("notice_version", sa.String(24), nullable=False),
        sa.Column("pending_totp", sa.LargeBinary()),
        sa.Column("pending_until", sa.DateTime(timezone=True)),
        sa.Column("last_totp_step", sa.BigInteger()),
        sa.CheckConstraint("(pending_totp IS NULL) = (pending_until IS NULL)", name="ck_auth_state_pending_pair"),
        sa.PrimaryKeyConstraint("user_id", name="pk_auth_state"),
        schema="lifevault",
    )
    op.create_table(
        "auth_rate_buckets",
        sa.Column("bucket", sa.LargeBinary(), primary_key=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.CheckConstraint("octet_length(bucket) = 32", name="ck_auth_rate_buckets_bucket_length"),
        sa.CheckConstraint("attempts > 0", name="ck_auth_rate_buckets_positive_attempts"),
        sa.PrimaryKeyConstraint("bucket", name="pk_auth_rate_buckets"),
        schema="lifevault",
    )
    op.create_index("ix_auth_rate_buckets_expires_at", "auth_rate_buckets", ["expires_at"], schema="lifevault")
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON lifevault.auth_state, lifevault.auth_rate_buckets TO lifevault_app")


def downgrade():
    if op.get_context().as_sql or not op.get_bind().scalar(sa.text("SELECT current_database()")).startswith("lifevault_test_"):
        raise RuntimeError("Downgrade is restricted to disposable LifeVault databases.")
    op.drop_table("auth_rate_buckets", schema="lifevault")
    op.drop_table("auth_state", schema="lifevault")
