"""Persist OCR authorization context and real page progress."""
import sqlalchemy as sa
from alembic import op

revision = "20261212_05"
down_revision = "20261212_04"
branch_labels = None
depends_on = None


def columns():
    return (
        sa.Column("request_session_id", sa.Uuid()),
        sa.Column("language", sa.String(12), nullable=False, server_default="eng"),
        sa.Column("stage", sa.String(24)),
        sa.Column("pages_done", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("pages_total", sa.Integer()),
    )


def ocr_dependency(ondelete):
    name = op.f("fk_background_jobs_owner_id_ocr_job_id_ocr_jobs")
    op.drop_constraint(name, "background_jobs", schema="lifevault", type_="foreignkey")
    op.create_foreign_key(name, "background_jobs", "ocr_jobs", ["owner_id", "ocr_job_id"],
                          ["owner_id", "id"], source_schema="lifevault", referent_schema="lifevault",
                          ondelete=ondelete)


def upgrade():
    for column in columns():
        op.add_column("ocr_jobs", column, schema="lifevault")
    ocr_dependency("CASCADE")


def downgrade():
    if op.get_context().as_sql or not op.get_bind().scalar(sa.text("SELECT current_database()")).startswith("lifevault_test_"):
        raise RuntimeError("Downgrade is restricted to disposable LifeVault databases.")
    ocr_dependency("RESTRICT")
    for column in reversed(columns()):
        op.drop_column("ocr_jobs", column.name, schema="lifevault")
