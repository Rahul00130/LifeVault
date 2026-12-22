"""Tests for Phase 11 universal search, analytics studio, reports, security and performance."""
from datetime import date, timedelta
from decimal import Decimal
from io import BytesIO
from time import perf_counter
import tracemalloc
from uuid import uuid4
from zipfile import ZipFile

from pypdf import PdfReader
import pytest

from fastapi.testclient import TestClient

from app.main import create_app
from app.services.auth.store import AuthError
from app.services.discovery import SearchRequest, interpret
from app.services import report_files
from app.workers.ocr import build as build_ocr_worker
from test_ocr import LINES as OCR_LINES, pdf_bytes
from test_zzz_vault import browser, call, environment, upload
from test_zzzz_asset_lifecycle import created, request
from test_zzzzz_finance import finance_app


def test_supported_local_patterns_preserve_residual_terms():
    today = date(2026, 12, 14)
    terms, filters = interpret(SearchRequest(query="Find Ｌａｐｔｏｐ documents"), today)
    assert terms == ["laptop"] and filters == {"source": "documents"}

    terms, filters = interpret(SearchRequest(query="Last month ke expenses"), today)
    assert not terms and filters["start"] == date(2026, 11, 1) and filters["end"] == date(2026, 11, 30)

    terms, filters = interpret(SearchRequest(query="pichle mahine ke bakaya bills above 500 rupees"), today)
    assert not terms
    assert filters == {
        "source": "bills",
        "status": "unpaid",
        "start": date(2026, 11, 1),
        "end": date(2026, 11, 30),
        "minimum": Decimal("500.0001"),
        "currency": "INR",
    }

    terms, filters = interpret(SearchRequest(query="is hafte ke assets under 2000 rs"), today)
    assert not terms
    assert filters["source"] == "assets"
    assert filters["maximum"] == Decimal("2000")
    assert filters["currency"] == "INR"
    assert filters["start"] == date(2026, 12, 14) and filters["end"] == date(2026, 12, 20)

    terms, filters = interpret(SearchRequest(query="याद passport"), today)
    assert terms == ["passport"] and filters == {"source": "reminders"}

    terms, filters = interpret(SearchRequest(query="संपत्ति laptop"), today)
    assert terms == ["laptop"] and filters == {"source": "assets"}

    with pytest.raises(AuthError):
        interpret(SearchRequest(query='"unclosed phrase'), today)
    with pytest.raises(AuthError):
        interpret(SearchRequest(query="one two three four five six seven eight nine"), today)


def test_private_search_ocr_reminders_and_security(finance_app):
    app, settings, auth = finance_app
    owner = browser(app, auth.mail_directory)
    other = browser(app, auth.mail_directory)

    # 1. Document + confirmed OCR fields (and unverified OCR must not leak/match)
    doc_res = upload(owner, pdf_bytes(OCR_LINES), name="invoice-fixture.pdf")
    assert doc_res.status_code == 201
    version_id = doc_res.json()["version_id"]
    queued = call(owner, "POST", "/ocr/jobs", json={"version_id": version_id})
    assert queued.status_code == 202
    job_id = queued.json()["id"]
    ocr_worker = build_ocr_worker(settings)
    ocr_worker.tick()
    # Before review verification, OCR value LVT-100 must NOT match
    pre_verify = created(request(owner, "POST", "/discovery/search", {"query": "LVT-100", "source": "documents"}))
    assert pre_verify["items"] == []
    # Verify with corrected value LVT-101
    assert call(owner, "POST", f"/ocr/jobs/{job_id}/review", json={
        "decision": "verified",
        "classification": "purchase_invoice",
        "fields": {"invoice_number": "LVT-101"},
    }).status_code == 200
    post_verify = created(request(owner, "POST", "/discovery/search", {"query": "LVT-101", "source": "documents"}))
    assert len(post_verify["items"]) == 1
    assert post_verify["items"][0]["match"] == "Confirmed OCR match"
    assert created(request(other, "POST", "/discovery/search", {"query": "LVT-101", "source": "documents"}))["items"] == []

    # 2. Asset + Warranty + Reminder + Finance (with refund/reimbursement)
    asset = created(request(owner, "POST", "/assets", {
        "request_id": str(uuid4()), "name": "Synthetic Laptop Pro", "brand": "FictionalBrand",
        "purchase_price": "1200.00", "currency": "USD",
    }))
    created(request(owner, "POST", f"/assets/{asset['id']}/warranties", {
        "kind": "manufacturer", "provider": "SyntheticCare",
        "starts_on": "2025-01-01", "duration_months": 12,
    }))
    created(request(owner, "POST", "/reminders", {
        "request_id": str(uuid4()), "title": "Renew passport check",
        "notes": "Synthetic travel note", "day": "2026-12-20", "clock": "09:00",
        "timezone": "UTC", "priority": "high", "offsets": [0],
    }))
    refs = created(request(owner, "GET", "/finance/catalog"))
    cat_id = refs["expenses"][0]["id"]
    bill_cat_id = refs["bills"][0]["id"]
    ins_type_id = refs["insurance"][0]["id"]
    expense = created(request(owner, "POST", "/finance/expenses", {
        "request_id": str(uuid4()), "title": "Fictional Laptop repair", "amount": "25.00", "currency": "INR",
        "occurred_on": "2025-06-12", "category_id": cat_id,
    }))
    created(request(owner, "POST", f"/finance/expenses/{expense['id']}/adjustments", {
        "request_id": str(uuid4()), "kind": "refund", "amount": "5.00", "occurred_on": "2025-06-13",
    }))
    bill = created(request(owner, "POST", "/finance/bills", {
        "request_id": str(uuid4()), "title": "Synthetic Power Bill", "due_on": "2025-06-20",
        "amount": "100.00", "currency": "INR", "category_id": bill_cat_id,
    }))
    created(request(owner, "POST", "/finance/subscriptions", {
        "request_id": str(uuid4()), "title": "Synthetic Cloud Vault", "amount": "10.00",
        "currency": "USD", "starts_on": "2025-01-01", "cadence": "monthly", "next_on": "2025-06-25",
    }))
    created(request(owner, "POST", "/finance/insurance", {
        "request_id": str(uuid4()), "title": "Synthetic Policy", "provider": "Synthetic Assurance",
        "reference": "POL-99", "policyholder": "Synthetic Owner", "premium": "500.00",
        "currency": "INR", "type_id": ins_type_id,
        "starts_on": "2025-01-01", "expires_on": "2026-12-31", "renewal_on": "2025-06-28",
    }))

    # Search with category filter, fuzzy match, reminder source, and CSRF guard
    assert owner.client.post("/api/v1/discovery/search", json={"query": "Laptop"}).status_code == 403
    fuzzy = created(request(owner, "POST", "/discovery/search", {"query": "Lptop", "source": "assets"}))
    assert fuzzy["items"] and fuzzy["items"][0]["match"] == "Approximate title match"
    rem_hits = created(request(owner, "POST", "/discovery/search", {"query": "passport", "source": "reminders"}))
    assert rem_hits["items"] and rem_hits["items"][0]["source"] == "reminders"
    cat_hits = created(request(owner, "POST", "/discovery/search", {
        "query": "", "source": "bills", "category": refs["bills"][0]["label"],
    }))
    assert any(item["id"] == bill["id"] for item in cat_hits["items"])

    # SQL injection & XSS safety
    sqli = created(request(owner, "POST", "/discovery/search", {"query": "'; DROP TABLE lifevault.documents; --"}))
    assert sqli["items"] == []
    assert request(owner, "POST", "/discovery/search", {"status": "paid';--"}).status_code == 422

    # Preferences: opt-in history, saved search, XSS-string roundtrip, cross-user isolation
    xss_name = "<script>alert(1)</script> Repairs"
    body = {"query": '"Laptop repair"', "source": "expenses", "currency": "INR", "minimum": "20"}
    preferences = {"history_enabled": True, "history": [body], "searches": [{"name": xss_name, "search": body}]}
    created(request(owner, "PUT", "/discovery/preferences", preferences))
    assert created(request(owner, "GET", "/discovery/preferences"))["searches"][0]["name"] == xss_name
    assert created(request(other, "GET", "/discovery/preferences"))["searches"] == []
    # Disabling history clears stored history
    created(request(owner, "PUT", "/discovery/preferences", {**preferences, "history_enabled": False}))
    assert created(request(owner, "GET", "/discovery/preferences"))["history"] == []


def test_all_analytics_sections_comparisons_and_reports(finance_app):
    app, _, auth = finance_app
    owner = browser(app, auth.mail_directory)
    other = browser(app, auth.mail_directory)

    refs = created(request(owner, "GET", "/finance/catalog"))
    cat_id = refs["expenses"][0]["id"]
    expense = created(request(owner, "POST", "/finance/expenses", {
        "request_id": str(uuid4()), "title": "Fictional Laptop repair", "amount": "25.00", "currency": "INR",
        "occurred_on": "2025-06-12", "category_id": cat_id,
    }))
    created(request(owner, "POST", f"/finance/expenses/{expense['id']}/adjustments", {
        "request_id": str(uuid4()), "kind": "refund", "amount": "5.00", "occurred_on": "2025-06-13",
    }))
    created(request(owner, "POST", "/finance/expenses", {
        "request_id": str(uuid4()), "title": "Prior month cost", "amount": "10.00", "currency": "INR",
        "occurred_on": "2025-05-12", "category_id": cat_id,
    }))

    # All 8 analytics sections return 200 with no-store
    sections = ("finance", "assets", "documents", "warranties", "insurance", "subscriptions", "reminders", "organization")
    for section in sections:
        res = request(owner, "POST", "/discovery/analytics", {
            "section": section, "start": "2025-06-01", "end": "2025-06-30",
        })
        assert res.status_code == 200, (section, res.text)
        assert "no-store" in res.headers["Cache-Control"]

    fin = created(request(owner, "POST", "/discovery/analytics", {
        "section": "finance", "start": "2025-06-01", "end": "2025-06-30",
        "currency": "INR", "category_id": cat_id,
    }))
    assert Decimal(fin["actual"]["INR"]) == Decimal("20.0000")
    assert Decimal(fin["cash"]["INR"]["gross"]) == Decimal("25.0000")
    assert Decimal(fin["cash"]["INR"]["credits"]) == Decimal("5.0000")
    assert created(request(other, "POST", "/discovery/analytics", {
        "section": "finance", "start": "2025-06-01", "end": "2025-06-30",
    }))["actual"] == {}

    comp = created(request(owner, "POST", "/discovery/comparison", {
        "section": "finance", "start": "2025-06-01", "end": "2025-06-30", "currency": "INR",
    }))
    assert Decimal(comp["items"][0]["previous"]) == Decimal("10.0000")
    assert Decimal(comp["items"][0]["current"]) == Decimal("20.0000")
    assert Decimal(comp["items"][0]["difference"]) == Decimal("10.0000")

    # CSV, XLSX, PDF downloads with formula injection defense & Unicode
    spec = {
        "section": "finance", "start": "2025-06-01", "end": "2025-06-30",
        "title": "=Fixture ₹ रिपोर्ट", "currency": "INR",
    }
    csv_res = request(owner, "POST", "/discovery/report", spec)
    assert csv_res.status_code == 200
    assert "'=Fixture" in csv_res.text and "actual,INR,20.0000" in csv_res.text
    assert "no-store" in csv_res.headers["Cache-Control"]
    assert 'filename="lifevault-analytics-finance.csv"' in csv_res.headers["Content-Disposition"]

    xlsx_res = request(owner, "POST", "/discovery/report", {**spec, "format": "xlsx"})
    assert xlsx_res.status_code == 200
    with ZipFile(BytesIO(xlsx_res.content)) as archive:
        assert archive.testzip() is None
        sheet = archive.read("xl/worksheets/sheet1.xml")
        assert b't="inlineStr"' in sheet and b"<v>20.0000" in sheet

    pdf_res = request(owner, "POST", "/discovery/report", {**spec, "format": "pdf"})
    assert pdf_res.status_code == 200 and len(PdfReader(BytesIO(pdf_res.content)).pages) == 1

    # Multi-page PDF & >500-row guard
    big_rows = [(f"metric_{i}", "INR", Decimal("12.34")) for i in range(70)]
    multi_pdf = report_files.pdf("Multi-page test ₹", "finance", date(2025, 6, 1), date(2025, 6, 30), big_rows)
    assert len(PdfReader(BytesIO(multi_pdf)).pages) == 3


def test_discovery_performance_and_truncation_disclosure(environment):
    settings, auth, _ = environment
    auth = auth.model_copy(update={"account_limit": 300, "network_limit": 500})
    app = create_app(settings, auth)
    with TestClient(app):
        owner = browser(app, auth.mail_directory)
        refs = created(request(owner, "GET", "/finance/catalog"))
        cat_id = refs["expenses"][0]["id"]
        for index in range(130):
            created(request(owner, "POST", "/finance/expenses", {
                "request_id": str(uuid4()),
                "title": f"Synthetic benchmark cost {index}",
                "amount": "10.00",
                "currency": "INR",
                "occurred_on": (date(2025, 1, 1) + timedelta(days=index % 180)).isoformat(),
                "category_id": cat_id,
            }))

        from statistics import median
        search_times, analytics_times, csv_times, xlsx_times, pdf_times = [], [], [], [], []
        spec = {"section": "finance", "start": "2025-01-01", "end": "2025-12-31", "title": "Benchmark"}
        tracemalloc.start()
        for _ in range(3):
            t0 = perf_counter()
            res = created(request(owner, "POST", "/discovery/search", {"query": "benchmark", "source": "expenses"}))
            search_times.append((perf_counter() - t0) * 1000)
            assert res["truncated"] is True and res["scanned_limit"] == 120 and res["scanned_count"] == 120

            t1 = perf_counter()
            created(request(owner, "POST", "/discovery/analytics", {
                "section": "finance", "start": "2025-01-01", "end": "2025-12-31",
            }))
            analytics_times.append((perf_counter() - t1) * 1000)

            t2 = perf_counter()
            assert request(owner, "POST", "/discovery/report", {**spec, "format": "csv"}).status_code == 200
            csv_times.append((perf_counter() - t2) * 1000)

            t3 = perf_counter()
            assert request(owner, "POST", "/discovery/report", {**spec, "format": "xlsx"}).status_code == 200
            xlsx_times.append((perf_counter() - t3) * 1000)

            t4 = perf_counter()
            assert request(owner, "POST", "/discovery/report", {**spec, "format": "pdf"}).status_code == 200
            pdf_times.append((perf_counter() - t4) * 1000)

        _, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        search_ms, analytics_ms = median(search_times), median(analytics_times)
        print(
            f"PERF_DISCOVERY_MEDIAN(3x130rows) search={search_ms:.1f}ms analytics={analytics_ms:.1f}ms "
            f"csv={median(csv_times):.1f}ms xlsx={median(xlsx_times):.1f}ms pdf={median(pdf_times):.1f}ms "
            f"peak_mem={peak / 1024**2:.2f}MiB"
        )
        assert search_ms < 5000 and analytics_ms < 5000


def test_advanced_search_parser_and_legacy_priority():
    today = date(2026, 12, 15)

    terms, filters = interpret(
        SearchRequest(query="Unread notifications"), today
    )
    assert terms == []
    assert filters["source"] == "notifications"
    assert filters["status"] == "unread"

    terms, filters = interpret(
        SearchRequest(query="Snoozed notifications"), today
    )
    assert terms == []
    assert filters["status"] == "snoozed"

    terms, filters = interpret(
        SearchRequest(query="Custom deadlines next month"), today
    )
    assert terms == []
    assert filters["source"] == "deadlines"
    assert filters["start"] == date(2027, 1, 1)
    assert filters["end"] == date(2027, 1, 31)

    assert SearchRequest(priority="medium").priority == "normal"
    assert SearchRequest(priority="high").priority == "high"
    assert SearchRequest(favorite_only=True).favorite_only is True
    assert SearchRequest(sort="newest").sort == "newest"
    assert SearchRequest(date_type="expiry").date_type == "expiry"


def test_notification_search_owner_scope(finance_app):
    app, _, auth = finance_app
    owner = browser(app, auth.mail_directory)
    other = browser(app, auth.mail_directory)

    for client in (owner, other):
        for state in ("read", "unread", "archived", "snoozed"):
            response = request(client, "POST", "/discovery/search", {
                "source": "notifications",
                "status": state,
                "query": "unique-nonexistent-notification-fixture",
            })
            assert response.status_code == 200
            assert response.json()["items"] == []

    response = request(owner, "POST", "/discovery/search", {
        "source": "deadlines",
        "query": "unique-nonexistent-deadline-fixture",
    })
    assert response.status_code == 200
    assert response.json()["items"] == []


def test_real_notification_search_lifecycle(finance_app):
    from datetime import UTC, datetime, timedelta
    from uuid import UUID, uuid4
    from app.core.database import postgres_engine
    from app.services.encryption.documents import Actor
    from app.services.reminders.delivery import Delivery
    from app.workers.reminders import Automation

    app, settings, auth = finance_app
    owner = browser(app, auth.mail_directory)
    other = browser(app, auth.mail_directory)

    identity = created(request(owner, "GET", "/auth/me"))
    engine = postgres_engine(settings.database_url.get_secret_value())
    automation = Automation(engine, settings, auth)

    service = Delivery(
        Actor(UUID(identity["id"]), UUID(identity["session_id"])),
        automation.vault
    )

    now = datetime.now(UTC)
    title = "Synthetic discovery notification " + uuid4().hex[:8]

    def search_items(client, **filters):
        response = request(client, "POST", "/discovery/search", {
            "source": "notifications",
            "query": title,
            **filters
        })
        assert response.status_code == 200
        return response.json()["items"]

    try:
        created(request(owner, "PUT", "/notifications/preferences", {
            "timezone": "UTC",
            "channels": ["in_app"]
        }))

        created(request(owner, "POST", "/reminders", {
            "request_id": str(uuid4()),
            "title": title,
            "day": (now.date() - timedelta(days=1)).isoformat(),
            "clock": "09:00",
            "timezone": "UTC",
            "channels": ["in_app"],
            "priority": "high"
        }))

        service.reconcile(now)
        service.publish(now)

        items = search_items(owner, status="unread")
        assert len(items) == 1
        item_id = items[0]["id"]

        assert search_items(other, status="unread") == []
        assert len(search_items(owner, priority="high")) == 1
        assert search_items(owner, priority="low") == []

        action = "/notifications/" + item_id + "/action"

        created(request(owner, "POST", action, {
            "action": "snooze",
            "until": (now + timedelta(minutes=20)).isoformat()
        }))

        assert search_items(owner, status="unread") == []
        assert len(search_items(owner, status="snoozed")) == 1
        assert search_items(other, status="snoozed") == []

        service.publish(now + timedelta(minutes=25))

        created(request(owner, "POST", action, {
            "action": "read"
        }))

        assert len(search_items(owner, status="read")) == 1

        created(request(owner, "POST", action, {
            "action": "archive"
        }))

        assert search_items(owner) == []
        assert len(search_items(owner, status="archived")) == 1
        assert search_items(other, status="archived") == []

    finally:
        engine.dispose()


def test_custom_deadline_discovery_lifecycle(finance_app):
    from uuid import uuid4

    app, _, auth = finance_app
    owner = browser(app, auth.mail_directory)
    other = browser(app, auth.mail_directory)

    title = "Synthetic renewal " + uuid4().hex[:8]

    payload = {
        "request_id": str(uuid4()),
        "title": title,
        "notes": "Synthetic confidential note",
        "due_on": "2026-12-15",
        "cadence": "monthly",
        "amount": "12.50",
        "currency": "INR",
        "priority": "high"
    }

    root = "/finance/deadlines"

    item = created(request(owner, "POST", root, payload))
    path = root + "/" + item["id"]

    def find(client, **filters):
        response = request(client, "POST", "/discovery/search", {
            "query": title,
            **filters
        })
        assert response.status_code == 200
        return response.json()["items"]

    results = find(owner, source="deadlines")
    assert len(results) == 1
    assert results[0]["id"] == item["id"]

    assert find(other, source="deadlines") == []
    assert find(owner, source="reminders") == []

    assert len(find(
        owner,
        source="deadlines",
        currency="INR",
        minimum="10",
        maximum="15"
    )) == 1

    assert find(owner, source="deadlines", minimum="20") == []
    assert find(owner, source="deadlines", currency="USD") == []

    assert len(find(owner, source="deadlines", priority="high")) == 1
    assert find(owner, source="deadlines", priority="low") == []

    updated = created(request(owner, "PUT", path, {
        **payload,
        "status": "completed",
        "revision": 1
    }))

    assert updated["due_on"] == "2027-01-15"

    results = find(owner, source="deadlines")
    assert len(results) == 1
    assert str(results[0]["date"]) == "2027-01-15"

    created(request(owner, "DELETE", path + "?revision=2"))

    assert find(owner, source="deadlines") == []
    assert find(owner, source="deadlines", archived=True) == []


def test_advanced_financial_timeseries(finance_app):
    from decimal import Decimal
    from uuid import uuid4

    app, _, auth = finance_app
    owner = browser(app, auth.mail_directory)
    other = browser(app, auth.mail_directory)

    refs = created(
        request(owner, "GET", "/finance/catalog")
    )

    category = refs["expenses"][0]["id"]

    def expense(title, amount, day, currency):
        return created(request(
            owner,
            "POST",
            "/finance/expenses",
            {
                "request_id": str(uuid4()),
                "title": title,
                "amount": amount,
                "currency": currency,
                "occurred_on": day,
                "category_id": category,
            }
        ))

    first = expense(
        "Synthetic January expense",
        "100",
        "2026-01-10",
        "INR"
    )

    expense(
        "Synthetic February expense",
        "200",
        "2026-02-15",
        "INR"
    )

    expense(
        "Synthetic foreign expense",
        "50",
        "2026-02-20",
        "USD"
    )

    created(request(
        owner,
        "POST",
        "/finance/expenses/" + first["id"] + "/adjustments",
        {
            "request_id": str(uuid4()),
            "kind": "refund",
            "amount": "20",
            "occurred_on": "2026-01-15",
        }
    ))

    def analytics(client, **filters):
        response = request(
            client,
            "POST",
            "/discovery/analytics",
            {
                "section": "finance",
                "start": "2026-01-01",
                "end": "2026-12-31",
                **filters,
            }
        )

        assert response.status_code == 200
        return response.json()

    monthly = analytics(
        owner,
        granularity="monthly",
        currency="INR"
    )["timeseries"]["items"]

    assert len(monthly) == 2
    assert monthly[0]["period"] == "2026-01-01"
    assert Decimal(monthly[0]["gross"]) == Decimal("100")
    assert Decimal(monthly[0]["credits"]) == Decimal("20")
    assert Decimal(monthly[0]["refunds"]) == Decimal("20")
    assert Decimal(monthly[0]["reimbursements"]) == Decimal("0")
    assert Decimal(monthly[0]["other_credits"]) == Decimal("0")

    for row in monthly:
        assert Decimal(row["credits"]) == (
            Decimal(row["refunds"])
            + Decimal(row["reimbursements"])
            + Decimal(row["other_credits"])
        )
    assert Decimal(monthly[0]["net"]) == Decimal("80")
    assert Decimal(monthly[1]["net"]) == Decimal("200")

    for granularity in (
        "daily", "weekly", "monthly",
        "quarterly", "yearly"
    ):
        result = analytics(
            owner,
            granularity=granularity,
            currency="INR"
        )["timeseries"]["items"]

        assert sum(
            Decimal(row["gross"]) for row in result
        ) == Decimal("300")

        assert sum(
            Decimal(row["credits"]) for row in result
        ) == Decimal("20")

        assert sum(
            Decimal(row["net"]) for row in result
        ) == Decimal("280")

        assert all(
            row["currency"] == "INR" for row in result
        )

    yearly = analytics(
        owner,
        granularity="yearly"
    )["timeseries"]["items"]

    totals = {
        row["currency"]: Decimal(row["net"])
        for row in yearly
    }

    assert totals == {
        "INR": Decimal("280"),
        "USD": Decimal("50"),
    }

    filtered = analytics(
        owner,
        currency="INR",
        category_id=category
    )

    assert filtered["outstanding_bills"] == {}
    assert filtered["commitments"] == {}

    assert sum(
        Decimal(row["net"])
        for row in filtered["timeseries"]["items"]
    ) == Decimal("280")

    assert analytics(
        other,
        granularity="yearly"
    )["timeseries"]["items"] == []
