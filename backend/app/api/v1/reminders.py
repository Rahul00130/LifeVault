"""Versioned reminder centre and notification controls."""
from datetime import date
from time import monotonic
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy import text

from app.api.v1.auth import csrf_guard, ip, runtime
from app.api.v1.vault import PRIVATE, services
from app.schemas.reminders import Action, Preferences, ReminderInput, RuleOverride
from app.services.auth.store import AuthError
from app.services.reminders.delivery import Delivery
from app.services.reminders.store import now_utc

router=APIRouter(prefix="/api/v1",tags=["Reminders and notifications"],dependencies=[Depends(csrf_guard)])
Offset=Annotated[int,Query(ge=0,le=5000)]


def workspace(request:Request,response:Response,context=Depends(services)):
    response.headers.update(PRIVATE)
    service=Delivery(*context)
    state=request.app.state
    at,available=getattr(state,"reminder_schema_check",(0,False))
    if monotonic()-at>10 or not at:
        with service.db() as db:
            available=db.scalar(text("""
                SELECT count(*)=2 FROM pg_attribute a
                JOIN pg_class c ON c.oid=a.attrelid JOIN pg_namespace n ON n.oid=c.relnamespace
                WHERE n.nspname='lifevault' AND a.attnum>0 AND NOT a.attisdropped
                AND ((c.relname='notifications' AND a.attname='archived_at')
                  OR (c.relname='notification_preferences' AND a.attname='settings_ciphertext'))
            """))
        state.reminder_schema_check=(monotonic(),available)
    if not available:
        raise AuthError(503,"reminder_schema_upgrade_required")
    return service


def change(request:Request,service=Depends(workspace),rt=Depends(runtime)):
    rt.limits.consume("reminder_"+request.scope["route"].name,ip(request),str(service.owner))
    return service


@router.get("/reminders")
def reminders(offset:Offset=0,service=Depends(workspace)):
    return service.personal_list(offset)


@router.get("/reminders/calendar")
def calendar(start:date,end:date,service=Depends(workspace)):
    return service.schedule(start,end)


@router.get("/reminders/statistics")
def stats(service=Depends(workspace)):
    return service.statistics()


@router.get("/reminders/suggestions")
def suggestions(service=Depends(workspace)):
    return service.suggestions()


@router.put("/reminders/rules/{identifier}")
def save_rule(identifier:UUID,data:RuleOverride,service=Depends(change)):
    return service.save_override(identifier,data)


@router.post("/reminders",status_code=201)
def create(data:ReminderInput,service=Depends(change)):
    return service.save(data)


@router.get("/reminders/{identifier}")
def detail(identifier:UUID,service=Depends(workspace)):
    return service.get(identifier)


@router.put("/reminders/{identifier}")
def edit(identifier:UUID,data:ReminderInput,service=Depends(change)):
    return service.save(data,identifier)


@router.post("/reminders/{identifier}/action")
def reminder_action(identifier:UUID,data:Action,service=Depends(change)):
    return service.reminder_action(identifier,data.action)


@router.post("/reminder-occurrences/{identifier}/action")
def occurrence_action(identifier:UUID,data:Action,service=Depends(change)):
    return service.occurrence_action(identifier,data.action,data.until)


@router.get("/notifications")
def notifications(state:Literal["all","read","unread","archived","snoozed"]="all",offset:Offset=0,service=Depends(workspace)):
    return service.notifications(state,offset)


@router.get("/notifications/unread")
def unread(service=Depends(workspace)):
    return service.unread()


@router.post("/notifications/read")
def read_all(service=Depends(change)):
    return service.mark_all_read()


@router.get("/notifications/preferences")
def settings(service=Depends(workspace)):
    return service.get_preferences()


@router.put("/notifications/preferences")
def update_settings(data:Preferences,service=Depends(change)):
    return service.save_preferences(data)


@router.get("/notifications/history")
def history(offset:Offset=0,service=Depends(workspace)):
    return service.delivery_history(offset)


@router.get("/notifications/channels")
def channels(request:Request,rt=Depends(runtime),service=Depends(workspace)):
    settings=request.app.state.settings
    return {"in_app":"available","browser":"requires_open_tab",
            "email":"smtp_configured" if settings.reminder_smtp_enabled and rt.config.smtp_host else
            "local_capture" if rt.config.mail_directory else "unconfigured"}


@router.get("/notifications/operations")
def operations(service=Depends(workspace)):
    with service.db() as db:
        workers = set(db.scalars(text("""
            SELECT objid FROM pg_locks
            WHERE locktype='advisory' AND granted AND classid=202609 AND objsubid=2
              AND database=(SELECT oid FROM pg_database WHERE datname=current_database())
              AND objid IN (9,10)
        """)))
        counts = dict(db.execute(text("""
            SELECT attempt.status, count(*)
            FROM lifevault.notification_delivery_attempts AS attempt
            JOIN lifevault.notifications AS note
              ON note.id=attempt.notification_id AND note.owner_id=attempt.owner_id
            WHERE attempt.owner_id=:owner AND note.notification_type IN ('reminder','reminder_digest')
            GROUP BY attempt.status
        """), {"owner": service.owner}).all())
    return {"schema_ready": True, "scheduler_lock_held": 9 in workers,
            "delivery_lock_held": 10 in workers,
            "pending": sum(counts.get(status,0) for status in ("pending","retry","sending")),
            "failed": counts.get("failed",0)}


@router.post("/notifications/history/{identifier}/retry")
def retry(identifier:UUID,service=Depends(change)):
    return service.retry(identifier)


@router.post("/notifications/browser/claim")
def browser_claim(service=Depends(change)):
    result=service.claim("browser",now_utc())
    if not result:
        return None
    return {"id":result[0]}


@router.post("/notifications/browser/{identifier}/ack")
def browser_ack(identifier:UUID,service=Depends(change)):
    from app.models.reminders import NotificationDeliveryAttempt
    from app.services.auth.store import AuthError
    with service.db() as db:
        matches=service.attempt_query("browser").where(NotificationDeliveryAttempt.id==identifier)
        if db.execute(matches).one_or_none() is None:
            raise AuthError(404,"reminder_record_unavailable")
    return service.finish(identifier,"delivered","browser_accepted")


@router.post("/notifications/{identifier}/action")
def notification_action(identifier:UUID,data:Action,service=Depends(change)):
    return service.notification_action(identifier,data.action,data.until)
