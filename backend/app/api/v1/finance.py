import csv
import hashlib
import hmac
import io
import uuid
from datetime import datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.middleware.tenant import TenantContext, require_permission
from app.models.clinical import EmergencyCase
from app.models.finance_ai import (
    FinancialLedger,
    InsuranceClaim,
    InsurancePolicy,
    Invoice,
    InvoiceItem,
    Payment,
    Payroll,
)
from app.models.hospital import Admission, Appointment, Bed, Employee, Patient
from app.models.tenant import ApprovalRequest
from app.services.audit import record_audit_log

router = APIRouter(prefix="/finance", tags=["Billing, Razorpay, Insurance, HR & Analytics (Phase 5)"])


class InvoiceLineInput(BaseModel):
    description: str
    category: str = "consultation"
    quantity: int = Field(gt=0, default=1)
    unit_price_inr: float = Field(ge=0)
    tax_rate_percent: float = Field(ge=0, le=28, default=0.0)


class InvoiceCreateRequest(BaseModel):
    patient_id: Optional[uuid.UUID] = None
    invoice_type: str = "opd"
    discount_inr: float = Field(ge=0, default=0.0)
    items: List[InvoiceLineInput] = Field(min_length=1)


class PaymentRecordRequest(BaseModel):
    invoice_id: uuid.UUID
    amount_inr: float = Field(gt=0)
    payment_method: str = "upi"
    idempotency_key: str = Field(min_length=4, max_length=120)
    gateway_payment_id: Optional[str] = None


class InsuranceClaimCreate(BaseModel):
    policy_id: uuid.UUID
    invoice_id: Optional[uuid.UUID] = None
    claim_amount_inr: float = Field(gt=0)
    attached_documents: List[str] = Field(default_factory=list)


# --- Deterministic Multi-Tax Billing & Ledger ---


@router.get("/invoices")
def list_invoices(
    ctx: TenantContext = Depends(require_permission("billing:read")),
    db: Session = Depends(get_db),
):
    return db.scalars(
        select(Invoice).where(Invoice.organization_id == ctx.organization_id).order_by(Invoice.created_at.desc())
    ).all()


@router.post("/invoices", status_code=status.HTTP_201_CREATED)
def create_invoice(
    payload: InvoiceCreateRequest,
    ctx: TenantContext = Depends(require_permission("billing:create")),
    db: Session = Depends(get_db),
):
    subtotal = 0.0
    tax_total = 0.0
    computed_items = []
    for item in payload.items:
        base = round(item.unit_price_inr * item.quantity, 2)
        tax = round(base * (item.tax_rate_percent / 100.0), 2)
        line_total = round(base + tax, 2)
        subtotal += base
        tax_total += tax
        computed_items.append((item, line_total))

    gross = round(subtotal + tax_total, 2)
    applied_discount = payload.discount_inr
    approval_required = False
    if gross > 0 and (payload.discount_inr / gross) > 0.10 and not ctx.can("billing:approve"):
        applied_discount = 0.0
        approval_required = True

    final_total = max(0.0, round(gross - applied_discount, 2))
    inv_num = f"INV-{ctx.organization.slug[:4].upper()}-{datetime.now(timezone.utc).strftime('%y%m')}-{uuid.uuid4().hex[:5].upper()}"

    inv = Invoice(
        organization_id=ctx.organization_id,
        patient_id=payload.patient_id,
        invoice_number=inv_num,
        invoice_type=payload.invoice_type,
        subtotal_inr=round(subtotal, 2),
        tax_inr=round(tax_total, 2),
        discount_inr=round(applied_discount, 2),
        total_inr=final_total,
        paid_inr=0.0,
        status="pending_discount_approval" if approval_required else "unpaid",
    )
    db.add(inv)
    db.flush()

    for item, line_total in computed_items:
        db.add(
            InvoiceItem(
                organization_id=ctx.organization_id,
                invoice_id=inv.id,
                description=item.description,
                category=item.category,
                quantity=item.quantity,
                unit_price_inr=item.unit_price_inr,
                tax_rate_percent=item.tax_rate_percent,
                line_total_inr=line_total,
            )
        )

    db.add(
        FinancialLedger(
            organization_id=ctx.organization_id,
            invoice_id=inv.id,
            entry_type="credit",
            account_head=f"{payload.invoice_type.upper()} Revenue Receivable",
            amount_inr=final_total,
            reference=inv_num,
        )
    )

    if approval_required:
        db.add(
            ApprovalRequest(
                organization_id=ctx.organization_id,
                request_type="billing_discount_gt_10pct",
                target_resource="invoice",
                target_id=str(inv.id),
                requested_by_user_id=ctx.user.id,
                required_role_key="accountant",
                payload={"requested_discount_inr": payload.discount_inr, "invoice_number": inv_num},
                reason="Discount exceeds 10% threshold and requires finance approval.",
            )
        )

    record_audit_log(
        db,
        organization_id=ctx.organization_id,
        actor_user_id=ctx.user.id,
        actor_role=ctx.role_key,
        action="invoice.created",
        resource_type="invoice",
        resource_id=str(inv.id),
        details={"invoice_number": inv_num, "total_inr": final_total},
    )
    db.commit()
    db.refresh(inv)
    return inv


@router.post("/payments", status_code=status.HTTP_201_CREATED)
def record_payment_idempotent(
    payload: PaymentRecordRequest,
    ctx: TenantContext = Depends(require_permission("billing:create")),
    db: Session = Depends(get_db),
):
    existing = db.scalar(
        select(Payment).where(
            Payment.organization_id == ctx.organization_id,
            Payment.idempotency_key == payload.idempotency_key,
        )
    )
    if existing:
        return {"idempotent_replay": True, "payment": existing}

    inv = db.scalar(
        select(Invoice).where(Invoice.id == payload.invoice_id, Invoice.organization_id == ctx.organization_id)
    )
    if not inv:
        raise HTTPException(status_code=404, detail="Invoice not found")

    pay = Payment(
        organization_id=ctx.organization_id,
        invoice_id=inv.id,
        amount_inr=payload.amount_inr,
        payment_method=payload.payment_method,
        gateway_payment_id=payload.gateway_payment_id,
        idempotency_key=payload.idempotency_key,
        status="captured",
    )
    db.add(pay)
    inv.paid_inr = round(float(inv.paid_inr) + payload.amount_inr, 2)
    inv.status = "paid" if float(inv.paid_inr) >= float(inv.total_inr) else "partially_paid"

    db.add(
        FinancialLedger(
            organization_id=ctx.organization_id,
            invoice_id=inv.id,
            entry_type="credit",
            account_head=f"Collection ({payload.payment_method})",
            amount_inr=payload.amount_inr,
            reference=payload.idempotency_key,
        )
    )
    db.commit()
    db.refresh(pay)
    return {"idempotent_replay": False, "payment": pay, "invoice_status": inv.status}


@router.post("/razorpay/webhook")
async def razorpay_webhook(
    request: Request,
    x_razorpay_signature: Optional[str] = Header(default=None, alias="X-Razorpay-Signature"),
    db: Session = Depends(get_db),
):
    """Verifies Razorpay HMAC-SHA256 webhook signature and applies idempotent payment capture."""
    settings = get_settings()
    if not settings.RAZORPAY_WEBHOOK_SECRET:
        raise HTTPException(
            status_code=501,
            detail="RAZORPAY_WEBHOOK_SECRET not configured (use sandbox payment endpoint in dev).",
        )
    raw_body = await request.body()
    expected_sig = hmac.new(
        settings.RAZORPAY_WEBHOOK_SECRET.encode("utf-8"),
        raw_body,
        hashlib.sha256,
    ).hexdigest()
    if not x_razorpay_signature or not hmac.compare_digest(expected_sig, x_razorpay_signature):
        raise HTTPException(status_code=401, detail="Invalid Razorpay webhook signature")

    body = await request.json()
    entity = body.get("payload", {}).get("payment", {}).get("entity", {})
    notes = entity.get("notes", {})
    invoice_id_str = notes.get("invoice_id")
    pay_id = entity.get("id")
    if not invoice_id_str or not pay_id:
        return {"status": "ignored_missing_invoice_note"}

    inv = db.get(Invoice, uuid.UUID(invoice_id_str))
    if not inv:
        raise HTTPException(status_code=404, detail="Referenced invoice not found")

    existing = db.scalar(
        select(Payment).where(Payment.organization_id == inv.organization_id, Payment.idempotency_key == pay_id)
    )
    if existing:
        return {"status": "duplicate_ignored", "payment_id": str(existing.id)}

    amount_inr = round(float(entity.get("amount", 0)) / 100.0, 2)
    pay = Payment(
        organization_id=inv.organization_id,
        invoice_id=inv.id,
        amount_inr=amount_inr,
        payment_method="razorpay",
        gateway_payment_id=pay_id,
        idempotency_key=pay_id,
        status="captured",
    )
    db.add(pay)
    inv.paid_inr = round(float(inv.paid_inr) + amount_inr, 2)
    inv.status = "paid" if float(inv.paid_inr) >= float(inv.total_inr) else "partially_paid"
    db.commit()
    return {"status": "captured", "payment_id": str(pay.id)}


@router.get("/ledger")
def get_financial_ledger(
    ctx: TenantContext = Depends(require_permission("ledger:read")),
    db: Session = Depends(get_db),
):
    return db.scalars(
        select(FinancialLedger)
        .where(FinancialLedger.organization_id == ctx.organization_id)
        .order_by(FinancialLedger.created_at.desc())
        .limit(100)
    ).all()


# --- Insurance ---


@router.get("/insurance/claims")
def list_insurance_claims(
    ctx: TenantContext = Depends(require_permission("insurance:read")),
    db: Session = Depends(get_db),
):
    policies = db.scalars(select(InsurancePolicy).where(InsurancePolicy.organization_id == ctx.organization_id)).all()
    claims = db.scalars(select(InsuranceClaim).where(InsuranceClaim.organization_id == ctx.organization_id)).all()
    return {"policies": policies, "claims": claims}


@router.post("/insurance/claims", status_code=status.HTTP_201_CREATED)
def submit_insurance_claim(
    payload: InsuranceClaimCreate,
    ctx: TenantContext = Depends(require_permission("insurance:create")),
    db: Session = Depends(get_db),
):
    required_docs = {"discharge_summary", "final_invoice", "id_proof"}
    missing = sorted(required_docs - set(payload.attached_documents))
    claim = InsuranceClaim(
        organization_id=ctx.organization_id,
        policy_id=payload.policy_id,
        invoice_id=payload.invoice_id,
        claim_amount_inr=payload.claim_amount_inr,
        missing_documents=missing,
        status="pending_documents" if missing else "pending_approval",
    )
    db.add(claim)
    db.commit()
    db.refresh(claim)
    return claim


# --- HR & Payroll ---


@router.get("/hr/employees")
def list_employees(
    ctx: TenantContext = Depends(require_permission("hr:read")),
    db: Session = Depends(get_db),
):
    employees = db.scalars(select(Employee).where(Employee.organization_id == ctx.organization_id)).all()
    payrolls = db.scalars(select(Payroll).where(Payroll.organization_id == ctx.organization_id)).all()
    return {"employees": employees, "payrolls": payrolls}


@router.post("/hr/payroll/run")
def run_monthly_payroll(
    pay_month: str,
    ctx: TenantContext = Depends(require_permission("payroll:approve")),
    db: Session = Depends(get_db),
):
    employees = db.scalars(select(Employee).where(Employee.organization_id == ctx.organization_id)).all()
    created = []
    for emp in employees:
        gross = float(emp.base_salary_inr)
        net = round(gross * 0.90, 2)  # Deterministic 10% statutory deduction placeholder
        pr = Payroll(
            organization_id=ctx.organization_id,
            employee_id=emp.id,
            pay_month=pay_month,
            gross_inr=gross,
            net_inr=net,
            status="processed",
        )
        db.add(pr)
        created.append(pr)
    db.commit()
    return {"pay_month": pay_month, "processed_count": len(created)}


# --- Hospital Analytics & Export ---


@router.get("/analytics/dashboard")
def hospital_analytics_dashboard(
    ctx: TenantContext = Depends(require_permission("organizations:read")),
    db: Session = Depends(get_db),
):
    org_id = ctx.organization_id
    total_patients = db.scalar(select(func.count(Patient.id)).where(Patient.organization_id == org_id)) or 0
    from datetime import time, timedelta

    from app.services.operations import IST, inventory_alert_count, local_today

    today_start = datetime.combine(local_today(), time.min, IST).astimezone(timezone.utc)
    tomorrow_start = today_start + timedelta(days=1)
    total_appointments = (
        db.scalar(
            select(func.count(Appointment.id)).where(
                Appointment.organization_id == org_id,
                Appointment.slot_start >= today_start,
                Appointment.slot_start < tomorrow_start,
                Appointment.status.notin_(["cancelled", "no_show"]),
            )
        )
        or 0
    )
    active_admissions = (
        db.scalar(
            select(func.count(Admission.id)).where(Admission.organization_id == org_id, Admission.status == "admitted")
        )
        or 0
    )
    total_beds = db.scalar(select(func.count(Bed.id)).where(Bed.organization_id == org_id)) or 0
    available_beds = (
        db.scalar(select(func.count(Bed.id)).where(Bed.organization_id == org_id, Bed.status == "available")) or 0
    )
    icu_total = db.scalar(select(func.count(Bed.id)).where(Bed.organization_id == org_id, Bed.bed_type == "icu")) or 0
    icu_occupied = (
        db.scalar(
            select(func.count(Bed.id)).where(
                Bed.organization_id == org_id, Bed.bed_type == "icu", Bed.status == "occupied"
            )
        )
        or 0
    )
    emergency_cases = (
        db.scalar(
            select(func.count(EmergencyCase.id)).where(
                EmergencyCase.organization_id == org_id, EmergencyCase.status == "active"
            )
        )
        or 0
    )
    total_billed = (
        db.scalar(select(func.coalesce(func.sum(Invoice.total_inr), 0)).where(Invoice.organization_id == org_id)) or 0
    )
    total_collected = (
        db.scalar(select(func.coalesce(func.sum(Invoice.paid_inr), 0)).where(Invoice.organization_id == org_id)) or 0
    )
    low_batches = inventory_alert_count(db, org_id)

    return {
        "organization_name": ctx.organization.name,
        "kpis": {
            "total_patients": total_patients,
            "todays_appointments": total_appointments,
            "current_admissions": active_admissions,
            "available_beds": available_beds,
            "total_beds": total_beds,
            "icu_occupancy_percent": round((icu_occupied / icu_total) * 100, 1) if icu_total else 0.0,
            "emergency_cases": emergency_cases,
            "total_billed_inr": float(total_billed),
            "total_collected_inr": float(total_collected),
            "pending_bills_inr": round(float(total_billed) - float(total_collected), 2),
            "inventory_alerts": low_batches,
        },
    }


@router.get("/analytics/export/csv")
def export_invoices_csv(
    ctx: TenantContext = Depends(require_permission("billing:export")),
    db: Session = Depends(get_db),
):
    invoices = db.scalars(select(Invoice).where(Invoice.organization_id == ctx.organization_id)).all()
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        ["invoice_number", "invoice_type", "subtotal_inr", "tax_inr", "discount_inr", "total_inr", "paid_inr", "status"]
    )
    for inv in invoices:
        writer.writerow(
            [
                inv.invoice_number,
                inv.invoice_type,
                inv.subtotal_inr,
                inv.tax_inr,
                inv.discount_inr,
                inv.total_inr,
                inv.paid_inr,
                inv.status,
            ]
        )
    return Response(
        content=buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{ctx.organization.slug}-invoices.csv"'},
    )
