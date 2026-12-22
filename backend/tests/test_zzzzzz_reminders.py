"""Synthetic timezone, scheduling, persistence and delivery integration checks."""
from datetime import UTC, date, datetime, time, timedelta
from email import policy
from email.parser import BytesParser
from uuid import UUID,uuid4
from zoneinfo import ZoneInfo

from app.core.database import postgres_engine
from app.services.encryption.documents import Actor
from app.services.reminders.delivery import CaptureProvider, Delivery, SMTPProvider
from app.services.reminders.time_rules import civil_time, occurrence, occurrences, quiet_until
from app.services.reminders.engine import proposed_rule
from app.schemas.reminders import Preferences
from app.workers.reminders import Automation
from test_zzz_vault import browser, environment
from test_zzzz_asset_lifecycle import created,request
from test_zzzzz_finance import finance_app


def test_proposed_rule_respects_local_time_and_preferences():
    now = datetime(2026, 12, 18, 4, tzinfo=UTC)
    item = dict(source_module="documents", timezone="Asia/Kolkata", kind="document_expiry", due_on="2027-01-10")
    policy = Preferences(module_offsets={"documents": [4, 0]})
    assert proposed_rule(item, policy, now)[0]["offsets"] == [14, 4, 0]
    item["due_on"] = "2026-12-19"
    suggestion = proposed_rule(item, policy, now)[0]
    assert suggestion["offsets"] == [0] and suggestion["priority"] == "high"
    item["due_on"] = "2026-12-18"
    assert proposed_rule(item, policy, now)[0] is None
    policy.enabled_modules = []
    assert proposed_rule(item, policy, now - timedelta(days=2))[0] is None


def test_smtp_classification_without_network(monkeypatch):
    import smtplib
    from app.core.auth_settings import AuthSettings

    config = AuthSettings(_env_file=None, smtp_host="test.invalid", smtp_port=465)
    provider = SMTPProvider(config)

    class Adapter:
        submission_error = None
        exit_error = None

        def __enter__(self):
            return self

        def __exit__(self, *_):
            if self.exit_error:
                raise self.exit_error

        def send_message(self, _message):
            if self.submission_error:
                raise self.submission_error

    adapter = Adapter()
    monkeypatch.setattr(smtplib, "SMTP_SSL", lambda *args, **kwargs: adapter)
    def send():
        return provider.send("synthetic@example.invalid", "LifeVault reminder", "Synthetic body")

    adapter.submission_error = smtplib.SMTPDataError(450, b"temporary")
    assert send() == ("retry", "provider_temporary")
    adapter.submission_error = smtplib.SMTPDataError(550, b"rejected")
    assert send() == ("failed", "provider_rejected")
    adapter.submission_error = TimeoutError()
    assert send() == ("failed", "delivery_unknown")
    adapter.submission_error = None
    adapter.exit_error = TimeoutError()
    assert send() == ("delivered", "smtp_accepted")

    def fail_connect(*args, **kwargs):
        raise TimeoutError()

    monkeypatch.setattr(smtplib, "SMTP_SSL", fail_connect)
    assert send() == ("retry", "provider_unreachable")


def test_civil_scheduling_and_quiet_hours():
    assert civil_time(date(2024,2,29),time(9),"Asia/Kolkata").hour==3
    assert civil_time(date(2024,11,3),time(1,30),"America/New_York")==datetime(2024,11,3,5,30,tzinfo=UTC)
    assert civil_time(date(2024,3,10),time(2,30),"America/New_York")==datetime(2024,3,10,7,30,tzinfo=UTC)
    assert occurrence(date(2024,1,31),"monthly",1,1)==date(2024,2,29)
    assert occurrence(date(2024,1,31),"monthly",1,2)==date(2024,3,31)
    assert list(occurrences(date(2020,2,29),"yearly",1,date(2023,1,1),date(2024,12,1)))==[date(2023,2,28),date(2024,2,29)]
    assert quiet_until(datetime(2024,1,2,1,tzinfo=UTC),"UTC",time(22),time(7),[0])==datetime(2024,1,2,7,tzinfo=UTC)


def test_persistent_occurrence_delivery_and_owner_isolation(finance_app,tmp_path):
    app,settings,auth=finance_app
    owner,other=browser(app,auth.mail_directory),browser(app,auth.mail_directory)
    identity=created(request(owner,"GET","/auth/me"))
    engine=postgres_engine(settings.database_url.get_secret_value())
    automation=Automation(engine,settings,auth)
    service=Delivery(Actor(UUID(identity["id"]),UUID(identity["session_id"])),automation.vault)
    now=datetime.now(UTC)
    day=now.astimezone(ZoneInfo("Asia/Kolkata")).date()
    yesterday=day-timedelta(days=1)
    payload={"request_id":str(uuid4()),"title":"Synthetic private reminder","description":"Confidential synthetic text",
        "day":yesterday.isoformat(),"clock":"09:00","timezone":"Asia/Kolkata","channels":["in_app","email"]}
    assert owner.client.post("/api/v1/reminders",json=payload).status_code==403
    created(request(owner,"PUT","/notifications/preferences",{"channels":["in_app","email"]}))
    reminder=created(request(owner,"POST","/reminders",payload))
    assert request(other,"GET","/reminders/"+reminder["id"]).status_code==404
    assert request(other,"PUT","/reminders/"+reminder["id"],{**payload,"revision":1}).status_code in (404,409)
    try:
        service.reconcile(now)
        service.reconcile(now)
        assert service.publish(now)>=1
        service.publish(now)
        inbox=created(request(owner,"GET","/notifications"))
        assert len(inbox["items"])==1
        item=inbox["items"][0]
        assert created(request(owner,"GET","/notifications/unread"))["count"]==1
        assert request(other,"POST","/notifications/"+item["id"]+"/action",{"action":"read"}).status_code==404
        provider=CaptureProvider(auth.model_copy(update={"mail_directory":tmp_path/"reminder-capture"}))
        restarted=Delivery(Actor(UUID(identity["id"]),UUID(identity["session_id"])),automation.vault)
        assert restarted.email(provider,now)
        assert not restarted.email(provider,now)
        files=list((tmp_path/"reminder-capture").iterdir())
        assert len(files)==1
        email=BytesParser(policy=policy.default).parsebytes(files[0].read_bytes())
        assert email["Subject"]=="LifeVault reminder"
        assert "Confidential synthetic text" not in email.get_content()
        assert created(request(owner,"GET","/notifications/history"))["items"][0]["failure"]=="local_capture"
        assert created(request(other,"GET","/notifications/history"))["items"]==[]
        action="/notifications/"+item["id"]+"/action"
        assert created(request(owner,"POST",action,{"action":"snooze","until":(now+timedelta(minutes=20)).isoformat()}))["status"]=="snoozed"
        assert created(request(owner,"GET","/notifications/unread"))["count"]==0
        assert created(request(owner,"GET","/notifications?state=snoozed"))["items"][0]["id"]==item["id"]
        restarted.publish(now+timedelta(minutes=25))
        assert created(request(owner,"POST",action,{"action":"read"}))["read"]
        assert created(request(owner,"POST",action,{"action":"archive"}))["archived"]
        assert created(request(owner,"GET","/notifications?state=archived"))["items"][0]["id"]==item["id"]
    finally:
        engine.dispose()


def test_paid_bill_is_invalidated_before_publication(finance_app):
    app,settings,auth=finance_app
    owner=browser(app,auth.mail_directory)
    identity=created(request(owner,"GET","/auth/me"))
    engine=postgres_engine(settings.database_url.get_secret_value())
    service=Delivery(Actor(UUID(identity["id"]),UUID(identity["session_id"])),Automation(engine,settings,auth).vault)
    today=datetime.now(UTC).date()
    due=today-timedelta(days=1)
    prefs={"timezone":"UTC","module_offsets":{"finance":[0]}}
    created(request(owner,"PUT","/notifications/preferences",prefs))
    refs=created(request(owner,"GET","/finance/catalog"))
    bill=created(request(owner,"POST","/finance/bills",{"request_id":str(uuid4()),"title":"Fictional bill",
        "due_on":due.isoformat(),"amount":"15.25","currency":"INR","category_id":refs["bills"][0]["id"]}))
    try:
        service.reconcile()
        during=service.schedule(due,today)["items"]
        assert any(row["source"]==bill["id"] for row in during)
        created(request(owner,"POST","/finance/bills/"+bill["id"]+"/payments",{"request_id":str(uuid4()),
            "paid_on":due.isoformat(),"amount":"15.25","currency":"INR","category_id":refs["expenses"][0]["id"]}))
        service.publish()
        assert service.unread()["count"]==0
        assert any(row["status"]=="cancelled" and row["source"]==bill["id"] for row in service.schedule(due,today)["items"])
    finally:
        engine.dispose()


def test_daily_weekly_digests_capture_once(finance_app,tmp_path):
    app,settings,auth=finance_app
    owner=browser(app,auth.mail_directory)
    identity=created(request(owner,"GET","/auth/me"))
    engine=postgres_engine(settings.database_url.get_secret_value())
    service=Delivery(Actor(UUID(identity["id"]),UUID(identity["session_id"])),Automation(engine,settings,auth).vault)
    clock=datetime.now(UTC)
    monday=clock.date()+timedelta(days=(7-clock.weekday())%7)
    controlled=datetime.combine(monday,time(10),UTC)
    created(request(owner,"PUT","/notifications/preferences",{"timezone":"UTC","channels":["in_app","email"],
        "daily_digest":True,"weekly_digest":True}))
    created(request(owner,"POST","/reminders",{"request_id":str(uuid4()),"title":"Private synthetic agenda",
        "day":monday.isoformat(),"clock":"09:00","timezone":"UTC"}))
    try:
        service.reconcile(controlled)
        service.digest(controlled)
        service.digest(controlled)
        provider=CaptureProvider(auth.model_copy(update={"mail_directory":tmp_path/"digest-capture"}))
        assert service.email(provider,controlled)
        assert service.email(provider,controlled)
        assert not service.email(provider,controlled)
        files=list((tmp_path/"digest-capture").iterdir())
        texts=[BytesParser(policy=policy.default).parsebytes(item.read_bytes()).get_content() for item in files]
        assert len(texts)==2 and any("daily summary" in item for item in texts) and any("weekly summary" in item for item in texts)
        assert all("Private synthetic agenda" not in item for item in texts)
    finally:
        engine.dispose()


def test_interrupted_email_claim_is_not_replayed(finance_app):
    app, settings, auth = finance_app
    owner = browser(app, auth.mail_directory)
    identity = created(request(owner, "GET", "/auth/me"))
    engine = postgres_engine(settings.database_url.get_secret_value())
    actor = Actor(UUID(identity["id"]), UUID(identity["session_id"]))
    vault = Automation(engine, settings, auth).vault
    service = Delivery(actor, vault)
    now = datetime.now(UTC)
    created(request(owner, "PUT", "/notifications/preferences", {
        "timezone": "UTC", "channels": ["in_app", "email"],
    }))
    created(request(owner, "POST", "/reminders", {
        "request_id": str(uuid4()), "title": "Synthetic interrupted delivery",
        "day": (now.date() - timedelta(days=1)).isoformat(), "clock": "09:00",
        "timezone": "UTC", "channels": ["in_app", "email"],
    }))
    try:
        service.reconcile(now)
        service.publish(now)
        attempt_id, _ = service.claim("email", now)
        # The process disappears without acknowledging the claim.
        recovered = Delivery(actor, vault)
        assert recovered.claim("email", now + timedelta(minutes=3)) is None
        attempts = recovered.delivery_history(0)["items"]
        assert len(attempts) == 1
        assert attempts[0]["id"] == attempt_id
        assert attempts[0]["status"] == "failed"
        assert attempts[0]["failure"] == "delivery_unknown"
        assert request(owner, "POST", "/notifications/history/" + str(attempt_id) + "/retry").status_code == 409
        recovered.publish(now + timedelta(minutes=3))
        assert recovered.unread()["count"] == 1
    finally:
        engine.dispose()
