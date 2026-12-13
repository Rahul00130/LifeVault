"""Persist encrypted reminder preferences and notification archive state."""
from alembic import op
import sqlalchemy as sa

revision = "20261213_08"
down_revision = "20261213_07"
branch_labels = None
depends_on = None

def upgrade():
    op.add_column("notification_preferences",sa.Column("settings_ciphertext",sa.LargeBinary()),schema="lifevault")
    op.add_column("notifications",sa.Column("archived_at",sa.DateTime(timezone=True)),schema="lifevault")

def downgrade():
    if op.get_context().as_sql or not op.get_bind().scalar(sa.text("SELECT current_database()")).startswith("lifevault_test_"):
        raise RuntimeError("Downgrade is restricted to disposable LifeVault databases.")
    op.drop_column("notifications","archived_at",schema="lifevault")
    op.drop_column("notification_preferences","settings_ciphertext",schema="lifevault")
