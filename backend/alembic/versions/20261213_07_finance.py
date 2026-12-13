"""Add finance budgets, claim records and canonical expense provenance."""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import insert

revision = "20261213_07"
down_revision = "20261213_06"
branch_labels = None
depends_on = None
S = "lifevault"
DETAIL = ("bills", "bill_payments", "subscriptions", "subscription_payments", "insurance_policies", "insurance_renewals")
VERSION = ("bills", "subscriptions", "expenses", "insurance_policies")
REFS = {
    "bill_categories": {"gas":"Gas", "property_maintenance":"Property maintenance", "credit_card":"Credit card",
        "education":"Education", "healthcare":"Healthcare", "transport":"Transportation", "shopping":"Shopping", "tax":"Tax", "other":"Other"},
    "expense_categories": {"personal_care":"Personal care", "insurance":"Insurance", "asset_purchase":"Asset purchases",
        "repairs":"Repairs and maintenance", "gifts":"Gifts", "other":"Other"},
    "insurance_types": {"home":"Home", "travel":"Travel", "accident":"Personal accident", "electronics":"Electronics",
        "business":"Business", "other":"Other"},
}
SOURCES = {"asset_id":"assets", "service_id":"service_records", "parent_id":"expenses", "renewal_id":"insurance_renewals"}


def common():
    return (
        sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("owner_id", sa.Uuid(), sa.ForeignKey("lifevault.users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False, server_default="1"),
    )


def check(table, name, expression):
    op.create_check_constraint(op.f(f"ck_{table}_{name}"), table, expression, schema=S)


def upgrade():
    for table in DETAIL:
        op.add_column(table, sa.Column("details_ciphertext", sa.LargeBinary()), schema=S)
    for table in VERSION:
        op.add_column(table, sa.Column("revision", sa.Integer(), nullable=False, server_default="1"), schema=S)
    for column, target in SOURCES.items():
        op.add_column("expenses", sa.Column(column, sa.Uuid()), schema=S)
        op.create_foreign_key(op.f(f"fk_expenses_owner_id_{column}_{target}"), "expenses", target,
                              ["owner_id", column], ["owner_id", "id"], source_schema=S, referent_schema=S, ondelete="RESTRICT")
        if column != "parent_id":
            op.create_unique_constraint(op.f(f"uq_expenses_owner_id_{column}"), "expenses", ["owner_id", column], schema=S)
    op.add_column("expenses", sa.Column("kind", sa.String(16), nullable=False, server_default="expense"), schema=S)
    check("expenses", "kind", "kind IN ('expense','refund','reimbursement')")
    check("expenses", "adjustment_source", "(kind = 'expense') = (parent_id IS NULL)")
    check("expenses", "canonical_sources", "num_nonnulls(asset_id,service_id) <= 1 AND num_nonnulls(bill_payment_id,subscription_payment_id,renewal_id) <= 1")
    op.alter_column("insurance_policies", "expires_on", nullable=True, schema=S)
    op.create_table("budgets", *common(),
        sa.Column("category_id", sa.Uuid(), sa.ForeignKey("lifevault.expense_categories.id", ondelete="RESTRICT")),
        sa.Column("label_ciphertext", sa.LargeBinary(), nullable=False),
        sa.Column("amount", sa.Numeric(19,4), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("starts_on", sa.Date, nullable=False), sa.Column("ends_on", sa.Date, nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True)), schema=S)
    check("budgets", "amount", "amount >= 0 AND amount < 'Infinity'::numeric")
    check("budgets", "currency", "currency ~ '^[A-Z]{3}$'")
    check("budgets", "period_order", "ends_on >= starts_on")
    op.create_index("ix_budgets_owner_period", "budgets", ["owner_id","starts_on","ends_on"], schema=S)
    op.create_table("insurance_claims", *common(),
        sa.Column("policy_id", sa.Uuid(), nullable=False), sa.Column("status", sa.String(24), nullable=False),
        sa.Column("details_ciphertext", sa.LargeBinary(), nullable=False),
        sa.ForeignKeyConstraint(["owner_id","policy_id"], ["lifevault.insurance_policies.owner_id","lifevault.insurance_policies.id"], ondelete="RESTRICT"),
        schema=S)
    check("insurance_claims", "status", "status IN ('draft','submitted','review','documents_requested','approved','partially_approved','rejected','settled','cancelled')")
    op.create_index("ix_insurance_claims_owner_policy", "insurance_claims", ["owner_id","policy_id"], schema=S)
    op.execute("GRANT SELECT, INSERT, UPDATE ON lifevault.budgets, lifevault.insurance_claims TO lifevault_app")
    for name, values in REFS.items():
        table = sa.table(name, sa.column("code"), sa.column("label"), schema=S)
        op.execute(insert(table).values([dict(code=k,label=v) for k,v in values.items()]).on_conflict_do_nothing(index_elements=["code"]))


def downgrade():
    if op.get_context().as_sql or not op.get_bind().scalar(sa.text("SELECT current_database()")).startswith("lifevault_test_"):
        raise RuntimeError("Downgrade is restricted to disposable LifeVault databases.")
    op.drop_table("insurance_claims", schema=S)
    op.drop_table("budgets", schema=S)
    op.alter_column("insurance_policies", "expires_on", nullable=False, schema=S)
    for name in ("kind","adjustment_source","canonical_sources"):
        op.drop_constraint(op.f(f"ck_expenses_{name}"), "expenses", schema=S, type_="check")
    op.drop_column("expenses", "kind", schema=S)
    for column, target in SOURCES.items():
        if column != "parent_id":
            op.drop_constraint(f"uq_expenses_owner_id_{column}", "expenses", schema=S, type_="unique")
        op.drop_constraint(f"fk_expenses_owner_id_{column}_{target}", "expenses", schema=S, type_="foreignkey")
        op.drop_column("expenses", column, schema=S)
    for table in VERSION:
        op.drop_column(table, "revision", schema=S)
    for table in DETAIL:
        op.drop_column(table, "details_ciphertext", schema=S)
