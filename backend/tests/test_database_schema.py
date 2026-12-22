"""PostgreSQL-only schema verification with synthetic data in a disposable database."""

import os
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from threading import Barrier
from uuid import uuid4

import pytest
from sqlalchemy import func, inspect, make_url, select, text
from sqlalchemy.exc import DBAPIError, IntegrityError, InvalidRequestError
from sqlalchemy.orm import Session, selectinload

from app.core.database import postgres_engine, runtime_sessions, transaction
from app.core.seed_reference import REFERENCE
from app.models import Base, documents, family, finance, identity, operations, reminders, sharing
from app.repositories.owned import OwnedRepository
from app.repositories.sharing import reserve_link_download

pytestmark = pytest.mark.skipif(
    os.getenv("LIFEVAULT_SCHEMA_TEST") != "1",
    reason="Requires an Alembic-upgraded disposable PostgreSQL database",
)
NOW = datetime.now(timezone.utc)
FUTURE = NOW + timedelta(days=7)
HASH = "$argon2id$synthetic-test-only"
CIPHERTEXT = b"synthetic-ciphertext-fixture"


@pytest.fixture(scope="module")
def engine():
    url = make_url(os.environ["DATABASE_URL"])
    assert url.database and url.database.startswith("lifevault_test_"), "Use an isolated test database"
    assert url.username == "lifevault_app"
    db = postgres_engine(url, pooled=True, statement_timeout_ms=10000)
    try:
        with db.connect() as connection:
            assert connection.scalar(text("SELECT current_database()")) == url.database
        yield db
    finally:
        db.dispose()


@pytest.fixture
def session(engine):
    with engine.connect() as connection, connection.begin() as outer:
        with Session(connection, join_transaction_mode="create_savepoint") as scoped:
            yield scoped
        outer.rollback()


def add(session, model, **values):
    row = model(**values)
    session.add(row)
    session.flush()
    return row


def user(session):
    return add(session, identity.User, email_normalized=f"{uuid4().hex}@example.invalid", password_hash=HASH)


def document(session, owner, **values):
    return add(session, documents.Document, owner_id=owner.id, title_ciphertext=CIPHERTEXT,
               status="available", **values)


def rejected(session, code, model, **values):
    with pytest.raises(IntegrityError) as error, session.begin_nested():
        add(session, model, **values)
    assert error.value.orig.sqlstate == code


def test_catalog_schema_constraints_and_indexes(engine):
    with engine.connect() as connection:
        found = inspect(connection)
        schema = "lifevault"
        visible = set(found.get_table_names(schema))
        assert visible == {table.name for table in Base.metadata.tables.values()} | {"alembic_version"}
        checks = found.get_multi_check_constraints(schema=schema)
        indexes = found.get_multi_indexes(schema=schema)
        foreign = found.get_multi_foreign_keys(schema=schema)
        for table in Base.metadata.tables.values():
            address = (schema, table.name)
            assert len(foreign[address]) == len(table.foreign_key_constraints), table.name
            assert len(checks[address]) == sum(
                constraint.__class__.__name__ == "CheckConstraint" for constraint in table.constraints
            ), table.name
            assert len([entry for entry in indexes[address] if not entry.get("duplicates_constraint")]) == len(table.indexes), table.name


def test_reference_seeds(engine):
    with engine.connect() as connection:
        for model, seed in REFERENCE.items():
            actual = dict(connection.execute(select(model.code, model.label)).tuples().all())
            if model.__tablename__ == "asset_categories":
                # Older installations keep their existing protected labels. On a
                # fresh database the asset migration can insert the same codes first.
                for code, label in {"vehicle": "Vehicles", "electronics": "Other electronics", "other": "Other assets"}.items():
                    if actual.get(code) == label:
                        actual[code] = dict(seed)[code]
            assert actual == dict(seed)
        assert connection.scalar(select(func.count()).select_from(identity.User)) == 0


def test_identity_uniqueness_sessions_expiry_and_utc(session):
    account = user(session)
    assert account.created_at.utcoffset() == timedelta(0)
    rejected(session, "23505", identity.User, email_normalized=account.email_normalized, password_hash=HASH)
    rejected(session, "23514", identity.User, email_normalized="UPPER@example.invalid", password_hash=HASH)
    rejected(session, "23514", identity.User, email_normalized="plain@example.invalid", password_hash="plaintext")
    account_session = add(session, identity.UserSession, user_id=account.id, token_digest=b"r"*32,
                          token_family_id=uuid4(), expires_at=FUTURE)
    assert account_session.expires_at == FUTURE
    rejected(session, "23514", identity.UserSession, user_id=account.id,
             token_digest=b"s"*32, token_family_id=uuid4(), expires_at=NOW - timedelta(days=1))


def test_owned_pagination_soft_delete_and_cross_owner_links(session):
    alice, bob = user(session), user(session)
    own = add(session, documents.Folder, owner_id=alice.id, name_ciphertext=CIPHERTEXT)
    foreign_tag = add(session, documents.Tag, owner_id=bob.id, name_ciphertext=CIPHERTEXT,
                      label_lookup_digest=b"b"*32)
    other = document(session, bob)
    visible = [document(session, alice, folder_id=own.id) for _ in range(3)]
    removed = document(session, alice, deleted_at=NOW)
    repo = OwnedRepository(session, documents.Document, alice.id)
    first = repo.page(limit=2)
    assert first.next_cursor is not None
    second = repo.page(limit=2, after=first.next_cursor)
    assert second.next_cursor is None
    assert {obj.id for obj in (*first.items, *second.items)} == {obj.id for obj in visible}
    assert repo.get(other.id) is None
    assert repo.get(removed.id) is None
    assert repo.get(removed.id, include_deleted=True) is removed
    rejected(session, "23503", documents.Document, owner_id=bob.id, folder_id=own.id, title_ciphertext=CIPHERTEXT)
    rejected(session, "23503", documents.DocumentTag, owner_id=alice.id, document_id=visible[0].id, tag_id=foreign_tag.id)


def test_versions_and_wrapped_keys(session):
    account = user(session)
    doc = document(session, account)
    kwargs = dict(owner_id=account.id, document_id=doc.id, version_number=1, size_bytes=64,
                  mime_type="application/pdf", original_filename_ciphertext=CIPHERTEXT)
    version = add(session, documents.DocumentVersion, storage_object_id=uuid4(), encryption_nonce=b"n"*12, **kwargs)
    rejected(session, "23505", documents.DocumentVersion, storage_object_id=uuid4(), encryption_nonce=b"m"*12, **kwargs)
    rejected(session, "23514", documents.DocumentVersion, storage_object_id=uuid4(), encryption_nonce=b"n",
             **(kwargs | {"version_number": 2}))
    fields = dict(owner_id=account.id, version_id=version.id, key_provider_ref="synthetic-provider")
    previous = add(session, documents.DocumentVersionKey, wrapped_data_key=b"x"*48, key_version="v1", **fields)
    rejected(session, "23505", documents.DocumentVersionKey, wrapped_data_key=b"x"*48, key_version="v2", **fields)
    previous.retired_at = NOW + timedelta(seconds=60)
    session.flush()
    add(session, documents.DocumentVersionKey, wrapped_data_key=b"y"*48, key_version="v2", **fields)
    with pytest.raises(InvalidRequestError):
        _ = doc.versions
    fetched = session.scalar(select(documents.Document).where(documents.Document.id == doc.id)
                             .options(selectinload(documents.Document.versions)))
    assert fetched.versions[0].id == version.id


def test_money_currency_and_duplicate_expense(session):
    account = user(session)
    category = session.scalar(select(finance.ExpenseCategory.id).limit(1))
    bill_category = session.scalar(select(finance.BillCategory.id).where(finance.BillCategory.code == "electricity"))
    bill = add(session, finance.Bill, owner_id=account.id, title_ciphertext=CIPHERTEXT, category_id=bill_category,
               amount=Decimal("1234567890.1234"), currency="INR", due_on=date.today())
    assert bill.amount == Decimal("1234567890.1234")
    session.expire(bill)
    assert bill.amount == Decimal("1234567890.1234")
    rejected(session, "23503", finance.BillPayment, owner_id=account.id, bill_id=bill.id,
             amount=Decimal("0.1001"), currency="USD", idempotency_key=uuid4())
    payment = add(session, finance.BillPayment, owner_id=account.id, bill_id=bill.id,
                  amount=Decimal("0.1001"), currency="INR", idempotency_key=uuid4())
    expense = dict(owner_id=account.id, category_id=category, bill_payment_id=payment.id,
                   amount=payment.amount, currency="INR", occurred_on=date.today())
    add(session, finance.Expense, posting_key=uuid4(), **expense)
    rejected(session, "23505", finance.Expense, posting_key=uuid4(), **expense)
    rejected(session, "23514", finance.Expense, posting_key=uuid4(),
             **(expense | {"bill_payment_id": None, "amount": Decimal("NaN")}))


def test_reminder_and_family_permission_constraints(session):
    alice, bob = user(session), user(session)
    group = add(session, family.FamilyGroup, owner_id=alice.id, name_ciphertext=CIPHERTEXT)
    profile = add(session, family.FamilyProfile, owner_id=alice.id, family_group_id=group.id,
                  display_name_ciphertext=CIPHERTEXT)
    grant = dict(owner_id=alice.id, family_group_id=group.id, profile_id=profile.id,
                 grantee_user_id=bob.id, scope="view_profile")
    rejected(session, "23503", family.FamilyPermission, **grant)
    add(session, family.FamilyMember, family_group_id=group.id, user_id=bob.id)
    add(session, family.FamilyPermission, **grant)
    rejected(session, "23505", family.FamilyPermission, **grant)
    reminder = add(session, reminders.Reminder, owner_id=alice.id, label_ciphertext=CIPHERTEXT)
    rule = add(session, reminders.ReminderRule, owner_id=alice.id, reminder_id=reminder.id,
               timezone="UTC", anchor_at=FUTURE)
    fields = dict(owner_id=alice.id, rule_id=rule.id, scheduled_at=FUTURE, available_at=FUTURE)
    occurrence = add(session, reminders.ReminderOccurrence, **fields)
    rejected(session, "23505", reminders.ReminderOccurrence, **fields)
    job_fields = dict(owner_id=alice.id, occurrence_id=occurrence.id, kind="reminder",
                      idempotency_key=uuid4(), due_at=FUTURE)
    job = add(session, reminders.BackgroundJob, **job_fields)
    rejected(session, "23505", reminders.BackgroundJob, **job_fields)
    add(session, reminders.JobExecution, owner_id=alice.id, job_id=job.id,
        attempt_number=1, execution_key=uuid4(), status="completed")
    rejected(session, "23505", reminders.JobExecution, owner_id=alice.id, job_id=job.id,
             attempt_number=2, execution_key=uuid4(), status="completed")


def shared_version(session, doc):
    return add(session, documents.DocumentVersion, owner_id=doc.owner_id,
               document_id=doc.id, version_number=1, size_bytes=64,
               mime_type="application/pdf", original_filename_ciphertext=CIPHERTEXT,
               storage_object_id=uuid4(), encryption_nonce=b"n" * 12)


def test_emergency_approval_requires_authorized_review_state(session):
    alice, bob = user(session), user(session)
    doc = document(session, alice)
    values = dict(owner_id=alice.id, grantee_id=bob.id, document_id=doc.id,
                  authorized_at=NOW, wait_seconds=3600)
    rejected(session, "23514", operations.EmergencyAccessGrant, **values)
    grant = add(session, operations.EmergencyAccessGrant, version_id=shared_version(session, doc).id, **values)
    fields = dict(owner_id=alice.id, grant_id=grant.id, requester_id=bob.id,
                  eligible_at=FUTURE, expires_at=FUTURE + timedelta(days=1), status="approved")
    rejected(session, "23514", operations.EmergencyAccessRequest, **fields)
    rejected(session, "23514", operations.EmergencyAccessRequest,
             reviewed_at=FUTURE, reviewed_by_id=bob.id, **fields)


def test_sharing_atomic_single_use_and_transaction_rollback(engine):
    sessions = runtime_sessions(engine)
    with pytest.raises(RuntimeError):
        with transaction(sessions) as session:
            rolled_back = user(session).id
            raise RuntimeError("synthetic rollback")
    with transaction(sessions) as session:
        assert session.get(identity.User, rolled_back) is None
        account = user(session)
        doc = document(session, account)
        fields = dict(owner_id=account.id, document_id=doc.id, token_digest=uuid4().bytes * 2,
                      permission="download", expires_at=FUTURE, max_access_count=1)
        rejected(session, "23514", sharing.SharedLink, **fields)
        fields["version_id"] = shared_version(session, doc).id
        link = add(session, sharing.SharedLink, **fields)
        rejected(session, "23505", sharing.SharedLink, **fields)

    barrier = Barrier(2)
    def consume():
        with transaction(sessions) as session:
            barrier.wait(timeout=10)
            return reserve_link_download(session, owner_id=account.id, link_id=link.id)

    with ThreadPoolExecutor(max_workers=2) as pool:
        first, second = (pool.submit(consume), pool.submit(consume))
        assert {first.result(timeout=15), second.result(timeout=15)} == {link.id, None}


@pytest.mark.parametrize("statement", [
    "CREATE TABLE lifevault.unauthorized_probe (id integer)",
    "CREATE TEMP TABLE unauthorized_probe (id integer)",
    "CREATE ROLE unauthorized_probe",
    "SET ROLE lifevault_migrator",
    "SELECT * FROM lifevault.alembic_version",
    "SELECT * FROM lifevault.scheduler_jobs",
    "DELETE FROM lifevault.audit_logs",
    "UPDATE lifevault.roles SET label = label",
])
def test_runtime_role_denied_operations(engine, statement):
    with engine.connect() as connection, pytest.raises(DBAPIError) as error:
        connection.execute(text(statement))
    assert error.value.orig.sqlstate == "42501"


def test_migration_login_has_scoped_ddl(engine):
    url = make_url(os.environ["MIGRATION_DATABASE_URL"])
    assert url.database == engine.url.database and url.username == "lifevault_migrator"
    migration = postgres_engine(url)
    try:
        with migration.connect() as connection:
            with connection.begin() as disposable:
                assert connection.scalar(text("SELECT current_user")) == "lifevault_migrator"
                connection.execute(text("CREATE TABLE lifevault.ddl_permission_probe (id integer)"))
                disposable.rollback()
            assert not inspect(connection).has_table("ddl_permission_probe", schema="lifevault")
        with migration.connect() as connection, pytest.raises(DBAPIError) as error:
            connection.execute(text("CREATE ROLE unauthorized_migration_probe"))
        assert error.value.orig.sqlstate == "42501"
    finally:
        migration.dispose()
