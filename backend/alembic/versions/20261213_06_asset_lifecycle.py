"""Enable encrypted lifecycle details and owner-defined asset categories."""
import sqlalchemy as sa
from alembic import op

revision = "20261213_06"
down_revision = "20261212_05"
branch_labels = None
depends_on = None
SCHEMA = "lifevault"

BASE_ASSETS = "active in_service sold disposed lost replaced"
BASE_CLAIMS = "submitted review approved denied closed"
CATEGORIES = {
    "mobile_phone": "Mobile phones", "computer": "Laptops and computers",
    "tablet": "Tablets", "smartwatch": "Smartwatches", "camera": "Cameras", "television": "Televisions",
    "refrigerator": "Refrigerators", "air_conditioner": "Air conditioners", "washing_machine": "Washing machines",
    "kitchen_appliance": "Kitchen appliances", "electronics": "Other electronics", "vehicle": "Vehicles",
    "furniture": "Furniture", "home_appliance": "Home appliances", "office_equipment": "Office equipment",
    "tools": "Tools and machinery", "jewellery": "Jewellery", "sports": "Sports equipment",
    "musical_instrument": "Musical instruments", "personal": "Personal belongings", "other": "Other assets",
}


def status(table, values):
    name = op.f(f"ck_{table}_status")
    op.drop_constraint(name, table, schema=SCHEMA, type_="check")
    allowed = ", ".join(repr(value) for value in values.split())
    op.create_check_constraint(name, table, f"status IN ({allowed})", schema=SCHEMA)


def upgrade():
    op.create_table(
        "custom_asset_categories",
        sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("owner_id", sa.Uuid(), sa.ForeignKey("lifevault.users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("label_ciphertext", sa.LargeBinary(), nullable=False),
        sa.UniqueConstraint("owner_id", "id"),
        schema=SCHEMA,
    )
    op.execute("GRANT SELECT, INSERT ON lifevault.custom_asset_categories TO lifevault_app")
    op.add_column("assets", sa.Column("custom_category_id", sa.Uuid()), schema=SCHEMA)
    op.create_foreign_key(op.f("fk_assets_owner_id_custom_category_id_custom_asset_categories"), "assets",
        "custom_asset_categories", ["owner_id", "custom_category_id"], ["owner_id", "id"],
        source_schema=SCHEMA, referent_schema=SCHEMA, ondelete="RESTRICT")
    for table in ("assets", "warranties", "maintenance_schedules"):
        op.add_column(table, sa.Column("details_ciphertext", sa.LargeBinary()), schema=SCHEMA)
    for column in ("serial_digest", "imei_digest"):
        op.add_column("assets", sa.Column(column, sa.LargeBinary()), schema=SCHEMA)
        op.create_index(f"ix_assets_owner_{column}", "assets", ["owner_id", column], schema=SCHEMA)
    op.add_column("assets", sa.Column("revision", sa.Integer(), nullable=False, server_default="1"), schema=SCHEMA)
    op.add_column("assets", sa.Column("favourite", sa.Boolean(), nullable=False, server_default="false"), schema=SCHEMA)
    op.add_column("assets", sa.Column("viewed_at", sa.DateTime(timezone=True)), schema=SCHEMA)
    status("assets", BASE_ASSETS + " in_storage under_repair damaged retired donated archived")
    status("warranty_claims", BASE_CLAIMS + " draft information_required repair replacement cancelled")
    from sqlalchemy.dialects.postgresql import insert
    categories = sa.table("asset_categories", sa.column("code"), sa.column("label"), schema=SCHEMA)
    op.execute(insert(categories).values([dict(code=k, label=v) for k,v in CATEGORIES.items()]).on_conflict_do_nothing(index_elements=["code"]))


def downgrade():
    if op.get_context().as_sql or not op.get_bind().scalar(sa.text("SELECT current_database()")).startswith("lifevault_test_"):
        raise RuntimeError("Downgrade is restricted to disposable LifeVault databases.")
    op.execute("UPDATE lifevault.assets SET status='active' WHERE status IN ('in_storage','under_repair','damaged','retired','donated','archived')")
    op.execute("UPDATE lifevault.warranty_claims SET status='review' WHERE status IN ('draft','information_required','repair','replacement','cancelled')")
    status("assets", BASE_ASSETS)
    status("warranty_claims", BASE_CLAIMS)
    op.drop_constraint("fk_assets_owner_id_custom_category_id_custom_asset_categories", "assets", schema=SCHEMA, type_="foreignkey")
    for column in ("serial_digest", "imei_digest"):
        op.drop_index(f"ix_assets_owner_{column}", table_name="assets", schema=SCHEMA)
    for column in ("custom_category_id", "serial_digest", "imei_digest", "revision", "favourite", "viewed_at"):
        op.drop_column("assets", column, schema=SCHEMA)
    for table in ("assets", "warranties", "maintenance_schedules"):
        op.drop_column(table, "details_ciphertext", schema=SCHEMA)
    op.drop_table("custom_asset_categories", schema=SCHEMA)
