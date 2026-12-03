import uuid
from datetime import date, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.middleware.tenant import TenantContext, require_permission
from app.models.ecosystem import Medicine, MedicineBatch
from app.models.finance_ai import Notification
from app.services.audit import record_audit_log

router = APIRouter(prefix="/automation", tags=["Workflow Automation & Notifications (Phase 7)"])


class NotificationDispatchRequest(BaseModel):
    user_id: Optional[uuid.UUID] = None
    channel: str = Field(default="whatsapp", pattern="^(in_app|whatsapp|sms|email|fcm)$")
    title: str = Field(min_length=3, max_length=200)
    safe_preview: str = Field(min_length=3, max_length=300)
    consent_verified: bool = True


@router.get("/notifications")
def list_notifications(
    ctx: TenantContext = Depends(require_permission("organizations:read")),
    db: Session = Depends(get_db),
):
    return db.scalars(
        select(Notification)
        .where(Notification.organization_id == ctx.organization_id)
        .order_by(Notification.created_at.desc())
        .limit(50)
    ).all()


@router.post("/notifications")
def send_notification_safe(
    payload: NotificationDispatchRequest,
    ctx: TenantContext = Depends(require_permission("organizations:read")),
    db: Session = Depends(get_db),
):
    if not payload.consent_verified:
        raise HTTPException(status_code=400, detail="Patient/user communication consent is required before dispatch.")
    notif = Notification(
        organization_id=ctx.organization_id,
        user_id=payload.user_id,
        channel=payload.channel,
        title=payload.title,
        safe_preview=payload.safe_preview,
        consent_verified=True,
        status="queued_sandbox" if payload.channel != "in_app" else "delivered",
    )
    db.add(notif)
    db.commit()
    db.refresh(notif)
    return notif


@router.post("/jobs/inventory-expiry-scan")
def run_inventory_expiry_scan(
    ctx: TenantContext = Depends(require_permission("pharmacy:read")),
    db: Session = Depends(get_db),
):
    cutoff = date.today() + timedelta(days=60)
    batches = db.scalars(
        select(MedicineBatch).where(
            MedicineBatch.organization_id == ctx.organization_id,
            MedicineBatch.expiry_date <= cutoff,
            MedicineBatch.quantity_available > 0,
        )
    ).all()
    meds = db.scalars(select(Medicine).where(Medicine.organization_id == ctx.organization_id)).all()
    med_map = {m.id: m for m in meds}

    alerts = [
        {
            "batch_number": b.batch_number,
            "medicine": med_map[b.medicine_id].name if b.medicine_id in med_map else "Unknown",
            "expiry_date": str(b.expiry_date),
            "quantity_available": b.quantity_available,
        }
        for b in batches
    ]
    record_audit_log(
        db,
        organization_id=ctx.organization_id,
        actor_user_id=ctx.user.id,
        actor_role=ctx.role_key,
        action="automation.inventory_expiry_scan",
        resource_type="medicine_batch",
        details={"alerts_found": len(alerts)},
    )
    db.commit()
    return {"scan_cutoff": str(cutoff), "alerts_count": len(alerts), "alerts": alerts}
