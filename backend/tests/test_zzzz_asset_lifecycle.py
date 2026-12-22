"""Asset workflows use the same isolated account and vault fixtures."""
from datetime import date
from decimal import Decimal
from uuid import UUID, uuid4

import pytest

from app.main import create_app
from app.models.assets import Asset
from app.schemas.assets import Depreciation
from app.services.assets import add_months, estimate, warranty_status
from app.workers.ocr import build
from test_zzz_vault import browser, environment, upload
from test_ocr import LINES, pdf_bytes


def test_calendar_and_financial_rules():
    assert add_months(date(2024, 1, 31), 1) == date(2024, 2, 29)
    assert add_months(date(2024, 2, 29), 12) == date(2025, 2, 28)
    expiry = date(2026, 3, 1)
    assert warranty_status(None, expiry, expiry)["status"] == "expiring_soon"
    assert warranty_status(None, expiry, date(2026, 3, 2))["status"] == "expired"
    assert warranty_status(None, None, expiry)["status"] == "unknown_expiry"
    assert estimate(Decimal("100"), Depreciation(method="straight_line", years=4, elapsed=2, residual=Decimal("20"))) == Decimal("60")
    assert estimate(Decimal("100"), Depreciation(method="declining_balance", years=4, elapsed=2, annual_percent=Decimal("25"))) == Decimal("56.25")


def request(who, method, path, data=None):
    kwargs = {"json": data} if data is not None else {}
    return who.client.request(method, "/api/v1" + path, headers={
        "Origin": "https://testserver", "X-CSRF-Token": who.csrf,
    }, **kwargs)


def created(response):
    assert response.status_code in (200, 201, 202), response.json()
    return response.json()


def test_full_asset_lifecycle(environment):
    settings, auth, _ = environment
    # The workflow deliberately applies many mutations inside one synthetic account.
    auth = auth.model_copy(update={"account_limit": 50, "network_limit": 200})
    app = create_app(settings, auth)
    owner, stranger = browser(app, auth.mail_directory), browser(app, auth.mail_directory)
    root = "/assets"
    assert owner.client.post("/api/v1/assets", json={"name": "no CSRF"}).status_code == 403
    category = created(request(owner, "POST", root + "/categories", {"label": "Fixture devices"}))
    base = {"name": "Synthetic laptop", "serial": "SYNTH-1234", "custom_category_id": category["id"], "purchase_price": "1000.20",
            "currency": "INR", "purchased_on": "2024-01-31", "request_id": str(uuid4())}
    asset = created(request(owner, "POST", root, base))
    path = root + "/" + asset["id"]
    assert created(request(owner, "POST", root, base))["id"] == asset["id"]
    assert request(stranger, "GET", path).status_code == 404
    assert created(request(stranger, "POST", root + "/duplicates", {"name": "other", "serial": base["serial"]}))["exact"] == []
    assert created(request(owner, "POST", root + "/duplicates", {"name": "probe", "serial": base["serial"]}))["exact"] == [asset["id"]]
    assert created(request(owner, "GET", root + "?search=laptop"))["total"] == 1
    edited = {key: value for key, value in base.items() if key != "request_id"}
    assert created(request(owner, "PUT", path, {**edited, "revision": 1, "condition": "good"}))["revision"] == 2
    assert request(owner, "PUT", path, {**edited, "revision": 1}).status_code == 409
    warranty = created(request(owner, "POST", path + "/warranties", {
        "kind": "extended", "provider": "Synthetic Warranty", "starts_on": "2024-01-31",
        "duration_months": 1, "start_confirmed": True,
    }))
    assert warranty["expires_on"] == "2024-02-29" and warranty["status"] == "expired"
    claim_path = path + "/warranties/" + warranty["id"] + "/claims"
    assert request(stranger, "POST", claim_path, {"issue": "foreign"}).status_code == 404
    claim = created(request(owner, "POST", claim_path, {"issue": "Synthetic issue"}))
    assert claim["status"] == "draft" and claim["checklist"][0]["complete"]
    detail = created(request(owner, "GET", path))
    steps = next(w["claim_steps"] for w in detail["warranties"] if w["id"] == warranty["id"])
    assert any("existing draft" in step for step in steps)
    service_path = path + "/services"
    assert request(stranger, "POST", service_path, {"kind": "repair", "provider": "no", "serviced_on": "2025-01-01"}).status_code == 404
    created(request(owner, "POST", service_path, {"kind": "repair", "provider": "Fixture center", "serviced_on": "2025-01-01", "total": "20", "currency": "USD"}))
    created(request(owner, "POST", service_path, {"kind": "warranty", "provider": "Fixture center", "serviced_on": "2025-01-02", "total": "0", "currency": "INR"}))
    assert request(owner, "POST", service_path, {"kind": "repair", "provider": "Fixture", "serviced_on": "2025-01-01", "total": "-2", "currency": "USD"}).status_code == 422
    plan = created(request(owner, "POST", path + "/maintenance", {"title": "Synthetic maintenance", "due_on": "2024-01-31", "unit": "months"}))
    action = path + "/maintenance/" + plan["id"] + "/action"
    assert created(request(owner, "POST", action, {"action": "complete", "expected_due": "2024-01-31", "date": "2024-01-31"}))["due_on"] == "2024-02-29"
    assert request(owner, "POST", action, {"action": "complete", "expected_due": "2024-01-31"}).status_code == 409
    candidates = created(request(owner, "GET", path + "/reminder-candidates"))
    assert len(candidates) == 1 and candidates[0]["kind"] == "maintenance_overdue"
    assert candidates[0]["due_on"] == "2024-02-29"
    assert created(request(owner, "GET", path + "/reminder-candidates")) == candidates
    sale = {"status": "sold", "revision": 2, "occurred_on": "2025-05-01", "sale_price": "200.20", "currency": "INR"}
    assert created(request(owner, "POST", path + "/lifecycle", sale))["status"] == "sold"
    assert created(request(owner, "POST", path + "/lifecycle", {"status": "archived", "revision": 3}))["status"] == "archived"
    assert created(request(owner, "POST", path + "/lifecycle", {"status": "active", "revision": 4}))["status"] == "sold"
    summary = created(request(owner, "GET", root + "/reports/finances"))["currencies"]
    assert Decimal(summary["INR"]["net"]) == Decimal("800")
    assert Decimal(summary["USD"]["repair"]) == Decimal("20")
    worker = build(settings)
    try:
        with worker.db() as db:
            row = db.get(Asset, UUID(asset["id"]))
            assert b"SYNTH-1234" not in row.serial_ciphertext
            assert b"Synthetic laptop" not in row.name_ciphertext
    finally:
        worker.engine.dispose()


def test_confirmed_ocr_asset_draft_and_idempotency(environment):
    settings, auth, _ = environment
    app = create_app(settings, auth)
    owner, stranger = browser(app, auth.mail_directory), browser(app, auth.mail_directory)
    document = created(upload(owner, pdf_bytes((*LINES, "Product: Synthetic camera")), name="asset-invoice.pdf"))
    job = created(request(owner, "POST", "/vault/ocr/jobs", {"version_id": document["version_id"]}))
    source = {"job_id": job["id"]}
    assert request(stranger, "POST", "/assets/ocr-draft", source).status_code == 404
    assert request(stranger, "POST", "/assets", {"name": "other", "request_id": str(uuid4()), "source": source}).status_code == 404
    assert request(owner, "POST", "/assets/ocr-draft", source).status_code == 409
    worker = build(settings)
    try:
        worker.tick()
        created(request(owner, "POST", "/vault/ocr/jobs/" + job["id"] + "/review", {
            "decision": "verified", "fields": {"invoice_number": "LVT-100", "product": "Synthetic camera"}}))
        draft = created(request(owner, "POST", "/assets/ocr-draft", source))
        assert draft["fields"]["name"] == "Synthetic camera"
        entry = {"name": draft["fields"]["name"], "source": source, "request_id": str(uuid4())}
        first = created(request(owner, "POST", "/assets", entry))
        second = created(request(owner, "POST", "/assets", {**entry, "request_id": str(uuid4())}))
        assert first["id"] == second["id"]
        assert created(request(owner, "GET", "/assets/" + first["id"]))["documents"][0]["version_id"] == document["version_id"]
        foreign = created(request(stranger, "POST", "/assets", {"name": "stranger", "request_id": str(uuid4())}))
        assert request(stranger, "POST", "/assets/" + foreign["id"] + "/documents", {
            "document_id": document["id"], "version_id": document["version_id"]}).status_code == 404
    finally:
        # The pre-existing key-rotation integration relies on having no other registry's documents.
        with worker.db.begin() as db:
            from sqlalchemy import delete
            from app.models.assets import AssetDocument
            from app.models.documents import Document
            db.execute(delete(AssetDocument).where(AssetDocument.document_id == UUID(document["id"])))
            db.execute(delete(Document).where(Document.id == UUID(document["id"])))
        worker.engine.dispose()

def test_confirmed_invoice_products_register_separately(environment):
    settings, auth, _ = environment
    app = create_app(settings, auth)
    owner = browser(app, auth.mail_directory)
    table = [("Description", "Qty", "Unit price", "Total"),
             ("Synthetic keyboard", "2", "80.00", "160.00"), ("Synthetic mouse", "3", "25.00", "75.00")]
    lines = ("Tax invoice", "Invoice number: TEST-BATCH", "Currency: INR", "Grand total: INR 235.00",
             *(f"{name:<24}{quantity:>5}        {unit_price:<16}{total}" for name, quantity, unit_price, total in table))
    document = created(upload(owner, pdf_bytes(lines), name="synthetic-table.pdf"))
    job = created(request(owner, "POST", "/vault/ocr/jobs", {"version_id": document["version_id"]}))
    worker = build(settings)
    try:
        worker.tick()
        created(request(owner, "POST", f"/vault/ocr/jobs/{job['id']}/review", {
            "decision": "verified", "fields": {"currency": "INR"},
            "line_items": {"0": {"description": "Synthetic keyboard"}, "1": {"description": "Synthetic mouse"}},
        }))
        source = {"job_id": job["id"]}
        assert request(owner, "POST", "/assets", {"name": "Blanket entry", "request_id": str(uuid4()), "source": source}).status_code == 422
        output = []
        for index, product in enumerate(table[1:]):
            entry = {**source, "item": index}
            draft = created(request(owner, "POST", "/assets/ocr-draft", entry))
            assert draft["fields"]["name"] == product[0]
            assert draft["fields"]["quantity"] == int(product[1])
            assert Decimal(draft["fields"]["purchase_price"]) == Decimal(product[3])
            actual = created(request(owner, "POST", "/assets", {
                **draft["fields"], "request_id": str(uuid4()), "source": entry,
            }))
            output.append(actual["id"])
        assert output[0] != output[1]
    finally:
        worker.engine.dispose()

