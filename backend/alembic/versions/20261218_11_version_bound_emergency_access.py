"""Bind emergency access grants to document versions."""

from alembic import op
import sqlalchemy as sa


revision = "20261218_11"
down_revision = "20261216_10"
branch_labels = None
depends_on = None

SCHEMA = "lifevault"


def upgrade():
    op.add_column(
        "emergency_access_grants",
        sa.Column("version_id", sa.Uuid(), nullable=True),
        schema=SCHEMA,
    )

    op.execute(
        """
        UPDATE lifevault.emergency_access_grants
        SET revoked_at = CURRENT_TIMESTAMP
        WHERE version_id IS NULL
          AND revoked_at IS NULL
        """
    )

    op.execute(
        """
        UPDATE lifevault.emergency_access_requests
        SET status = 'revoked',
            revoked_at = CURRENT_TIMESTAMP
        WHERE status IN ('pending', 'approved')
          AND EXISTS (
              SELECT 1
              FROM lifevault.emergency_access_grants AS grant_row
              WHERE grant_row.id = emergency_access_requests.grant_id
                AND grant_row.owner_id = emergency_access_requests.owner_id
                AND grant_row.revoked_at IS NOT NULL
          )
        """
    )

    op.create_foreign_key(
        "fk_emergency_access_grants_version_binding",
        "emergency_access_grants",
        "document_versions",
        ["owner_id", "document_id", "version_id"],
        ["owner_id", "document_id", "id"],
        source_schema=SCHEMA,
        referent_schema=SCHEMA,
        ondelete="RESTRICT",
    )

    op.create_check_constraint(
        op.f("ck_emergency_access_grants_active_version_required"),
        "emergency_access_grants",
        "version_id IS NOT NULL OR revoked_at IS NOT NULL",
        schema=SCHEMA,
    )

    op.create_index(
        "ix_emergency_access_grants_version",
        "emergency_access_grants",
        ["version_id"],
        schema=SCHEMA,
    )


def downgrade():
    database = op.get_bind().execute(
        sa.text("SELECT current_database()")
    ).scalar_one()

    if not database.startswith("lifevault_test_"):
        raise RuntimeError(
            "Emergency access downgrade restricted to test databases"
        )

    op.execute(
        """
        UPDATE lifevault.emergency_access_requests
        SET status = 'revoked',
            revoked_at = CURRENT_TIMESTAMP
        WHERE status IN ('pending', 'approved')
        """
    )

    op.execute(
        """
        UPDATE lifevault.emergency_access_grants
        SET revoked_at = CURRENT_TIMESTAMP
        WHERE revoked_at IS NULL
        """
    )

    op.drop_index(
        "ix_emergency_access_grants_version",
        table_name="emergency_access_grants",
        schema=SCHEMA,
    )

    op.drop_constraint(
        op.f("ck_emergency_access_grants_active_version_required"),
        "emergency_access_grants",
        type_="check",
        schema=SCHEMA,
    )

    op.drop_constraint(
        "fk_emergency_access_grants_version_binding",
        "emergency_access_grants",
        type_="foreignkey",
        schema=SCHEMA,
    )

    op.drop_column(
        "emergency_access_grants",
        "version_id",
        schema=SCHEMA,
    )
