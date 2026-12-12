"""Add encrypted vault details and operational document date."""
import sqlalchemy as sa
from alembic import op

revision = "20261212_04"
down_revision = "20261212_03"
branch_labels = None
depends_on = None

CATEGORIES = (
    ("identity", "Identity"), ("education", "Education"), ("bills", "Bills and invoices"),
    ("warranty", "Warranty"), ("insurance", "Insurance"), ("medical", "Medical"),
    ("vehicle", "Vehicle"), ("finance", "Banking and finance"), ("property", "Property"),
    ("employment", "Employment"), ("travel", "Travel"), ("personal", "Personal"), ("other", "Other"),
)


def upgrade():
    op.add_column("documents", sa.Column("details_ciphertext", sa.LargeBinary()), schema="lifevault")
    op.add_column("documents", sa.Column("document_date", sa.Date()), schema="lifevault")
    op.add_column("document_versions", sa.Column("note_ciphertext", sa.LargeBinary()), schema="lifevault")
    op.add_column("document_versions", sa.Column("scan_status", sa.String(16), server_default="unverified", nullable=False), schema="lifevault")
    op.create_check_constraint(op.f("ck_document_versions_scan_status"), "document_versions",
        "scan_status IN ('unverified','clean','synthetic')", schema="lifevault")
    categories = sa.table("categories", sa.column("code"), sa.column("label"), schema="lifevault")
    from sqlalchemy.dialects.postgresql import insert
    op.execute(insert(categories).values([dict(code=code, label=label) for code,label in CATEGORIES])
               .on_conflict_do_nothing(index_elements=["code"]))


def downgrade():
    if op.get_context().as_sql or not op.get_bind().scalar(sa.text("SELECT current_database()")).startswith("lifevault_test_"):
        raise RuntimeError("Downgrade is restricted to disposable LifeVault databases.")
    op.drop_constraint("ck_document_versions_scan_status", "document_versions", schema="lifevault")
    op.drop_column("document_versions", "scan_status", schema="lifevault")
    op.drop_column("document_versions", "note_ciphertext", schema="lifevault")
    op.drop_column("documents", "document_date", schema="lifevault")
    op.drop_column("documents", "details_ciphertext", schema="lifevault")
