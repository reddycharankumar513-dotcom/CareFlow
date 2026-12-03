import uuid
from datetime import date, datetime, timedelta, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.middleware.tenant import TenantContext, require_permission
from app.models.clinical import Prescription, PrescriptionItem
from app.models.ecosystem import (
    DiagnosticOrder,
    DiagnosticReport,
    DiagnosticSample,
    DiagnosticTest,
    InventoryTransaction,
    Medicine,
    MedicineBatch,
    Pharmacy,
    PharmacyOrder,
    PurchaseOrder,
    Supplier,
)
from app.services.audit import record_audit_log

router = APIRouter(prefix="/ecosystem", tags=["Pharmacy, Diagnostics LIMS & Procurement (Phase 4)"])


class DispenseItem(BaseModel):
    medicine_id: uuid.UUID
    quantity: int = Field(gt=0)
    barcode: Optional[str] = None


class PharmacyDispenseRequest(BaseModel):
    pharmacy_id: uuid.UUID
    patient_id: Optional[uuid.UUID] = None
    prescription_id: Optional[uuid.UUID] = None
    items: List[DispenseItem] = Field(min_length=1)


class DiagnosticOrderCreate(BaseModel):
    laboratory_id: uuid.UUID
    patient_id: uuid.UUID
    test_id: uuid.UUID
    home_collection: bool = False


class DiagnosticReportDraftCreate(BaseModel):
    order_id: uuid.UUID
    findings: dict
    ai_draft_summary: Optional[str] = None


class PurchaseOrderCreate(BaseModel):
    supplier_id: uuid.UUID
    items: list[dict]
    total_inr: float = Field(gt=0)


# --- Pharmacy ERP & FEFO Dispensing ---


@router.get("/pharmacy/inventory")
def get_pharmacy_inventory(
    ctx: TenantContext = Depends(require_permission("pharmacy:read")),
    db: Session = Depends(get_db),
):
    pharmacies = db.scalars(select(Pharmacy).where(Pharmacy.organization_id == ctx.organization_id)).all()
    medicines = db.scalars(select(Medicine).where(Medicine.organization_id == ctx.organization_id)).all()
    batches = db.scalars(
        select(MedicineBatch)
        .where(MedicineBatch.organization_id == ctx.organization_id)
        .order_by(MedicineBatch.expiry_date.asc())
    ).all()

    near_expiry_cutoff = date.today() + timedelta(days=60)
    alerts = [
        {"batch_number": b.batch_number, "expiry_date": str(b.expiry_date), "qty": b.quantity_available}
        for b in batches
        if b.expiry_date <= near_expiry_cutoff and b.quantity_available > 0
    ]
    return {
        "pharmacies": pharmacies,
        "medicines": medicines,
        "batches_fefo_order": batches,
        "expiry_alerts": alerts,
    }


@router.post("/pharmacy/dispense", status_code=status.HTTP_201_CREATED)
def dispense_medicines_fefo(
    payload: PharmacyDispenseRequest,
    ctx: TenantContext = Depends(require_permission("pharmacy:approve")),
    db: Session = Depends(get_db),
):
    """
    Deterministic FEFO (First-Expiry-First-Out) dispensing:
    1. Validates prescription if any medicine requires one.
    2. Selects non-expired batches ordered by earliest expiry_date.
    3. Deducts exact quantities atomically and appends InventoryTransaction ledger rows.
    4. Computes subtotal + per-medicine GST deterministically.
    """
    pharm = db.scalar(
        select(Pharmacy).where(Pharmacy.id == payload.pharmacy_id, Pharmacy.organization_id == ctx.organization_id)
    )
    if not pharm:
        raise HTTPException(status_code=404, detail="Pharmacy not found")

    from app.services.operations import lock_pharmacy, scan_inventory

    lock_pharmacy(db, ctx, pharm.id)

    rx = None
    if payload.prescription_id:
        rx = db.scalar(
            select(Prescription).where(
                Prescription.id == payload.prescription_id, Prescription.organization_id == ctx.organization_id
            )
        )
        if not rx or not rx.clinician_approved:
            raise HTTPException(status_code=400, detail="Prescription must be clinician-approved before dispensing")

    if rx:
        db.execute(update(Prescription).where(Prescription.id == rx.id).values(notes=Prescription.notes))
        if payload.patient_id and payload.patient_id != rx.patient_id:
            raise HTTPException(400, "Prescription does not belong to the selected patient")
        payload.patient_id = rx.patient_id
    if payload.patient_id:
        from app.models.hospital import Patient

        if not db.scalar(
            select(Patient.id).where(Patient.id == payload.patient_id, Patient.organization_id == ctx.organization_id)
        ):
            raise HTTPException(404, "Patient not found")

    today = date.today()
    total_inr = 0.0
    dispensed_summary = []
    low_stock_alerts = []

    for req_item in payload.items:
        med = db.scalar(
            select(Medicine).where(Medicine.id == req_item.medicine_id, Medicine.organization_id == ctx.organization_id)
        )
        if not med:
            raise HTTPException(status_code=404, detail=f"Medicine {req_item.medicine_id} not found")
        if req_item.barcode and med.barcode and req_item.barcode != med.barcode:
            raise HTTPException(status_code=400, detail=f"Barcode mismatch for {med.name}")
        if med.requires_prescription and not payload.prescription_id:
            raise HTTPException(status_code=400, detail=f"{med.name} requires a verified prescription")

        if med.requires_prescription:
            rx_items = db.scalars(
                select(PrescriptionItem).where(
                    PrescriptionItem.organization_id == ctx.organization_id, PrescriptionItem.prescription_id == rx.id
                )
            ).all()
            authorized_quantity = sum(
                i.quantity for i in rx_items if i.medicine_name.strip().casefold() == med.name.strip().casefold()
            )
            previous_orders = db.scalars(
                select(PharmacyOrder).where(
                    PharmacyOrder.organization_id == ctx.organization_id,
                    PharmacyOrder.prescription_id == rx.id,
                    PharmacyOrder.status == "dispensed",
                )
            ).all()
            already_dispensed = sum(
                int(item.get("quantity", 0))
                for order in previous_orders
                for item in order.items
                if item.get("medicine", "").strip().casefold() == med.name.strip().casefold()
            )
            requested_in_this_order = sum(i.quantity for i in payload.items if i.medicine_id == med.id)
            if authorized_quantity <= 0 or already_dispensed + requested_in_this_order > authorized_quantity:
                raise HTTPException(
                    400,
                    "Medicine and remaining quantity must match the clinician-approved prescription; substitutions are blocked",
                )

        batches = db.scalars(
            select(MedicineBatch)
            .where(
                MedicineBatch.organization_id == ctx.organization_id,
                MedicineBatch.pharmacy_id == pharm.id,
                MedicineBatch.medicine_id == med.id,
                MedicineBatch.expiry_date >= today,
                MedicineBatch.quantity_available > 0,
            )
            .order_by(MedicineBatch.expiry_date.asc())
        ).all()

        available_total = sum(b.quantity_available for b in batches)
        if available_total < req_item.quantity:
            raise HTTPException(
                status_code=409,
                detail=f"Insufficient non-expired stock for {med.name}: available={available_total}, requested={req_item.quantity}",
            )

        remaining = req_item.quantity
        for batch in batches:
            if remaining <= 0:
                break
            take = min(batch.quantity_available, remaining)
            batch.quantity_available -= take
            remaining -= take

            base_amt = float(batch.unit_mrp_inr) * take
            gst_amt = round(base_amt * (float(med.gst_rate_percent) / 100.0), 2)
            total_inr += round(base_amt + gst_amt, 2)

            db.add(
                InventoryTransaction(
                    organization_id=ctx.organization_id,
                    pharmacy_id=pharm.id,
                    batch_id=batch.id,
                    transaction_type="dispense",
                    quantity_delta=-take,
                    reference_id=str(payload.prescription_id or "POS"),
                    actor_user_id=ctx.user.id,
                )
            )
            dispensed_summary.append(
                {
                    "medicine": med.name,
                    "batch_number": batch.batch_number,
                    "expiry_date": str(batch.expiry_date),
                    "quantity": take,
                    "gst_rate_percent": float(med.gst_rate_percent),
                    "line_total_inr": round(base_amt + gst_amt, 2),
                }
            )

        post_stock = available_total - req_item.quantity
        if post_stock <= med.reorder_level:
            low_stock_alerts.append(
                {"medicine": med.name, "remaining_qty": post_stock, "reorder_level": med.reorder_level}
            )

    order = PharmacyOrder(
        organization_id=ctx.organization_id,
        pharmacy_id=pharm.id,
        patient_id=payload.patient_id,
        prescription_id=payload.prescription_id,
        order_channel="pos",
        items=dispensed_summary,
        total_inr=round(total_inr, 2),
        status="dispensed",
    )
    db.add(order)
    record_audit_log(
        db,
        organization_id=ctx.organization_id,
        actor_user_id=ctx.user.id,
        actor_role=ctx.role_key,
        action="pharmacy.dispensed_fefo",
        resource_type="pharmacy_order",
        details={"total_inr": round(total_inr, 2), "items_count": len(dispensed_summary)},
    )
    db.flush()
    scan_inventory(db, ctx)
    db.commit()
    db.refresh(order)
    return {"order": order, "low_stock_alerts": low_stock_alerts}


@router.get("/pharmacy/marketplace")
def pharmacy_marketplace_search(
    q: Optional[str] = None,
    ctx: TenantContext = Depends(require_permission("pharmacy:read")),
    db: Session = Depends(get_db),
):
    stmt = select(Medicine).where(Medicine.organization_id == ctx.organization_id)
    if q:
        stmt = stmt.where(Medicine.name.ilike(f"%{q}%"))
    return db.scalars(stmt).all()


# --- Diagnostic LIMS ---


@router.get("/diagnostics/overview")
def diagnostics_overview(
    ctx: TenantContext = Depends(require_permission("diagnostics:read")),
    db: Session = Depends(get_db),
):
    tests = db.scalars(select(DiagnosticTest).where(DiagnosticTest.organization_id == ctx.organization_id)).all()
    orders = db.scalars(select(DiagnosticOrder).where(DiagnosticOrder.organization_id == ctx.organization_id)).all()
    reports = db.scalars(select(DiagnosticReport).where(DiagnosticReport.organization_id == ctx.organization_id)).all()
    return {"tests": tests, "orders": orders, "reports": reports}


@router.post("/diagnostics/orders", status_code=status.HTTP_201_CREATED)
def create_diagnostic_order(
    payload: DiagnosticOrderCreate,
    ctx: TenantContext = Depends(require_permission("diagnostics:create")),
    db: Session = Depends(get_db),
):
    order = DiagnosticOrder(organization_id=ctx.organization_id, status="ordered", **payload.model_dump())
    db.add(order)
    db.flush()
    sample = DiagnosticSample(
        organization_id=ctx.organization_id,
        order_id=order.id,
        barcode=f"SMP-{uuid.uuid4().hex[:8].upper()}",
        status="pending_collection",
    )
    db.add(sample)
    db.commit()
    db.refresh(order)
    return {"order": order, "sample": sample}


@router.post("/diagnostics/reports", status_code=status.HTTP_201_CREATED)
def create_diagnostic_report_draft(
    payload: DiagnosticReportDraftCreate,
    ctx: TenantContext = Depends(require_permission("diagnostic_reports:create")),
    db: Session = Depends(get_db),
):
    order = db.scalar(
        select(DiagnosticOrder).where(
            DiagnosticOrder.id == payload.order_id, DiagnosticOrder.organization_id == ctx.organization_id
        )
    )
    if not order:
        raise HTTPException(status_code=404, detail="Diagnostic order not found")
    report = DiagnosticReport(
        organization_id=ctx.organization_id,
        order_id=order.id,
        findings=payload.findings,
        ai_draft_summary=payload.ai_draft_summary,
        status="pending_verification",
    )
    db.add(report)
    db.commit()
    db.refresh(report)
    return report


@router.post("/diagnostics/reports/{report_id}/verify")
def verify_diagnostic_report(
    report_id: uuid.UUID,
    ctx: TenantContext = Depends(require_permission("diagnostic_reports:approve")),
    db: Session = Depends(get_db),
):
    report = db.scalar(
        select(DiagnosticReport).where(
            DiagnosticReport.id == report_id, DiagnosticReport.organization_id == ctx.organization_id
        )
    )
    if not report:
        raise HTTPException(status_code=404, detail="Diagnostic report not found")
    report.verified_by_user_id = ctx.user.id
    report.verified_at = datetime.now(timezone.utc)
    report.status = "verified"
    db.commit()
    db.refresh(report)
    return report


# --- Suppliers & Procurement ---


@router.get("/procurement/overview")
def procurement_overview(
    ctx: TenantContext = Depends(require_permission("procurement:read")),
    db: Session = Depends(get_db),
):
    suppliers = db.scalars(select(Supplier).where(Supplier.organization_id == ctx.organization_id)).all()
    pos = db.scalars(select(PurchaseOrder).where(PurchaseOrder.organization_id == ctx.organization_id)).all()
    return {"suppliers": suppliers, "purchase_orders": pos}


@router.post("/procurement/purchase-orders", status_code=status.HTTP_201_CREATED)
def create_purchase_order(
    payload: PurchaseOrderCreate,
    ctx: TenantContext = Depends(require_permission("procurement:create")),
    db: Session = Depends(get_db),
):
    po = PurchaseOrder(
        organization_id=ctx.organization_id,
        supplier_id=payload.supplier_id,
        po_number=f"PO-{datetime.now(timezone.utc).strftime('%Y%m%d')}-{uuid.uuid4().hex[:5].upper()}",
        items=payload.items,
        total_inr=payload.total_inr,
        status="pending_approval",
    )
    db.add(po)
    db.commit()
    db.refresh(po)
    return po
