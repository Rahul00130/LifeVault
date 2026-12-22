
"""Bind external sharing links to explicit document versions."""

from alembic import op
import sqlalchemy as sa

revision = "20261216_10"
down_revision = "20261216_09"
branch_labels = None
depends_on = None

SCHEMA = "lifevault"

def upgrade():
    op.add_column(
        "shared_links",
        sa.Column(
            "version_id",
            sa.Uuid(),
            nullable=True,
        ),
        schema=SCHEMA,
    )

    op.execute(
        """
        UPDATE lifevault.shared_links
        SET revoked_at = CURRENT_TIMESTAMP
        WHERE version_id IS NULL
          AND revoked_at IS NULL
        """
    )

    op.create_foreign_key(
        "fk_shared_links_version_binding",
        "shared_links",
        "document_versions",
        ["owner_id", "document_id", "version_id"],
        ["owner_id", "document_id", "id"],
        source_schema=SCHEMA,
        referent_schema=SCHEMA,
        ondelete="RESTRICT",
    )

    op.create_check_constraint(
        op.f("ck_shared_links_active_version_required"),
        "shared_links",
        "version_id IS NOT NULL OR revoked_at IS NOT NULL",
        schema=SCHEMA,
    )

    op.create_index(
        "ix_shared_links_version",
        "shared_links",
        ["owner_id", "document_id", "version_id"],
        schema=SCHEMA,
    )

def downgrade():
    database = op.get_bind().execute(
        sa.text("SELECT current_database()")
    ).scalar_one()

    if not database.startswith("lifevault_test_"):
        raise RuntimeError(
            "Sharing downgrade is restricted to disposable databases"
        )

    op.execute(
        """
        UPDATE lifevault.shared_links
        SET revoked_at = CURRENT_TIMESTAMP
        WHERE revoked_at IS NULL
        """
    )

    op.drop_index(
        "ix_shared_links_version",
        table_name="shared_links",
        schema=SCHEMA,
    )

    op.drop_constraint(
        op.f("ck_shared_links_active_version_required"),
        "shared_links",
        type_="check",
        schema=SCHEMA,
    )

    op.drop_constraint(
        "fk_shared_links_version_binding",
        "shared_links",
        type_="foreignkey",
        schema=SCHEMA,
    )

    op.drop_column(
        "shared_links",
        "version_id",
        schema=SCHEMA,
    )
