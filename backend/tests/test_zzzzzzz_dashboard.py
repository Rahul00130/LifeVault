"""Database-derived dashboard tests with isolated owners."""
from datetime import date, timedelta
from decimal import Decimal
from uuid import uuid4

from test_zzz_vault import browser, environment, synthetic_png, upload
from test_zzzz_asset_lifecycle import created, request
from test_zzzzz_finance import finance_app


def test_dashboard_reads_and_layout_are_owner_scoped(finance_app):
    app, _, auth = finance_app
    owner, other = browser(app, auth.mail_directory), browser(app, auth.mail_directory)
    assert owner.client.put("/api/v1/dashboard/layout", json={}).status_code == 403
    assert created(request(owner, "GET", "/dashboard/documents"))["documents"] == 0
    assert created(request(owner, "GET", "/dashboard/summary"))["verified"]
    defaults = created(request(owner, "GET", "/dashboard/layout"))
    changed = {**defaults, "density": "compact", "hidden": ["documents"], "currency": "INR"}
    assert created(request(owner, "PUT", "/dashboard/layout", changed)) == changed
    assert created(request(owner, "GET", "/dashboard/layout")) == changed
    assert created(request(other, "GET", "/dashboard/layout")) == defaults
    assert request(owner,"PUT","/dashboard/layout",{**defaults,"order":["assets"]*8}).status_code==422
    asset = created(request(owner, "POST", "/assets", {
        "request_id": str(uuid4()), "name": "Synthetic dashboard asset", "brand": "Synthetic Manufacturer",
    }))
    assert asset["name"]=="Synthetic dashboard asset"
    assert created(request(owner, "GET", "/dashboard/summary"))["active_assets"]==1
    assert created(request(other, "GET", "/dashboard/summary"))["active_assets"]==0
    organization = created(request(owner, "GET", "/dashboard/organization"))
    assert {"label": "Manufacturer and model", "complete": 0, "total": 1, "link": "/app/assets"} in organization["factors"]
    assert organization["insights"][0]["link"] == "/app/assets/" + asset["id"]
    assert created(request(other, "GET", "/dashboard/organization"))["insights"] == []
    assert created(request(owner, "GET", "/dashboard/assets"))["categories"] == [
        {"id": None, "label": "Uncategorized", "count": 1},
    ]
    uploaded=created(upload(owner,synthetic_png(),title="Private fictional dashboard document"))
    docs=created(request(owner,"GET","/dashboard/documents"))
    assert docs["documents"]==1 and docs["recent"][0]["id"]==uploaded["id"]
    assert docs["recent"][0]["title"]=="Private fictional dashboard document"
    assert created(request(other,"GET","/dashboard/documents"))["recent"]==[]
    insight = "/dashboard/insights/document:" + uploaded["id"] + ":2026-12-30"
    assert owner.client.put("/api/v1" + insight, json={"dismissed": True}).status_code == 403
    hidden = created(request(owner, "PUT", insight, {"dismissed": True}))
    assert len(hidden["dismissed"]) == 1
    assert created(request(owner, "GET", "/dashboard/insights")) == hidden
    assert created(request(other, "GET", "/dashboard/insights")) == {"dismissed": []}
    assert created(request(owner, "PUT", insight, {"dismissed": False})) == {"dismissed": []}
    refs=created(request(owner,"GET","/finance/catalog"))
    for code in ("INR","USD"):
        created(request(owner,"POST","/finance/expenses",{"request_id":str(uuid4()),"title":"Synthetic dashboard cost",
            "amount":"19.95","currency":code,"occurred_on":"2025-06-12","category_id":refs["expenses"][0]["id"]}))
    url="/dashboard/finance?start=2025-06-01&end=2025-06-30"
    report=created(request(owner,"GET",url))
    assert {k:Decimal(v) for k,v in report["actual"].items()}=={"INR":Decimal("19.95"),"USD":Decimal("19.95")}
    assert created(request(other,"GET",url))["cash"]=={}
    assert created(request(owner,"GET","/dashboard/activity"))["items"]
    today=created(request(owner, "GET", "/dashboard/summary"))["date"]
    current = created(request(owner,"GET","/dashboard/agenda?start="+today+"&end="+today))
    assert current["insurance"] == {"pending_claims": 0, "period_premiums": {}}
    horizon = (date.fromisoformat(today) + timedelta(days=89)).isoformat()
    assert created(request(owner, "GET", f"/dashboard/agenda?start={today}&end={horizon}"))["commitments"]["entries"] == []
    historical = created(request(owner,"GET","/dashboard/agenda?start=2025-06-01&end=2025-06-30"))
    assert not any(entry["type"] == "expenses" for entry in historical["commitments"]["entries"])
    bill = created(request(owner, "POST", "/finance/bills", {
        "request_id": str(uuid4()), "title": "Synthetic dashboard obligation", "due_on": today,
        "amount": "25", "currency": "INR", "category_id": refs["bills"][0]["id"],
    }))
    forecast = f"?start={today}&end={horizon}"
    expected = created(request(owner, "GET", "/dashboard/finance" + forecast))
    assert Decimal(expected["commitments"]["INR"]) == Decimal("25")
    assert expected["actual"] == {}
    before = created(request(owner, "GET", "/dashboard/organization"))
    bill_hint = next(item for item in before["insights"] if item["title"] in {"Bill due", "Bill overdue"})
    created(request(owner, "PUT", "/dashboard/insights/" + bill_hint["id"], {"dismissed": True}))
    created(request(owner, "POST", "/finance/bills/" + bill["id"] + "/payments", {
        "request_id": str(uuid4()), "amount": "25", "currency": "INR",
        "paid_on": today, "category_id": refs["expenses"][0]["id"],
    }))
    settled = created(request(owner, "GET", "/dashboard/finance" + forecast))
    assert settled["commitments"] == {}
    assert Decimal(settled["actual"]["INR"]) == Decimal("25")
    after = created(request(owner, "GET", "/dashboard/organization"))
    assert all(item["id"] != bill_hint["id"] for item in after["insights"])
    near = (date.fromisoformat(today) + timedelta(days=3)).isoformat()
    policy = created(request(owner, "POST", "/finance/insurance", {
        "request_id": str(uuid4()), "title": "Synthetic policy", "provider": "Fixture insurer",
        "policyholder": "Fixture", "reference": "SYNTHETIC-POLICY", "premium": "12",
        "currency": "USD", "type_id": refs["insurance"][0]["id"], "starts_on": today,
        "renewal_on": near, "premium_due_on": near,
    }))
    subscription = created(request(owner, "POST", "/finance/subscriptions", {
        "request_id": str(uuid4()), "title": "Synthetic subscription", "amount": "5",
        "currency": "USD", "starts_on": today, "next_on": near, "trial_end": near, "cadence": "monthly",
    }))
    with_commitments = created(request(owner, "GET", "/dashboard/finance" + forecast))
    assert Decimal(with_commitments["commitments"]["USD"]) == Decimal("17")
    insights = created(request(owner, "GET", "/dashboard/organization"))["insights"]
    assert {entry["title"] for entry in insights} >= {"Insurance renewal", "Subscription trial end"}
    created(request(owner, "POST", "/finance/subscriptions/" + subscription["id"] + "/archive", {
        "revision": subscription["revision"],
    }))
    created(request(owner, "POST", "/finance/insurance/" + policy["id"] + "/archive", {
        "revision": policy["revision"],
    }))
    assert created(request(owner, "GET", "/dashboard/finance" + forecast))["commitments"] == {}
    after_archive = created(request(owner, "GET", "/dashboard/organization"))["insights"]
    assert not {"Insurance renewal", "Subscription trial end"} & {entry["title"] for entry in after_archive}
