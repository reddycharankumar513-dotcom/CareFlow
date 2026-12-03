import uuid
from datetime import datetime, time, timedelta, timezone

from fastapi import HTTPException
from sqlalchemy import select, update

from app.models.ecosystem import Medicine, MedicineBatch, Pharmacy
from app.models.hospital import Appointment, Doctor, Patient, QueueEntry
from app.models.operations import OperationsNotice, ReorderRequest
from app.services.audit import record_audit_log

IST = timezone(timedelta(hours=5, minutes=30))


def check(ctx, permission):
    if not ctx.can(permission):
        raise HTTPException(403, f"Permission denied: {permission}")


def local_today():
    return datetime.now(IST).date()


def aware(value):
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value


def patients_query(ctx):
    stmt = select(Patient).where(Patient.organization_id == ctx.organization_id)
    if ctx.role_key == "patient":
        stmt = stmt.where(Patient.user_id == ctx.user.id)
    if ctx.role_key == "patient_attendant":
        # No implemented patient-specific delegation: deny by default.
        stmt = stmt.where(Patient.id.is_(None))
    return stmt


def appointments_query(ctx):
    stmt = select(Appointment).where(Appointment.organization_id == ctx.organization_id)
    if ctx.role_key in {"patient", "patient_attendant"}:
        stmt = stmt.where(Appointment.patient_id.in_(patients_query(ctx).with_only_columns(Patient.id)))
    return stmt


def lock_pharmacy(db, ctx, pharmacy_id):
    check(ctx, "pharmacy:update")
    # A real UPDATE serializes writers in SQLite and takes a row lock in PostgreSQL.
    row = db.execute(
        update(Pharmacy)
        .where(Pharmacy.id == pharmacy_id, Pharmacy.organization_id == ctx.organization_id)
        .values(name=Pharmacy.name)
    )
    if row.rowcount != 1:
        raise HTTPException(404, "Pharmacy not found")


def upsert_notice(db, ctx, key, audience, kind, title, summary, href, user_id=None):
    notice = db.scalar(
        select(OperationsNotice).where(
            OperationsNotice.organization_id == ctx.organization_id, OperationsNotice.event_key == key
        )
    )
    if notice is None:
        notice = OperationsNotice(
            organization_id=ctx.organization_id,
            event_key=key,
            audience=audience,
            kind=kind,
            title=title,
            summary=summary,
            href=href,
            user_id=user_id,
            status="unread",
        )
        db.add(notice)
    else:
        notice.title, notice.summary, notice.href = title, summary, href
        if notice.status == "resolved":
            notice.status = "unread"
    return notice


def inventory_rows(db, ctx):
    check(ctx, "pharmacy:read")
    medicines = db.scalars(select(Medicine).where(Medicine.organization_id == ctx.organization_id)).all()
    pharmacies = db.scalars(select(Pharmacy).where(Pharmacy.organization_id == ctx.organization_id)).all()
    batches = db.scalars(
        select(MedicineBatch)
        .where(MedicineBatch.organization_id == ctx.organization_id)
        .order_by(MedicineBatch.expiry_date, MedicineBatch.batch_number)
    ).all()
    today = local_today()
    rows = []
    for pharmacy in pharmacies:
        for med in medicines:
            owned = [b for b in batches if b.pharmacy_id == pharmacy.id and b.medicine_id == med.id]
            available = sum(b.quantity_available for b in owned if b.expiry_date >= today)
            expiring = sum(b.quantity_available for b in owned if today <= b.expiry_date <= today + timedelta(days=60))
            expired = sum(b.quantity_available for b in owned if b.expiry_date < today)
            rows.append(
                {
                    "medicine_id": str(med.id),
                    "pharmacy_id": str(pharmacy.id),
                    "pharmacy": pharmacy.name,
                    "name": med.name,
                    "generic_name": med.generic_name,
                    "sku": med.sku,
                    "barcode": med.barcode,
                    "requires_prescription": med.requires_prescription,
                    "reorder_level": med.reorder_level,
                    "available": available,
                    "expiring": expiring,
                    "expired": expired,
                    "suggested_reorder": max(0, med.reorder_level * 3 - available),
                    "stock_status": "out_of_stock"
                    if available == 0
                    else "low_stock"
                    if available <= med.reorder_level
                    else "in_stock",
                    "batches": [
                        {
                            "id": str(b.id),
                            "batch_number": b.batch_number,
                            "expiry_date": str(b.expiry_date),
                            "quantity": b.quantity_available,
                            "unit_mrp_inr": float(b.unit_mrp_inr),
                            "expired": b.expiry_date < today,
                        }
                        for b in owned
                    ],
                }
            )
    return rows


def scan_inventory(db, ctx):
    check(ctx, "pharmacy:update")
    pharmacies = db.scalars(
        select(Pharmacy.id).where(Pharmacy.organization_id == ctx.organization_id).order_by(Pharmacy.id)
    ).all()
    for pharmacy_id in pharmacies:
        lock_pharmacy(db, ctx, pharmacy_id)
    rows = inventory_rows(db, ctx)
    active = set()
    for row in rows:
        base = f"stock:{row['pharmacy_id']}:{row['medicine_id']}"
        for kind, present in [
            ("low_stock", row["available"] <= row["reorder_level"]),
            ("expiring", row["expiring"] > 0),
            ("expired", row["expired"] > 0),
        ]:
            if not present:
                continue
            key = base + ":" + kind
            active.add(key)
            summary = (
                f"{row['available']} usable units; reorder threshold {row['reorder_level']}."
                if kind == "low_stock"
                else f"{row[kind]} units {'have expired and must not be dispensed' if kind == 'expired' else 'expire within 60 days'}."
            )
            upsert_notice(
                db,
                ctx,
                key,
                "pharmacy",
                kind,
                f"{row['name']}: {kind.replace('_', ' ')}",
                summary,
                f"/pharmacy?medicine={row['medicine_id']}&pharmacy={row['pharmacy_id']}",
            )
    db.flush()
    for notice in db.scalars(
        select(OperationsNotice).where(
            OperationsNotice.organization_id == ctx.organization_id,
            OperationsNotice.audience == "pharmacy",
            OperationsNotice.event_key.like("stock:%"),
        )
    ).all():
        if notice.event_key not in active:
            notice.status = "resolved"
    return {
        "active_alerts": len(active),
        "low_stock": sum(r["available"] <= r["reorder_level"] for r in rows),
        "expiring_batches_units": sum(r["expiring"] for r in rows),
    }


def doctor_slots(db, ctx, doctor_id, day):
    check(ctx, "appointments:read")
    doctor = db.scalar(
        select(Doctor).where(
            Doctor.id == doctor_id, Doctor.organization_id == ctx.organization_id, Doctor.status == "active"
        )
    )
    if not doctor:
        raise HTTPException(404, "Doctor not found")
    if day < local_today() or day > local_today() + timedelta(days=90):
        raise HTTPException(422, "Choose a date within the next 90 days")
    schedule = doctor.availability_schedule or {}
    intervals = schedule.get(day.strftime("%a").lower(), [])
    if not intervals and day.weekday() < 6:
        intervals = schedule.get("mon_sat", [])
    booked = db.scalars(
        select(Appointment).where(
            Appointment.organization_id == ctx.organization_id,
            Appointment.doctor_id == doctor_id,
            Appointment.status.notin_(["cancelled", "no_show"]),
        )
    ).all()
    slots = []
    for interval in intervals:
        try:
            start, end = interval.split("-")
            cursor = datetime.combine(day, time.fromisoformat(start), IST)
            stop = datetime.combine(day, time.fromisoformat(end), IST)
        except (ValueError, TypeError):
            continue
        while cursor + timedelta(minutes=20) <= stop:
            finish = cursor + timedelta(minutes=20)
            if cursor > datetime.now(timezone.utc) and not any(
                aware(a.slot_start) < finish and aware(a.slot_end) > cursor for a in booked
            ):
                slots.append({"start": cursor.isoformat(), "end": finish.isoformat()})
            cursor = finish
    return {
        "doctor_id": str(doctor_id),
        "date": str(day),
        "timezone": "Asia/Kolkata",
        "slots": slots,
        "availability_note": "Configured clinic hours; appointment confirmation rechecks availability. Rotational emergency shifts require reception coordination.",
    }


def book_slot(db, ctx, payload, existing=None, require_available=False):
    check(ctx, "appointments:update" if existing else "appointments:create")
    start, end = payload.slot_start, payload.slot_end
    if start.tzinfo is None or end.tzinfo is None or end <= start:
        raise HTTPException(422, "Provide timezone-aware start/end times with end after start")
    start, end = start.astimezone(timezone.utc), end.astimezone(timezone.utc)
    payload = payload.model_copy(update={"slot_start": start, "slot_end": end})
    if start <= datetime.now(timezone.utc):
        raise HTTPException(422, "Appointment must be in the future")
    patient = db.scalar(patients_query(ctx).where(Patient.id == payload.patient_id))
    doctor = db.scalar(
        select(Doctor).where(
            Doctor.id == payload.doctor_id, Doctor.organization_id == ctx.organization_id, Doctor.status == "active"
        )
    )
    if not patient or not doctor:
        raise HTTPException(404, "Patient or doctor not found")
    # Doctor write lock serializes overlap checks across all booking endpoints.
    db.execute(
        update(Doctor)
        .where(Doctor.id == doctor.id, Doctor.organization_id == ctx.organization_id)
        .values(full_name=Doctor.full_name)
    )
    if payload.department_id and payload.department_id != doctor.department_id:
        raise HTTPException(422, "Department must match selected doctor")
    if payload.appointment_type not in {"online", "walk_in", "teleconsult"}:
        raise HTTPException(422, "Unsupported consultation type")
    if payload.appointment_type == "teleconsult" and not doctor.teleconsult_enabled:
        raise HTTPException(422, "Doctor does not offer teleconsultations")
    if require_available:
        options = doctor_slots(db, ctx, doctor.id, start.astimezone(IST).date())["slots"]
        # Keep current slot valid on a no-op reschedule.
        same = existing and aware(existing.slot_start) == start and aware(existing.slot_end) == end
        if not same and not any(
            datetime.fromisoformat(s["start"]) == start and datetime.fromisoformat(s["end"]) == end for s in options
        ):
            raise HTTPException(409, "Slot is unavailable; refresh available slots")
    stmt = select(Appointment).where(
        Appointment.organization_id == ctx.organization_id,
        Appointment.doctor_id == doctor.id,
        Appointment.status.notin_(["cancelled", "no_show"]),
        Appointment.slot_start < end,
        Appointment.slot_end > start,
    )
    if existing:
        stmt = stmt.where(Appointment.id != existing.id)
    if db.scalar(stmt):
        raise HTTPException(409, "Selected slot conflicts with an existing appointment for this doctor")
    if existing:
        appt = existing
        appt.slot_start, appt.slot_end = start, end
        appt.appointment_type, appt.reason = payload.appointment_type, payload.reason
        appt.status = "confirmed"
    else:
        appt = Appointment(organization_id=ctx.organization_id, status="confirmed", **payload.model_dump())
        db.add(appt)
        db.flush()
        token = f"Q-{uuid.uuid4().hex[:8].upper()}"
        db.add(
            QueueEntry(
                organization_id=ctx.organization_id,
                appointment_id=appt.id,
                department_id=doctor.department_id,
                doctor_id=doctor.id,
                token_number=token,
                public_display_code=token,
                priority_level=payload.priority,
                estimated_wait_minutes=15,
                status="waiting",
            )
        )
    key = f"appointment:{appt.id}:updated:{uuid.uuid4().hex}"
    upsert_notice(
        db,
        ctx,
        key,
        "appointments",
        "appointment",
        "Appointment rescheduled" if existing else "Appointment confirmed",
        "Open your appointments to view the confirmed consultation details.",
        "/appointments",
        patient.user_id or ctx.user.id,
    )
    record_audit_log(
        db,
        organization_id=ctx.organization_id,
        actor_user_id=ctx.user.id,
        actor_role=ctx.role_key,
        action="appointment.rescheduled" if existing else "appointment.booked",
        resource_type="appointment",
        resource_id=str(appt.id),
    )
    db.flush()
    return appt


def draft_reorder(db, ctx, pharmacy_id, medicine_id, quantity, notes=None):
    check(ctx, "procurement:create")
    lock_pharmacy(db, ctx, pharmacy_id)
    med = db.scalar(select(Medicine).where(Medicine.id == medicine_id, Medicine.organization_id == ctx.organization_id))
    if not med:
        raise HTTPException(404, "Medicine not found")
    pending = db.scalar(
        select(ReorderRequest).where(
            ReorderRequest.organization_id == ctx.organization_id,
            ReorderRequest.pharmacy_id == pharmacy_id,
            ReorderRequest.medicine_id == medicine_id,
            ReorderRequest.status == "pending_review",
        )
    )
    if pending:
        return pending
    row = ReorderRequest(
        organization_id=ctx.organization_id,
        pharmacy_id=pharmacy_id,
        medicine_id=medicine_id,
        quantity=quantity,
        requested_by=ctx.user.id,
        status="pending_review",
        notes=notes,
    )
    db.add(row)
    db.flush()
    upsert_notice(
        db,
        ctx,
        f"reorder:{row.id}",
        "procurement",
        "reorder",
        "Stock replenishment requires review",
        f"{med.name}: {quantity} units requested. No supplier order has been placed.",
        "/pharmacy?view=reorders",
    )
    return row


def inventory_alert_count(db, organization_id):
    """Use the same per-pharmacy thresholds and expiry rules as the stock workspace."""
    from sqlalchemy import and_, case, func

    today = local_today()
    available = func.coalesce(
        func.sum(case((MedicineBatch.expiry_date >= today, MedicineBatch.quantity_available), else_=0)), 0
    )
    expiring = func.coalesce(
        func.sum(
            case(
                (
                    and_(MedicineBatch.expiry_date >= today, MedicineBatch.expiry_date <= today + timedelta(days=60)),
                    MedicineBatch.quantity_available,
                ),
                else_=0,
            )
        ),
        0,
    )
    expired = func.coalesce(
        func.sum(case((MedicineBatch.expiry_date < today, MedicineBatch.quantity_available), else_=0)), 0
    )
    rows = db.execute(
        select(Medicine.reorder_level, available, expiring, expired)
        .select_from(Pharmacy)
        .join(Medicine, Medicine.organization_id == Pharmacy.organization_id)
        .outerjoin(
            MedicineBatch,
            and_(
                MedicineBatch.pharmacy_id == Pharmacy.id,
                MedicineBatch.medicine_id == Medicine.id,
                MedicineBatch.organization_id == organization_id,
            ),
        )
        .where(Pharmacy.organization_id == organization_id)
        .group_by(Pharmacy.id, Medicine.id, Medicine.reorder_level)
    ).all()
    return sum(int(stock <= threshold) + int(soon > 0) + int(old > 0) for threshold, stock, soon, old in rows)
