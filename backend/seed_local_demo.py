"""Populate only the explicitly isolated hackathon database, through the application API."""
from datetime import date, timedelta
import json
import os
from pathlib import Path
import sys
from uuid import uuid4
from calendar import monthrange

from fastapi.testclient import TestClient
from sqlalchemy import make_url, select, text
from sqlalchemy.orm import Session

from app.core.settings import Settings
from app.core.auth_settings import AuthSettings
from app.core.database import postgres_engine
from app.models.authentication import AuthState
from app.models.identity import User, UserProfile, Role, UserRole, UserSecuritySettings
from app.services.auth.security import PASSWORDS, now
from app.services.documents.demo import samples

stage = "configuration"


def seed():
    global stage
    cfg = Settings(_env_file=None)
    auth = AuthSettings(_env_file=None)
    if cfg.local_mode != "demo" or not cfg.vault_test_scanner or auth.smtp_host:
        raise RuntimeError("Demo only")
    pending = cfg.local_storage_root.parent / "fixtures.json"
    state = json.loads(pending.read_text()) if pending.exists() else {}
    if state.get("complete"):
        return
    admin = make_url(os.environ["MIGRATION_DATABASE_URL"])
    runtime = make_url(cfg.database_url.get_secret_value())
    if admin.username != "lifevault_migrator" or admin.query or admin.set(
            username=runtime.username, password=runtime.password) != runtime:
        raise RuntimeError("Unexpected seed target")
    password = os.environ["DEMO_LOGIN_SECRET"]
    stage = "accounts"
    with Session(postgres_engine(admin)) as db, db.begin():
        if tuple(db.execute(text("SELECT current_database(), inet_server_port(),current_user")).one()) != (
                "lifevault_test_hackathon", 55434, "lifevault_migrator"):
            raise RuntimeError("Wrong DB")
        for code, email, name in [("administrator","demo@example.invalid","Mira"),
                                  ("member","family@example.invalid","Arjun")]:
            if db.scalar(select(User.id).where(User.email_normalized == email)):
                continue
            uid = uuid4()
            db.add(User(id=uid, email_normalized=email, password_hash=PASSWORDS.hash(password),
                        status="active", email_verified_at=now()))
            db.flush()
            db.add_all([UserProfile(owner_id=uid, display_name=name, preferred_currency="INR",timezone="Asia/Kolkata"),
                        UserSecuritySettings(user_id=uid), AuthState(user_id=uid,accepted_at=now(),notice_version="dev-2026-12-12"),
                        UserRole(user_id=uid,role_id=db.scalar(select(Role.id).where(Role.code==code)))])
    from app.main import create_app
    with TestClient(create_app(cfg,auth),base_url=auth.web_origin) as client:
        def save(key, value):
            state[key] = value
            temp = pending.with_suffix(".tmp")
            temp.write_text(json.dumps(state))
            temp.replace(pending)
            return value

        def call(label, path, body=None, files=None, cache=True):
            global stage
            stage = label
            if cache and label in state:
                return state[label]
            headers = {"Origin":auth.web_origin,"X-CSRF-Token":client.get("/api/v1/auth/csrf").json()["csrf"]}
            r = client.request("POST" if body is not None or files else "GET","/api/v1"+path,
                               json=body, files=files, headers=headers)
            if not r.is_success:
                reason = r.json().get("detail","")
                print("Demo stage", label, r.status_code, reason if isinstance(reason,str) and reason.replace("_","").isalnum() else "invalid",flush=True)
                raise RuntimeError("API request rejected")
            value = r.json() if r.content else {}
            if not cache:
                return value
            return save(label, {k:v for k,v in value.items() if k in ("id","version_id")})

        call("login","/auth/login",{"email":"demo@example.invalid","password":password}, cache=False)
        today = date.today()
        day = lambda n: (today + timedelta(days=n)).isoformat()
        def item(label,path,**data):
            return call(label,path,{"request_id":str(uuid4()),**data})
        refs=call("catalog","/finance/catalog",cache=False)
        for i,(title,amount) in enumerate([("Metro pass",1200),("Weekly groceries",2380),("Design workshop",1499),
                                          ("Home supplies",825),("Cafe lunch",460),("Book store",785)]):
            item("expense"+str(i),"/finance/expenses",title=title,amount=str(amount),currency="INR",
                 category_id=refs["expenses"][i%len(refs["expenses"])]["id"],occurred_on=day(-min(i*2,today.day-1)))
        item("budget","/finance/budgets",title="Monthly essentials",currency="INR",amount="18000",
             starts_on=today.replace(day=1).isoformat(),ends_on=today.replace(day=monthrange(today.year,today.month)[1]).isoformat())
        for i,title in enumerate(("Electricity","Home broadband")):
            item("bill"+str(i),"/finance/bills",title=title,currency="INR",amount=("1840","799")[i],
                 due_on=day(2+i*3),cadence="monthly",category_id=refs["bills"][i%len(refs["bills"])]["id"])
        item("subscription","/finance/subscriptions",title="Studio Music",currency="INR",amount="149",
             starts_on=day(-60),next_on=day(7),cadence="monthly")
        item("insurance","/finance/insurance",title="Family protection",provider="Rose Assurance",
             policyholder="Mira Example",reference="DEMO-7845",type_id=refs["insurance"][0]["id"],
             premium="8400",currency="INR",starts_on=day(-180),expires_on=day(185))
        cat=call("category","/assets/categories",{"label":"Personal technology"})
        for i,(name,price) in enumerate([("Ultralight laptop","68500"),("Studio headphones","4900")]):
            asset=item("asset"+str(i),"/assets",name=name,serial="DEMO-LV-"+str(1806+i),currency="INR",
                       purchased_on=day(-92),purchase_price=price,custom_category_id=cat["id"])
            call("warranty"+str(i),"/assets/"+asset["id"]+"/warranties",
                 {"kind":"extended","provider":"Orchid Care","starts_on":day(-92),"duration_months":24,"start_confirmed":True})
        group=call("group","/family/groups",{"name":"Mira's household"})
        for i,name in enumerate(("Arjun Example","Leela Example")):
            call("profile"+str(i),"/family/groups/"+group["id"]+"/profiles",{"display_name":name})
        for i,title in enumerate(("Pay electricity bill","Laptop service visit","Review insurance cover")):
            item("reminder"+str(i),"/reminders",title=title,day=day(1+i*3),clock="10:30",timezone="Asia/Kolkata",channels=["in_app"])
        for filename,title in [("laptop.pdf","Orchid laptop invoice"),("warranty.png","Orchid extended warranty"),
                               ("headphones.pdf","Studio headphones invoice")]:
            file=call(filename,"/vault/uploads",files={"file":(filename,samples()[filename],"application/octet-stream"),
                         "metadata":(None,json.dumps({"title":title,"upload_id":str(uuid4())}))})
            if filename.endswith(".pdf"):
                call("extract"+filename,"/vault/ocr/jobs",{"version_id":file["version_id"]})
        # Seed runs before the regular worker starts. The job must complete while its
        # submitting session is still active, including when setup resumes after interruption.
        from app.workers.ocr import build
        jobs = build(cfg)
        try:
            for name in ("laptop.pdf", "headphones.pdf"):
                job = state["extract"+name]["id"]
                path = "/vault/ocr/jobs/" + job
                row = call("read extraction", path, cache=False)
                if row["status"] in ("failed", "retry"):
                    call("retry extraction", path+"/retry", {}, cache=False)
                for _ in range(4):
                    row = call("check extraction", path, cache=False)
                    if row["status"] in ("completed", "awaiting_review"):
                        break
                    if row["status"] == "failed" and row.get("error") == "ocr_session_unavailable":
                        call("renew extraction", path+"/retry", {}, cache=False)
                    jobs.tick()
                else:
                    raise RuntimeError("Sample PDF text unavailable")
        finally:
            jobs.engine.dispose()
        call("logout","/auth/logout",{},cache=False)
        save("complete",True)


if __name__=="__main__":
    try:
        seed()
    except Exception as exc:
        import traceback
        print("Demo stage",stage,type(exc).__name__,traceback.extract_tb(exc.__traceback__)[-1].lineno)
        sys.exit(1)
