"""Allow the runtime to create only ordinary membership during registration."""
from alembic import op

revision = "20261220_12"
down_revision = "20261218_11"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("REVOKE UPDATE, DELETE ON lifevault.user_roles FROM lifevault_app")
    op.execute("ALTER TABLE lifevault.user_roles ENABLE ROW LEVEL SECURITY")
    op.execute("CREATE POLICY read_roles ON lifevault.user_roles FOR SELECT TO lifevault_app USING (true)")
    op.execute("""
        CREATE POLICY register_members ON lifevault.user_roles FOR INSERT TO lifevault_app
        WITH CHECK (
            granted_by_id IS NULL AND revoked_at IS NULL
            AND role_id = (SELECT id FROM lifevault.roles WHERE code = 'member')
        )
    """)


def downgrade():
    if not op.get_bind().engine.url.database.startswith("lifevault_test_"):
        raise RuntimeError("Role policy downgrade restricted to disposable test databases")
    op.execute("DROP POLICY register_members ON lifevault.user_roles")
    op.execute("DROP POLICY read_roles ON lifevault.user_roles")
    op.execute("ALTER TABLE lifevault.user_roles DISABLE ROW LEVEL SECURITY")
    op.execute("GRANT UPDATE, DELETE ON lifevault.user_roles TO lifevault_app")
