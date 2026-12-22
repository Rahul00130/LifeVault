
"""Bind direct document grants to explicit encrypted versions."""

from alembic import op
import sqlalchemy as sa

revision = "20261216_09"
down_revision = "20261213_08"
branch_labels = None
depends_on = None

SCHEMA = "lifevault"


def upgrade():
    op.create_unique_constraint(
        "uq_document_versions_share_binding",
        "document_versions",
        ["owner_id", "document_id", "id"],
        schema=SCHEMA,
    )

    op.add_column(
        "document_access_grants",
        sa.Column("version_id", sa.Uuid(), nullable=True),
        schema=SCHEMA,
    )

    op.execute(sa.text("""
        UPDATE lifevault.document_access_grants
        SET revoked_at = CURRENT_TIMESTAMP
        WHERE version_id IS NULL
          AND revoked_at IS NULL
    """))

    op.create_foreign_key(
        "fk_document_access_grants_version_binding",
        "document_access_grants",
        "document_versions",
        ["owner_id", "document_id", "version_id"],
        ["owner_id", "document_id", "id"],
        source_schema=SCHEMA,
        referent_schema=SCHEMA,
        ondelete="RESTRICT",
    )

    op.create_check_constraint(
        op.f("ck_document_access_grants_active_version_required"),
        "document_access_grants",
        "version_id IS NOT NULL OR revoked_at IS NOT NULL",
        schema=SCHEMA,
    )

    op.create_index(
        "ix_document_access_grants_version",
        "document_access_grants",
        ["owner_id", "document_id", "version_id"],
        schema=SCHEMA,
    )


def downgrade():
    if (
        op.get_context().as_sql
        or not op.get_bind().scalar(
            sa.text("SELECT current_database()")
        ).startswith("lifevault_test_")
    ):
        raise RuntimeError(
            "Downgrade restricted to disposable databases."
        )

    # Never broaden version-specific grants during downgrade.
    op.execute(sa.text("""
        UPDATE lifevault.document_access_grants
        SET revoked_at = CURRENT_TIMESTAMP
        WHERE revoked_at IS NULL
    """))

    op.drop_index(
        "ix_document_access_grants_version",
        table_name="document_access_grants",
        schema=SCHEMA,
    )

    op.drop_constraint(
        op.f("ck_document_access_grants_active_version_required"),
        "document_access_grants",
        type_="check",
        schema=SCHEMA,
    )

    op.drop_constraint(
        "fk_document_access_grants_version_binding",
        "document_access_grants",
        type_="foreignkey",
        schema=SCHEMA,
    )

    op.drop_column(
        "document_access_grants",
        "version_id",
        schema=SCHEMA,
    )

    op.drop_constraint(
        "uq_document_versions_share_binding",
        "document_versions",
        type_="unique",
        schema=SCHEMA,
    )
