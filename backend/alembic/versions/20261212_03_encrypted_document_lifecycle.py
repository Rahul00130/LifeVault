"""Add recoverable encrypted document version publication."""
import sqlalchemy as sa
from alembic import op

revision = "20261212_03"
down_revision = "20261212_02"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("document_versions", sa.Column("encryption_status", sa.String(16), server_default="legacy", nullable=False), schema="lifevault")
    op.add_column("document_versions", sa.Column("ciphertext_size", sa.BigInteger()), schema="lifevault")
    op.create_check_constraint(
        op.f("ck_document_versions_encryption_publication"), "document_versions",
        "(encryption_status = 'legacy' AND ciphertext_size IS NULL) OR "
        "(encryption_status IN ('pending','available') AND ciphertext_size IS NOT NULL AND ciphertext_size = size_bytes + 41)",
        schema="lifevault",
    )


def downgrade():
    if op.get_context().as_sql or not op.get_bind().scalar(sa.text("SELECT current_database()")).startswith("lifevault_test_"):
        raise RuntimeError("Downgrade is restricted to disposable LifeVault databases.")
    op.drop_constraint(op.f("ck_document_versions_encryption_publication"), "document_versions", schema="lifevault")
    op.drop_column("document_versions", "ciphertext_size", schema="lifevault")
    op.drop_column("document_versions", "encryption_status", schema="lifevault")
