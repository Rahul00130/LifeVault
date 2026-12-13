"""Financial calculations, permissions and real cash posting workflows."""
from datetime import date
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from time import perf_counter
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.services.finance.base import csv_safe, monthly, next_due
from test_zzz_vault import browser, environment
from test_zzzz_asset_lifecycle import created, request


@pytest.fixture
def finance_app(environment):
    settings, auth, _ = environment
    auth = auth.model_copy(update={"account_limit": 80, "network_limit": 200})
    app = create_app(settings, auth)
    with TestClient(app):
        yield app, settings, auth


def test_financial_calculation_boundaries():
    assert next_due(date(2024, 1, 31), "monthly", anchor=31) == date(2024, 2, 29)
    assert next_due(date(2024, 2, 29), "monthly", anchor=31) == date(2024, 3, 31)
    assert monthly(Decimal("24.0000"), "yearly") == Decimal(2)
    assert csv_safe("  =2+2") == "'  =2+2"
    assert csv_safe("normal") == "normal"


def test_finance_ledger_and_obligations(finance_app):
    app, _, auth = finance_app
    owner, other = browser(app, auth.mail_directory), browser(app, auth.mail_directory)
    root = "/finance"
    def post(path, **body):
        return created(request(owner, "POST", root + path, {"request_id": str(uuid4()), **body}))
    def get(path):
        return created(request(owner, "GET", root + path))
    refs = get("/catalog")
    category = refs["expenses"][0]["id"]
    bills = refs["bills"][0]["id"]
    assert owner.client.post("/api/v1/finance/bills", json={}).status_code == 403
    bill = post("/bills", title="Synthetic power", due_on="2024-01-31", amount="100.50", currency="INR", category_id=bills, cadence="monthly")
    path = "/bills/" + bill["id"]
    assert request(other, "GET", root+path).status_code == 404
    period = "?start=2024-01-01&end=2024-12-31"
    assert get("/reports"+period)["actual"] == {}
    pay = dict(request_id=str(uuid4()), amount="40.10", currency="INR", paid_on="2024-01-31", category_id=category)
    event = post(path+"/payments", **pay)
    assert post(path+"/payments", **pay)["id"] == event["id"]
    assert request(owner, "POST", root+path+"/payments", {**pay,"amount":"1"}).status_code == 409
    assert Decimal(get(path)["outstanding"]) == Decimal("60.40")
    over = post(path+"/payments", **{**pay,"request_id":str(uuid4()),"amount":"65.40"})
    assert get(path)["status"] == "overpaid"
    assert Decimal(get(path)["overpayment"]) == Decimal("5")
    post_result = created(request(owner, "POST", root+path+"/payments/"+over["id"]+"/void"))
    assert post_result["status"] == "void"
    result = created(request(owner, "POST", root+path+"/recurrence", {"action":"generate","revision":get(path)["revision"]}))
    assert result["occurrence"]["due_on"] == "2024-02-29"
    assert result["template"]["next_occurrence"] == "2024-03-31"
    expense = post("/expenses", title="=Synthetic", occurred_on="2024-06-02", amount="10.20", currency="INR", category_id=category)
    adjustment = post("/expenses/"+expense["id"]+"/adjustments", kind="refund", amount="3.20", occurred_on="2024-06-03")
    assert adjustment["parent_id"] == expense["id"]
    budget = post("/budgets", title="Synthetic budget", currency="INR", amount="45", starts_on="2024-01-01", ends_on="2024-12-31")
    start = perf_counter()
    report = get("/reports"+period)
    print(f"Finance synthetic authenticated report latency: {(perf_counter()-start)*1000:.1f} ms")
    assert Decimal(report["actual"]["INR"]) == Decimal("47.10")
    assert any(row["id"]==budget["id"] and row["over_budget"] for row in report["budgets"])
    export = request(owner, "GET", root+"/export"+period)
    assert export.status_code == 200 and "'=Synthetic" in export.text
    assert "no-store" in export.headers["Cache-Control"]
    assert len(get("/calendar"+period)["entries"]) >= 3
    reminders = get("/reminder-candidates"+period)
    assert reminders == get("/reminder-candidates"+period)
    assert any(candidate["kind"] == "recurring_bill" for candidate in reminders["items"])


def test_insurance_subscription_and_asset_reconciliation(finance_app):
    app, _, auth = finance_app
    owner = browser(app, auth.mail_directory)
    root = "/finance"
    def post(path, **body):
        return created(request(owner, "POST", root + path, {"request_id": str(uuid4()), **body}))
    def get(path):
        return created(request(owner, "GET", root + path))
    refs = get("/catalog")
    category = refs["expenses"][0]["id"]
    insurance = post("/insurance", title="Synthetic policy", provider="Synthetic Insurer", policyholder="Fixture",
                     reference="CASE-100", type_id=refs["insurance"][0]["id"], premium="22", currency="USD", starts_on="2024-01-01")
    assert insurance["status"] == "unknown_expiry"
    path = "/insurance/"+insurance["id"]
    claim = post("/claims", title="Synthetic claim", policy_id=insurance["id"], incident_on="2024-05-05", claimed="10")
    assert claim["status"] == "draft"
    renewal = post(path+"/renewals", starts_on="2024-05-01", expires_on="2025-05-01", premium="22", currency="USD", status="renewed")
    post(path+"/renewals/"+renewal["id"]+"/payment", amount="22", currency="USD", paid_on="2024-05-01",category_id=category)
    sub = post("/subscriptions",title="Fixture service",amount="6",currency="USD",starts_on="2024-01-01",next_on="2024-01-31",cadence="monthly")
    subpath = "/subscriptions/"+sub["id"]
    post(subpath+"/payments", amount="6",currency="USD",paid_on="2024-01-31",category_id=category)
    assert get(subpath)["next_on"] == "2024-02-29"
    post(subpath+"/payments", amount="6",currency="USD",paid_on="2024-02-29",category_id=category)
    assert get(subpath)["next_on"] == "2024-03-31"
    asset = created(request(owner, "POST", "/assets", {"name":"Synthetic machine","purchase_price":"20","currency":"USD","request_id":str(uuid4())}))
    expense = post("/expenses", title="Machine purchase", amount="20", currency="USD", occurred_on="2024-06-02",
                   asset_id=asset["id"],category_id=category)
    bill = post("/bills",title="Machine invoice",amount="20",currency="USD",due_on="2024-06-02",category_id=refs["bills"][0]["id"])
    pay = post("/bills/"+bill["id"]+"/payments",amount="20",currency="USD",paid_on="2024-06-02",category_id=category,asset_id=asset["id"])
    assert get("/expenses/"+expense["id"])["bill_payment_id"] == pay["id"]
    report = get("/reports?start=2024-01-01&end=2024-12-31")
    assert Decimal(report["actual"]["USD"]) == Decimal("54")
    assert Decimal(report["subscription_monthly_estimate"]["USD"]) == Decimal("6")


def test_verified_ocr_finance_draft_requires_confirmation(finance_app):
    from app.workers.ocr import build
    from test_ocr import LINES, pdf_bytes
    from test_zzz_vault import upload

    app, settings, auth = finance_app
    owner, other = browser(app, auth.mail_directory), browser(app, auth.mail_directory)
    file = created(upload(owner, pdf_bytes(LINES), name="finance-invoice.pdf"))
    job = created(request(owner, "POST", "/vault/ocr/jobs", {"version_id": file["version_id"]}))
    payload = {"job_id": job["id"], "kind": "expense"}
    path = "/finance/ocr-draft"
    assert request(owner, "POST", path, payload).status_code == 409
    assert request(other, "POST", path, payload).status_code == 404
    worker = build(settings)
    try:
        worker.tick()
        created(request(owner, "POST", "/vault/ocr/jobs/" + job["id"] + "/review", {
            "decision": "verified", "fields": {"invoice_number": "LVT-100"}}))
        draft = created(request(owner, "POST", path, payload))
        assert draft["document"]["version_id"] == file["version_id"]
        assert created(request(owner, "GET", "/finance/expenses"))["total"] == 0
        category = created(request(owner, "GET", "/finance/catalog"))["expenses"][0]["id"]
        body = {"request_id":str(uuid4()), "title":"Confirmed invoice", "category_id":category,
                "occurred_on":"2024-04-05", "amount":"100", "currency":"INR", "ocr_job_id":job["id"]}
        posted = created(request(owner, "POST", "/finance/expenses", body))
        assert posted["document"]["version_id"] == file["version_id"]
        body["request_id"] = str(uuid4())
        assert created(request(owner, "POST", "/finance/expenses", body))["id"] == posted["id"]
    finally:
        worker.engine.dispose()


def test_custom_deadlines_and_subscription_insights(finance_app):
    app, _, auth = finance_app
    owner, other = browser(app, auth.mail_directory), browser(app, auth.mail_directory)
    deadline = {"request_id":str(uuid4()),"title":"Synthetic renewal deadline","notes":"Owner only note",
                "due_on":"2026-12-15","cadence":"monthly","amount":"12.50","currency":"INR"}
    root = "/finance/deadlines"
    item = created(request(owner,"POST",root,deadline))
    path = root+"/"+item["id"]
    assert request(other,"GET",path).status_code == 404
    assert created(request(owner,"POST",root,deadline))["id"] == item["id"]
    period = "?start=2026-12-01&end=2026-12-31"
    assert any(row["id"]==item["id"] for row in created(request(owner,"GET","/finance/calendar"+period))["entries"])
    candidate = next(row for row in created(request(owner,"GET","/finance/reminder-candidates"+period))["items"] if row["record_id"]==item["id"])
    assert candidate["source_module"]=="finance" and candidate["eligible"]
    updated = created(request(owner,"PUT",path,{**deadline,"status":"completed","revision":1}))
    assert updated["due_on"]=="2027-01-15"
    assert request(owner,"PUT",path,{**deadline,"revision":1}).status_code==409
    assert created(request(owner,"DELETE",path+"?revision=2"))["deleted"]
    assert request(owner,"GET",path).status_code==404
    sub = created(request(owner,"POST","/finance/subscriptions",{"request_id":str(uuid4()),"title":"Synthetic annual plan",
        "amount":"120","currency":"USD","starts_on":"2026-01-01","cadence":"yearly","usage":"unused"}))
    insights=created(request(owner,"GET","/finance/subscription-insights?selected="+sub["id"]))
    assert Decimal(insights["currencies"]["USD"]["hypothetical_monthly_savings"])==Decimal("10")
    assert Decimal(insights["currencies"]["USD"]["hypothetical_annual_savings"])==Decimal("120")
    assert request(other,"GET","/finance/subscription-insights?selected="+sub["id"]).status_code==422


def test_budget_threshold_validation_and_identity(finance_app):
    app, _, auth = finance_app
    owner = browser(app, auth.mail_directory)
    root="/finance"
    category=created(request(owner,"GET",root+"/catalog"))["expenses"][0]["id"]
    budget={"request_id":str(uuid4()),"title":"Threshold budget","amount":"100","currency":"INR",
            "starts_on":"2024-01-01","ends_on":"2024-12-31","thresholds":[30,70,100]}
    assert request(owner,"POST",root+"/budgets",{**budget,"thresholds":[70,30]}).status_code==422
    created(request(owner,"POST",root+"/budgets",budget))
    created(request(owner,"POST",root+"/expenses",{"request_id":str(uuid4()),"title":"Threshold fixture","category_id":category,
        "amount":"75","currency":"INR","occurred_on":"2024-02-01"}))
    period=root+"/reports?start=2024-01-01&end=2024-12-31"
    first=created(request(owner,"GET",period))["budgets"][0]
    second=created(request(owner,"GET",period))["budgets"][0]
    assert first["thresholds_reached"]==[30,70]
    assert first["threshold_candidates"]==second["threshold_candidates"]


def test_concurrent_payment_replays_post_once(finance_app):
    app, _, auth = finance_app
    owner = browser(app, auth.mail_directory)
    root="/finance"
    refs=created(request(owner,"GET",root+"/catalog"))
    bill=created(request(owner,"POST",root+"/bills",{"request_id":str(uuid4()),"title":"Concurrent synthetic bill",
        "category_id":refs["bills"][0]["id"],"amount":"90","currency":"USD","due_on":"2024-02-01"}))
    data={"request_id":str(uuid4()),"category_id":refs["expenses"][0]["id"],"amount":"29.99","currency":"USD","paid_on":"2024-02-01"}
    path=root+"/bills/"+bill["id"]+"/payments"
    with ThreadPoolExecutor(max_workers=2) as executor:
        results=list(executor.map(lambda _:created(request(owner,"POST",path,data)),range(2)))
    assert results[0]["id"]==results[1]["id"]
    report=created(request(owner,"GET",root+"/reports?start=2024-01-01&end=2024-12-31"))
    assert Decimal(report["actual"]["USD"])==Decimal("29.99")
