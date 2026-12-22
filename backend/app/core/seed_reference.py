"""Idempotent reference seeds. Run with the dedicated schema owner."""

from sqlalchemy import text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.engine import make_url

from app.core.database import postgres_engine
from app.core.migration_settings import MigrationSettings
from app.models.assets import AssetCategory, InsuranceType
from app.models.documents import Category
from app.models.finance import BillCategory, ExpenseCategory
from app.models.identity import Role
from app.models.reminders import NotificationChannel

REFERENCE = {
    Role: (("member", "Member"), ("administrator", "Administrator")),
    Category: (("invoice", "Invoice"), ("warranty", "Warranty"), ("insurance", "Insurance"),
               ("certificate", "Certificate"), ("other", "Other"),
               ("identity", "Identity"), ("education", "Education"), ("bills", "Bills and invoices"),
               ("medical", "Medical"), ("vehicle", "Vehicle"), ("finance", "Banking and finance"),
               ("property", "Property"), ("employment", "Employment"), ("travel", "Travel"), ("personal", "Personal")),
    AssetCategory: (("vehicle", "Vehicle"), ("appliance", "Appliance"), ("electronics", "Electronics"),
                    ("property", "Property"), ("other", "Other"), ("mobile_phone", "Mobile phones"),
                    ("computer", "Laptops and computers"), ("tablet", "Tablets"), ("smartwatch", "Smartwatches"),
                    ("camera", "Cameras"), ("television", "Televisions"), ("refrigerator", "Refrigerators"),
                    ("air_conditioner", "Air conditioners"), ("washing_machine", "Washing machines"),
                    ("kitchen_appliance", "Kitchen appliances"), ("furniture", "Furniture"),
                    ("home_appliance", "Home appliances"), ("office_equipment", "Office equipment"),
                    ("tools", "Tools and machinery"), ("jewellery", "Jewellery"),
                    ("sports", "Sports equipment"), ("musical_instrument", "Musical instruments"),
                    ("personal", "Personal belongings")),
    InsuranceType: (("health", "Health"), ("vehicle", "Vehicle"), ("life", "Life"),
                    ("property", "Property"), ("custom", "Custom"), ("home", "Home"), ("travel", "Travel"),
                    ("accident", "Personal accident"), ("electronics", "Electronics"), ("business", "Business"), ("other", "Other")),
    BillCategory: (("electricity", "Electricity"), ("water", "Water"), ("internet", "Internet"),
                   ("mobile", "Mobile"), ("rent", "Rent"), ("emi", "EMI"), ("custom", "Custom"),
                   ("gas", "Gas"), ("property_maintenance", "Property maintenance"), ("credit_card", "Credit card"),
                   ("education", "Education"), ("healthcare", "Healthcare"), ("transport", "Transportation"),
                   ("shopping", "Shopping"), ("tax", "Tax"), ("other", "Other")),
    ExpenseCategory: (("housing", "Housing"), ("transport", "Transport"), ("services", "Services"),
                      ("insurance", "Insurance"), ("subscription", "Subscriptions"), ("custom", "Custom"),
                      ("personal_care", "Personal care"), ("asset_purchase", "Asset purchases"),
                      ("repairs", "Repairs and maintenance"), ("gifts", "Gifts"), ("other", "Other")),
    NotificationChannel: (("in_app", "In-app"), ("email", "Email"), ("browser", "Browser")),
}


def main() -> None:
    migration_url = MigrationSettings().migration_database_url
    if migration_url is None:
        raise SystemExit("Configure MIGRATION_DATABASE_URL in .env.migration first.")
    url = make_url(migration_url.get_secret_value())
    seed(url)


def seed(url, verify=None) -> None:
    if url.username != "lifevault_migrator" or not url.database or not (
        url.database == "lifevault" or url.database.startswith("lifevault_test_")
    ):
        raise SystemExit("Expected a dedicated LifeVault database and migration login.")
    engine = postgres_engine(url)
    try:
        with engine.begin() as connection:
            if verify is not None:
                verify(connection, url)
            allowed = connection.scalar(text("""
                SELECT current_user = 'lifevault_migrator'
                   AND current_database() = :database
                   AND nspowner = (SELECT oid FROM pg_roles WHERE rolname = current_user)
                FROM pg_namespace WHERE nspname = 'lifevault'
            """), {"database": url.database})
            if allowed is not True:
                raise RuntimeError("Reference seeding requires the LifeVault schema owner.")
            for model, values in REFERENCE.items():
                connection.execute(
                    insert(model.__table__).values([{"code": code, "label": label} for code, label in values])
                    .on_conflict_do_nothing(index_elements=["code"])
                )
    finally:
        engine.dispose()
    print("LifeVault reference data ensured.")


if __name__ == "__main__":
    main()
