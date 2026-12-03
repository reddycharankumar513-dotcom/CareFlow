import uuid
from datetime import date
from decimal import Decimal
from typing import Literal

from ai_engine.graphs.operations_graph import ROLE_CARDS, build_operations_graph
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.middleware.tenant import TenantContext, get_tenant_context, require_permission
from app.models.ecosystem import InventoryTransaction, Medicine, MedicineBatch
from app.models.finance_ai import AIAgentLog, AIWorkflow, Notification
from app.models.hospital import Appointment, Doctor, Patient, QueueEntry
from app.models.operations import OperationsNotice, ReorderRequest
from app.schemas.erp import AppointmentCreate
from app.services.audit import record_audit_log
from app.services.operations import (
    appointments_query,
    book_slot,
    check,
    doctor_slots,
    draft_reorder,
    inventory_rows,
    local_today,
    lock_pharmacy,
    patients_query,
    scan_inventory,
    upsert_notice,
)

router = APIRouter(prefix="/operations", tags=["Connected Appointments, Stock & Agents"])


@router.get("/access")
def access(ctx: TenantContext = Depends(get_tenant_context)):
    return {
        "permissions": {
            p: ctx.can(p)
            for p in [
                "organizations:read",
                "patients:create",
                "wards:read",
                "icu_records:read",
                "emergencies:read",
                "diagnostics:read",
                "billing:read",
                "approvals:read",
                "approvals:approve",
                "ai_workflows:read",
                "ai_workflows:create",
                "appointments:read",
                "appointments:create",
                "appointments:update",
                "patients:read",
                "pharmacy:read",
                "pharmacy:create",
                "pharmacy:update",
                "pharmacy:approve",
                "procurement:create",
                "procurement:read",
                "procurement:approve",
            ]
        },
        "user_id": str(ctx.user.id),
    }


@router.get("/patients")
def patients(ctx: TenantContext = Depends(require_permission("patients:read")), db: Session = Depends(get_db)):
    return [{"id": str(p.id), "name": p.full_name, "mrn": p.mrn} for p in db.scalars(patients_query(ctx)).all()]


@router.get("/doctors")
def doctors(
    q: str = "",
    max_fee: int = 100000,
    ctx: TenantContext = Depends(require_permission("appointments:read")),
    db: Session = Depends(get_db),
):
    rows = db.scalars(
        select(Doctor)
        .where(
            Doctor.organization_id == ctx.organization_id,
            Doctor.status == "active",
            Doctor.consultation_fee_inr <= max_fee,
        )
        .order_by(Doctor.full_name)
    ).all()
    return [d for d in rows if q.lower() in f"{d.full_name} {d.specialization}".lower()]


@router.get("/doctors/{doctor_id}/slots")
def slots(
    doctor_id: uuid.UUID,
    day: date,
    ctx: TenantContext = Depends(require_permission("appointments:read")),
    db: Session = Depends(get_db),
):
    return doctor_slots(db, ctx, doctor_id, day)


@router.get("/appointments")
def appointments(ctx: TenantContext = Depends(require_permission("appointments:read")), db: Session = Depends(get_db)):
    rows = db.scalars(appointments_query(ctx).order_by(Appointment.slot_start.desc()).limit(200)).all()
    names = {p.id: p.full_name for p in db.scalars(patients_query(ctx)).all()}
    docs = {
        d.id: d.full_name for d in db.scalars(select(Doctor).where(Doctor.organization_id == ctx.organization_id)).all()
    }
    return [
        {
            "id": str(a.id),
            "patient_id": str(a.patient_id),
            "patient": names.get(a.patient_id, "Patient"),
            "doctor_id": str(a.doctor_id),
            "doctor": docs.get(a.doctor_id, "Doctor"),
            "slot_start": a.slot_start,
            "slot_end": a.slot_end,
            "status": a.status,
            "appointment_type": a.appointment_type,
            "reason": a.reason,
        }
        for a in rows
    ]


@router.post("/appointments", status_code=201)
def create_appointment(
    payload: AppointmentCreate,
    ctx: TenantContext = Depends(require_permission("appointments:create")),
    db: Session = Depends(get_db),
):
    if ctx.role_key == "patient" and payload.priority != 0:
        raise HTTPException(403, "Only staff can override priority")
    row = book_slot(db, ctx, payload, require_available=True)
    db.commit()
    return {"id": str(row.id), "status": row.status}


@router.patch("/appointments/{appointment_id}")
def reschedule(
    appointment_id: uuid.UUID,
    payload: AppointmentCreate,
    ctx: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    row = db.scalar(appointments_query(ctx).where(Appointment.id == appointment_id))
    if not row:
        raise HTTPException(404, "Appointment not found")
    if row.status != "confirmed" or payload.doctor_id != row.doctor_id or payload.patient_id != row.patient_id:
        raise HTTPException(409, "Only confirmed appointments can be rescheduled, with the same patient and doctor")
    row = book_slot(db, ctx, payload, existing=row, require_available=True)
    db.commit()
    return {"id": str(row.id), "status": row.status}


@router.post("/appointments/{appointment_id}/cancel")
def cancel(appointment_id: uuid.UUID, ctx: TenantContext = Depends(get_tenant_context), db: Session = Depends(get_db)):
    if not ctx.can("appointments:update") and ctx.role_key != "patient":
        raise HTTPException(403, "Appointment cancellation permission required")
    row = db.scalar(appointments_query(ctx).where(Appointment.id == appointment_id))
    if not row:
        raise HTTPException(404, "Appointment not found")
    if row.status == "cancelled":
        return {"id": str(row.id), "status": row.status}
    if row.status != "confirmed":
        raise HTTPException(409, "Only confirmed appointments can be cancelled")
    db.execute(update(Doctor).where(Doctor.id == row.doctor_id).values(full_name=Doctor.full_name))
    row.status = "cancelled"
    for entry in db.scalars(
        select(QueueEntry).where(QueueEntry.organization_id == ctx.organization_id, QueueEntry.appointment_id == row.id)
    ).all():
        entry.status = "cancelled"
    patient = db.get(Patient, row.patient_id)
    upsert_notice(
        db,
        ctx,
        f"appointment:{row.id}:cancelled",
        "appointments",
        "appointment",
        "Appointment cancelled",
        "The appointment and queue token have been cancelled.",
        "/appointments",
        patient.user_id or ctx.user.id,
    )
    record_audit_log(
        db,
        organization_id=ctx.organization_id,
        actor_user_id=ctx.user.id,
        actor_role=ctx.role_key,
        action="appointment.cancelled",
        resource_type="appointment",
        resource_id=str(row.id),
    )
    db.commit()
    return {"id": str(row.id), "status": row.status}


@router.get("/inventory")
def inventory(ctx: TenantContext = Depends(require_permission("pharmacy:read")), db: Session = Depends(get_db)):
    return inventory_rows(db, ctx)


class NewMedicine(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    generic_name: str = Field(default="", max_length=200)
    sku: str = Field(min_length=2, max_length=80)
    barcode: str = Field(default="", max_length=120)
    reorder_level: int = Field(default=20, ge=0, le=100000)
    requires_prescription: bool = True


@router.post("/medicines", status_code=201)
def new_medicine(
    payload: NewMedicine,
    ctx: TenantContext = Depends(require_permission("pharmacy:update")),
    db: Session = Depends(get_db),
):
    if db.scalar(select(Medicine).where(Medicine.organization_id == ctx.organization_id, Medicine.sku == payload.sku)):
        raise HTTPException(409, "SKU already exists")
    row = Medicine(organization_id=ctx.organization_id, **payload.model_dump())
    db.add(row)
    db.flush()
    scan_inventory(db, ctx)
    db.commit()
    db.refresh(row)
    return row


class Threshold(BaseModel):
    reorder_level: int = Field(ge=0, le=100000)


@router.patch("/medicines/{medicine_id}/threshold")
def threshold(
    medicine_id: uuid.UUID,
    payload: Threshold,
    ctx: TenantContext = Depends(require_permission("pharmacy:update")),
    db: Session = Depends(get_db),
):
    med = db.scalar(select(Medicine).where(Medicine.organization_id == ctx.organization_id, Medicine.id == medicine_id))
    if not med:
        raise HTTPException(404, "Medicine not found")
    med.reorder_level = payload.reorder_level
    db.flush()
    scan_inventory(db, ctx)
    db.commit()
    return {"reorder_level": med.reorder_level}


class Receipt(BaseModel):
    pharmacy_id: uuid.UUID
    medicine_id: uuid.UUID
    batch_number: str = Field(min_length=1, max_length=80)
    expiry_date: date
    quantity: int = Field(gt=0, le=1000000)
    unit_mrp_inr: Decimal = Field(ge=0, max_digits=10, decimal_places=2)
    request_id: uuid.UUID


@router.post("/stock/receive", status_code=201)
def receive(
    payload: Receipt, ctx: TenantContext = Depends(require_permission("pharmacy:update")), db: Session = Depends(get_db)
):
    lock_pharmacy(db, ctx, payload.pharmacy_id)
    previous = db.scalar(
        select(InventoryTransaction).where(
            InventoryTransaction.organization_id == ctx.organization_id,
            InventoryTransaction.reference_id == str(payload.request_id),
        )
    )
    if previous:
        original = db.get(MedicineBatch, previous.batch_id)
        if (
            previous.transaction_type != "receive"
            or previous.pharmacy_id != payload.pharmacy_id
            or previous.quantity_delta != payload.quantity
            or original.medicine_id != payload.medicine_id
            or original.batch_number != payload.batch_number
            or original.expiry_date != payload.expiry_date
            or original.unit_mrp_inr != payload.unit_mrp_inr
        ):
            raise HTTPException(409, "Request ID was already used with different receipt details")
        return {"transaction_id": str(previous.id), "replayed": True}
    if payload.expiry_date < local_today():
        raise HTTPException(422, "Cannot receive expired stock")
    if not db.scalar(
        select(Medicine.id).where(Medicine.organization_id == ctx.organization_id, Medicine.id == payload.medicine_id)
    ):
        raise HTTPException(404, "Medicine not found")
    batch = db.scalar(
        select(MedicineBatch).where(
            MedicineBatch.organization_id == ctx.organization_id,
            MedicineBatch.pharmacy_id == payload.pharmacy_id,
            MedicineBatch.medicine_id == payload.medicine_id,
            MedicineBatch.batch_number == payload.batch_number,
        )
    )
    if batch:
        if batch.expiry_date != payload.expiry_date or batch.unit_mrp_inr != payload.unit_mrp_inr:
            raise HTTPException(409, "Existing batch expiry and MRP must match")
        batch.quantity_available += payload.quantity
    else:
        batch = MedicineBatch(
            organization_id=ctx.organization_id,
            pharmacy_id=payload.pharmacy_id,
            medicine_id=payload.medicine_id,
            batch_number=payload.batch_number,
            expiry_date=payload.expiry_date,
            quantity_available=payload.quantity,
            unit_mrp_inr=payload.unit_mrp_inr,
        )
        db.add(batch)
        db.flush()
    txn = InventoryTransaction(
        organization_id=ctx.organization_id,
        pharmacy_id=payload.pharmacy_id,
        batch_id=batch.id,
        quantity_delta=payload.quantity,
        transaction_type="receive",
        reference_id=str(payload.request_id),
        actor_user_id=ctx.user.id,
    )
    db.add(txn)
    db.flush()
    scan_inventory(db, ctx)
    record_audit_log(
        db,
        organization_id=ctx.organization_id,
        actor_user_id=ctx.user.id,
        actor_role=ctx.role_key,
        action="stock.received",
        resource_type="medicine_batch",
        resource_id=str(batch.id),
    )
    db.commit()
    return {"transaction_id": str(txn.id), "batch_id": str(batch.id), "replayed": False}


class Count(BaseModel):
    quantity: int = Field(ge=0, le=1000000)
    expected_quantity: int = Field(ge=0)
    reason: str = Field(min_length=5, max_length=300)
    request_id: uuid.UUID


@router.post("/stock/{batch_id}/count")
def physical_count(
    batch_id: uuid.UUID,
    payload: Count,
    ctx: TenantContext = Depends(require_permission("pharmacy:update")),
    db: Session = Depends(get_db),
):
    batch = db.scalar(
        select(MedicineBatch).where(MedicineBatch.id == batch_id, MedicineBatch.organization_id == ctx.organization_id)
    )
    if not batch:
        raise HTTPException(404, "Batch not found")
    lock_pharmacy(db, ctx, batch.pharmacy_id)
    previous = db.scalar(
        select(InventoryTransaction).where(
            InventoryTransaction.organization_id == ctx.organization_id,
            InventoryTransaction.reference_id == str(payload.request_id),
        )
    )
    if previous:
        if (
            previous.batch_id != batch.id
            or previous.transaction_type != "physical_count"
            or previous.quantity_delta != payload.quantity - payload.expected_quantity
        ):
            raise HTTPException(409, "Request ID was already used with a different stock adjustment")
        return {"transaction_id": str(previous.id), "replayed": True}
    updated = db.execute(
        update(MedicineBatch)
        .where(
            MedicineBatch.id == batch.id,
            MedicineBatch.organization_id == ctx.organization_id,
            MedicineBatch.quantity_available == payload.expected_quantity,
        )
        .values(quantity_available=payload.quantity)
        .execution_options(synchronize_session=False)
    )
    if updated.rowcount != 1:
        raise HTTPException(409, "Stock changed since loading; refresh before adjusting")
    txn = InventoryTransaction(
        organization_id=ctx.organization_id,
        pharmacy_id=batch.pharmacy_id,
        batch_id=batch.id,
        quantity_delta=payload.quantity - payload.expected_quantity,
        transaction_type="physical_count",
        reference_id=str(payload.request_id),
        actor_user_id=ctx.user.id,
    )
    db.add(txn)
    db.flush()
    db.refresh(batch)
    scan_inventory(db, ctx)
    record_audit_log(
        db,
        organization_id=ctx.organization_id,
        actor_user_id=ctx.user.id,
        actor_role=ctx.role_key,
        action="stock.physical_count",
        resource_type="medicine_batch",
        resource_id=str(batch.id),
        details={"reason": payload.reason},
    )
    db.commit()
    return {"transaction_id": str(txn.id), "replayed": False}


@router.get("/stock/ledger")
def ledger(ctx: TenantContext = Depends(require_permission("pharmacy:update")), db: Session = Depends(get_db)):
    return db.scalars(
        select(InventoryTransaction)
        .where(InventoryTransaction.organization_id == ctx.organization_id)
        .order_by(InventoryTransaction.created_at.desc())
        .limit(200)
    ).all()


@router.post("/stock/scan")
def scan(ctx: TenantContext = Depends(require_permission("pharmacy:update")), db: Session = Depends(get_db)):
    result = scan_inventory(db, ctx)
    db.commit()
    return result


def notice_query(ctx):
    stmt = select(OperationsNotice).where(OperationsNotice.organization_id == ctx.organization_id)
    allowed = []
    if ctx.can("pharmacy:update"):
        allowed.append("pharmacy")
    if ctx.can("procurement:read"):
        allowed.append("procurement")
    from sqlalchemy import and_, or_

    personal = OperationsNotice.user_id == ctx.user.id
    staff = OperationsNotice.audience.in_(allowed)
    appointment = and_(OperationsNotice.audience == "appointments", ctx.can("appointments:update"))
    return stmt.where(or_(personal, staff, appointment))


def legacy_notice_query(ctx):
    from sqlalchemy import or_

    audience = Notification.user_id == ctx.user.id
    if ctx.can("organizations:read"):
        audience = or_(audience, Notification.user_id.is_(None))
    return select(Notification).where(Notification.organization_id == ctx.organization_id, audience)


@router.get("/notices")
def notices(ctx: TenantContext = Depends(get_tenant_context), db: Session = Depends(get_db)):
    rows = db.scalars(notice_query(ctx).order_by(OperationsNotice.updated_at.desc()).limit(100)).all()
    result = [
        {
            "id": str(n.id),
            "kind": n.kind,
            "title": n.title,
            "summary": n.summary,
            "href": n.href,
            "status": n.status,
            "created_at": n.created_at,
            "source": "operations",
        }
        for n in rows
    ]
    legacy = db.scalars(legacy_notice_query(ctx).order_by(Notification.created_at.desc()).limit(50)).all()
    for n in legacy:
        status = (
            "acknowledged"
            if n.status in {"read", "acknowledged"}
            else "unread"
            if n.channel == "in_app" and n.status in {"active", "delivered", "unread"}
            else n.status
        )
        result.append(
            {
                "id": str(n.id),
                "kind": "hospital_notice",
                "title": n.title,
                "summary": n.safe_preview,
                "href": "/appointments"
                if "appointment" in n.title.lower() or "consultation" in n.safe_preview.lower()
                else "/dashboard",
                "status": status,
                "created_at": n.created_at,
                "source": "hospital",
            }
        )
    result.sort(key=lambda row: str(row["created_at"]), reverse=True)
    return result


@router.post("/notices/{notice_id}/acknowledge")
def acknowledge(notice_id: uuid.UUID, ctx: TenantContext = Depends(get_tenant_context), db: Session = Depends(get_db)):
    notice = db.scalar(notice_query(ctx).where(OperationsNotice.id == notice_id))
    if notice:
        if notice.status == "unread":
            notice.status = "acknowledged"
        db.commit()
        return {"status": notice.status}
    legacy = db.scalar(legacy_notice_query(ctx).where(Notification.id == notice_id))
    if not legacy:
        raise HTTPException(404, "Notice not found")
    if legacy.channel != "in_app":
        raise HTTPException(409, "Only in-app notices can be acknowledged; delivery state is preserved")
    legacy.status = "acknowledged"
    db.commit()
    return {"status": legacy.status}


class Reorder(BaseModel):
    pharmacy_id: uuid.UUID
    medicine_id: uuid.UUID
    quantity: int = Field(gt=0, le=1000000)
    notes: str = Field(default="", max_length=500)


@router.post("/reorders", status_code=201)
def reorder(
    payload: Reorder,
    ctx: TenantContext = Depends(require_permission("procurement:create")),
    db: Session = Depends(get_db),
):
    row = draft_reorder(db, ctx, **payload.model_dump())
    db.commit()
    db.refresh(row)
    return row


@router.get("/reorders")
def reorders(ctx: TenantContext = Depends(require_permission("procurement:read")), db: Session = Depends(get_db)):
    return db.scalars(
        select(ReorderRequest)
        .where(ReorderRequest.organization_id == ctx.organization_id)
        .order_by(ReorderRequest.created_at.desc())
        .limit(100)
    ).all()


class Decision(BaseModel):
    decision: Literal["approved", "rejected"]


@router.post("/reorders/{request_id}/review")
def review(
    request_id: uuid.UUID,
    payload: Decision,
    ctx: TenantContext = Depends(require_permission("procurement:approve")),
    db: Session = Depends(get_db),
):
    row = db.scalar(
        select(ReorderRequest).where(
            ReorderRequest.id == request_id, ReorderRequest.organization_id == ctx.organization_id
        )
    )
    if not row:
        raise HTTPException(404, "Request not found")
    if row.requested_by == ctx.user.id:
        raise HTTPException(403, "A different authorized staff member must review this request")
    changed = db.execute(
        update(ReorderRequest)
        .where(ReorderRequest.id == row.id, ReorderRequest.status == "pending_review")
        .values(status=payload.decision, reviewed_by=ctx.user.id)
    )
    if changed.rowcount != 1:
        raise HTTPException(409, "Request has already been reviewed")
    record_audit_log(
        db,
        organization_id=ctx.organization_id,
        actor_user_id=ctx.user.id,
        actor_role=ctx.role_key,
        action="reorder." + payload.decision,
        resource_type="reorder_request",
        resource_id=str(row.id),
    )
    db.commit()
    return {"status": payload.decision, "supplier_order_placed": False}


class AgentRun(BaseModel):
    task: Literal["overview", "find_slots", "scan_inventory", "prepare_reorder"] = "overview"
    doctor_id: uuid.UUID | None = None
    day: date | None = None
    pharmacy_id: uuid.UUID | None = None
    medicine_id: uuid.UUID | None = None


@router.get("/agents")
def agent_cards(ctx: TenantContext = Depends(get_tenant_context)):
    return {"agents": ROLE_CARDS, "mode": "deterministic_tools", "external_model_calls": False}


@router.post("/agents/run")
def run_agents(payload: AgentRun, ctx: TenantContext = Depends(get_tenant_context), db: Session = Depends(get_db)):
    if payload.task == "find_slots":
        check(ctx, "appointments:read")
        if not payload.doctor_id or not payload.day:
            raise HTTPException(422, "Doctor and date are required")
    elif payload.task == "scan_inventory":
        check(ctx, "pharmacy:update")
    elif payload.task == "prepare_reorder":
        check(ctx, "procurement:create")
        check(ctx, "pharmacy:update")
        if not payload.pharmacy_id or not payload.medicine_id:
            raise HTTPException(422, "Select a medicine and pharmacy")
    elif not (ctx.can("appointments:read") or ctx.can("pharmacy:read")):
        raise HTTPException(403, "Operational access required")

    def skip():
        return {"skipped": True, "summary": "Outside this request or permission scope"}

    def appointment(task):
        if not ctx.can("appointments:read") or task not in {"overview", "find_slots"}:
            return skip()
        if task == "find_slots":
            return doctor_slots(db, ctx, payload.doctor_id, payload.day)
        rows = db.scalars(appointments_query(ctx)).all()
        return {"confirmed": sum(a.status == "confirmed" for a in rows), "summary": "Authorized appointments checked"}

    def inventory_agent(task):
        if not ctx.can("pharmacy:read") or task == "find_slots":
            return skip()
        rows = inventory_rows(db, ctx)
        return {
            "low_stock_items": sum(r["stock_status"] != "in_stock" for r in rows),
            "summary": "Usable stock excludes expired batches",
        }

    def notification(task):
        return scan_inventory(db, ctx) if task == "scan_inventory" else skip()

    def procurement(task):
        if task != "prepare_reorder":
            return skip()
        rows = inventory_rows(db, ctx)
        item = next(
            (
                r
                for r in rows
                if r["medicine_id"] == str(payload.medicine_id) and r["pharmacy_id"] == str(payload.pharmacy_id)
            ),
            None,
        )
        if not item:
            raise HTTPException(404, "Stock item not found")
        if item["suggested_reorder"] <= 0:
            raise HTTPException(409, "Stock is above the suggested replenishment target")
        row = draft_reorder(
            db,
            ctx,
            payload.pharmacy_id,
            payload.medicine_id,
            item["suggested_reorder"],
            "Prepared by procurement agent; requires staff review",
        )
        return {
            "request_id": str(row.id),
            "quantity": row.quantity,
            "status": row.status,
            "summary": "Review request prepared; no supplier order placed",
        }

    result = build_operations_graph(
        {
            "appointment": appointment,
            "inventory": inventory_agent,
            "notification": notification,
            "procurement": procurement,
        }
    ).invoke({"task": payload.task})
    workflow = AIWorkflow(
        organization_id=ctx.organization_id,
        initiated_by_user_id=ctx.user.id,
        thread_id=f"ops-{uuid.uuid4()}",
        intent="operations_" + payload.task,
        status="completed",
        checkpoint_state=result,
    )
    db.add(workflow)
    db.flush()
    for step in result["trace"]:
        db.add(
            AIAgentLog(
                organization_id=ctx.organization_id,
                workflow_id=workflow.id,
                agent_name=step["agent"],
                provider="deterministic_tools",
                action_summary=step["detail"],
                tokens_used=0,
            )
        )
    db.commit()
    return {"workflow_id": str(workflow.id), "provider": "deterministic_tools", **result}


@router.get("/stock/{batch_id}/label")
def batch_label(
    batch_id: uuid.UUID,
    ctx: TenantContext = Depends(require_permission("pharmacy:read")),
    db: Session = Depends(get_db),
):
    import base64
    import io

    import qrcode

    batch = db.scalar(
        select(MedicineBatch).where(MedicineBatch.id == batch_id, MedicineBatch.organization_id == ctx.organization_id)
    )
    if not batch:
        raise HTTPException(404, "Batch not found")
    buffer = io.BytesIO()
    qrcode.make(f"careflow:batch:{ctx.organization_id}:{batch.id}").save(buffer, format="PNG")
    return {"qr_png_base64": base64.b64encode(buffer.getvalue()).decode()}
