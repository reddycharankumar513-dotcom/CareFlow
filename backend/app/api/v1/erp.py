import base64
import io
import uuid
from datetime import datetime, timezone
from typing import Optional

import qrcode
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.middleware.tenant import TenantContext, require_permission
from app.models.hospital import (
    Admission,
    Allergy,
    Appointment,
    Bed,
    BedAssignment,
    Department,
    Doctor,
    Patient,
    PatientConsent,
    PatientMedicalRecord,
    QueueEntry,
    Ward,
)
from app.models.tenant import Organization
from app.schemas.erp import (
    AdmissionCreate,
    AllergyCreate,
    AppointmentCreate,
    BedCreate,
    DepartmentCreate,
    DischargeRequest,
    DoctorCreate,
    MedicalRecordCreate,
    PatientConsentCreate,
    PatientCreate,
    QueuePriorityUpdate,
    WardCreate,
)
from app.services.audit import record_audit_log
from app.services.operations import appointments_query, patients_query

router = APIRouter(prefix="/erp", tags=["Hospital ERP (Phase 2)"])


# --- Departments & Doctors ---


@router.get("/departments")
def list_departments(
    ctx: TenantContext = Depends(require_permission("departments:read")),
    db: Session = Depends(get_db),
):
    return db.scalars(
        select(Department).where(Department.organization_id == ctx.organization_id).order_by(Department.name)
    ).all()


@router.post("/departments", status_code=status.HTTP_201_CREATED)
def create_department(
    payload: DepartmentCreate,
    ctx: TenantContext = Depends(require_permission("departments:update")),
    db: Session = Depends(get_db),
):
    dept = Department(organization_id=ctx.organization_id, **payload.model_dump())
    db.add(dept)
    record_audit_log(
        db,
        organization_id=ctx.organization_id,
        actor_user_id=ctx.user.id,
        actor_role=ctx.role_key,
        action="department.created",
        resource_type="department",
        details={"code": payload.code},
    )
    db.commit()
    db.refresh(dept)
    return dept


@router.get("/doctors")
def list_doctors(
    ctx: TenantContext = Depends(require_permission("appointments:read")),
    db: Session = Depends(get_db),
):
    return db.scalars(
        select(Doctor).where(Doctor.organization_id == ctx.organization_id).order_by(Doctor.full_name)
    ).all()


@router.post("/doctors", status_code=status.HTTP_201_CREATED)
def create_doctor(
    payload: DoctorCreate,
    ctx: TenantContext = Depends(require_permission("users:create")),
    db: Session = Depends(get_db),
):
    doc = Doctor(organization_id=ctx.organization_id, **payload.model_dump())
    db.add(doc)
    record_audit_log(
        db,
        organization_id=ctx.organization_id,
        actor_user_id=ctx.user.id,
        actor_role=ctx.role_key,
        action="doctor.created",
        resource_type="doctor",
        details={"registration_no": payload.registration_no},
    )
    db.commit()
    db.refresh(doc)
    return doc


# --- Patients, QR Identification, Consents & EHR ---


@router.get("/patients")
def list_patients(
    q: Optional[str] = None,
    ctx: TenantContext = Depends(require_permission("patients:read")),
    db: Session = Depends(get_db),
):
    stmt = patients_query(ctx)
    if q:
        pattern = f"%{q}%"
        stmt = stmt.where((Patient.full_name.ilike(pattern)) | (Patient.mrn.ilike(pattern)))
    return db.scalars(stmt.order_by(Patient.created_at.desc()).limit(100)).all()


@router.post("/patients", status_code=status.HTTP_201_CREATED)
def register_patient(
    payload: PatientCreate,
    ctx: TenantContext = Depends(require_permission("patients:create")),
    db: Session = Depends(get_db),
):
    count = db.scalar(select(func.count(Patient.id)).where(Patient.organization_id == ctx.organization_id)) or 0
    mrn = f"{ctx.organization.slug[:4].upper()}-{datetime.now(timezone.utc).year}-{count + 1:04d}"
    qr_token = f"QR-{mrn}-{uuid.uuid4().hex[:6].upper()}"
    patient = Patient(
        organization_id=ctx.organization_id,
        mrn=mrn,
        qr_code_token=qr_token,
        **payload.model_dump(),
    )
    db.add(patient)
    record_audit_log(
        db,
        organization_id=ctx.organization_id,
        actor_user_id=ctx.user.id,
        actor_role=ctx.role_key,
        action="patient.registered",
        resource_type="patient",
        details={"mrn": mrn},
    )
    db.commit()
    db.refresh(patient)
    return patient


@router.get("/patients/{patient_id}/qr")
def get_patient_qr(
    patient_id: uuid.UUID,
    ctx: TenantContext = Depends(require_permission("patients:read")),
    db: Session = Depends(get_db),
):
    patient = db.scalar(
        select(Patient).where(Patient.id == patient_id, Patient.organization_id == ctx.organization_id)
    )
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found in this organization")
    img = qrcode.make(f"careflow://patient/{ctx.organization_id}/{patient.qr_code_token}")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return {
        "patient_id": str(patient.id),
        "mrn": patient.mrn,
        "qr_code_token": patient.qr_code_token,
        "qr_png_base64": base64.b64encode(buf.getvalue()).decode("ascii"),
    }


@router.get("/patients/{patient_id}/records")
def get_patient_medical_records(
    patient_id: uuid.UUID,
    ctx: TenantContext = Depends(require_permission("patient_medical_records:read")),
    db: Session = Depends(get_db),
):
    patient = db.scalar(
        select(Patient).where(Patient.id == patient_id, Patient.organization_id == ctx.organization_id)
    )
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found")
    records = db.scalars(
        select(PatientMedicalRecord)
        .where(
            PatientMedicalRecord.organization_id == ctx.organization_id,
            PatientMedicalRecord.patient_id == patient_id,
        )
        .order_by(PatientMedicalRecord.created_at.desc())
    ).all()
    allergies = db.scalars(
        select(Allergy).where(Allergy.organization_id == ctx.organization_id, Allergy.patient_id == patient_id)
    ).all()
    return {"patient": patient, "allergies": allergies, "records": records}


@router.post("/patients/{patient_id}/records", status_code=status.HTTP_201_CREATED)
def add_patient_medical_record(
    patient_id: uuid.UUID,
    payload: MedicalRecordCreate,
    ctx: TenantContext = Depends(require_permission("patient_medical_records:create")),
    db: Session = Depends(get_db),
):
    patient = db.scalar(
        select(Patient).where(Patient.id == patient_id, Patient.organization_id == ctx.organization_id)
    )
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found")
    rec = PatientMedicalRecord(
        organization_id=ctx.organization_id,
        patient_id=patient_id,
        record_type=payload.record_type,
        title=payload.title,
        clinical_summary=payload.clinical_summary,
        ai_draft=payload.ai_draft,
    )
    db.add(rec)
    record_audit_log(
        db,
        organization_id=ctx.organization_id,
        actor_user_id=ctx.user.id,
        actor_role=ctx.role_key,
        action="medical_record.created",
        resource_type="patient_medical_record",
        details={"patient_id": str(patient_id), "ai_draft": payload.ai_draft},
    )
    db.commit()
    db.refresh(rec)
    return rec


@router.post("/patients/{patient_id}/allergies", status_code=status.HTTP_201_CREATED)
def add_patient_allergy(
    patient_id: uuid.UUID,
    payload: AllergyCreate,
    ctx: TenantContext = Depends(require_permission("patients:update")),
    db: Session = Depends(get_db),
):
    patient = db.scalar(
        select(Patient).where(Patient.id == patient_id, Patient.organization_id == ctx.organization_id)
    )
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found")
    allergy = Allergy(organization_id=ctx.organization_id, patient_id=patient_id, **payload.model_dump())
    db.add(allergy)
    db.commit()
    db.refresh(allergy)
    return allergy


@router.post("/patients/{patient_id}/consents", status_code=status.HTTP_201_CREATED)
def grant_patient_consent(
    patient_id: uuid.UUID,
    payload: PatientConsentCreate,
    ctx: TenantContext = Depends(require_permission("patients:update")),
    db: Session = Depends(get_db),
):
    patient = db.scalar(
        select(Patient).where(Patient.id == patient_id, Patient.organization_id == ctx.organization_id)
    )
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found")
    consent = PatientConsent(
        organization_id=ctx.organization_id,
        patient_id=patient_id,
        **payload.model_dump(),
    )
    db.add(consent)
    record_audit_log(
        db,
        organization_id=ctx.organization_id,
        actor_user_id=ctx.user.id,
        actor_role=ctx.role_key,
        action="patient_consent.granted",
        resource_type="patient_consent",
        details={"patient_id": str(patient_id), "consent_type": payload.consent_type},
    )
    db.commit()
    db.refresh(consent)
    return consent


# --- Appointments & Queue Management (Double-Booking Prevention) ---


@router.get("/appointments")
def list_appointments(
    ctx: TenantContext = Depends(require_permission("appointments:read")),
    db: Session = Depends(get_db),
):
    return db.scalars(
        appointments_query(ctx).order_by(Appointment.slot_start.asc())
    ).all()


@router.post("/appointments", status_code=status.HTTP_201_CREATED)
def book_appointment(
    payload: AppointmentCreate,
    ctx: TenantContext = Depends(require_permission("appointments:create")),
    db: Session = Depends(get_db),
):
    from app.services.operations import book_slot
    appt = book_slot(db, ctx, payload)
    db.commit()
    db.refresh(appt)
    queue = db.scalar(select(QueueEntry).where(QueueEntry.organization_id == ctx.organization_id, QueueEntry.appointment_id == appt.id))
    return {"appointment": appt, "queue_token": queue}


@router.get("/queues")
def list_queues(
    ctx: TenantContext = Depends(require_permission("queues:read")),
    db: Session = Depends(get_db),
):
    return db.scalars(
        select(QueueEntry)
        .where(QueueEntry.organization_id == ctx.organization_id)
        .order_by(QueueEntry.priority_level.desc(), QueueEntry.created_at.asc())
    ).all()


@router.patch("/queues/{queue_id}")
def update_queue_priority(
    queue_id: uuid.UUID,
    payload: QueuePriorityUpdate,
    ctx: TenantContext = Depends(require_permission("queues:update")),
    db: Session = Depends(get_db),
):
    entry = db.scalar(
        select(QueueEntry).where(QueueEntry.id == queue_id, QueueEntry.organization_id == ctx.organization_id)
    )
    if not entry:
        raise HTTPException(status_code=404, detail="Queue entry not found")
    entry.priority_level = payload.priority_level
    if payload.status:
        entry.status = payload.status
        if payload.status == "called":
            entry.called_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(entry)
    return entry


@router.get("/public/queue/{org_slug}")
def public_privacy_safe_queue(org_slug: str, db: Session = Depends(get_db)):
    """Public waiting room display: exposes ONLY anonymized token codes & wait times (zero PHI)."""
    org = db.scalar(select(Organization).where(Organization.slug == org_slug, Organization.status == "active"))
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")
    entries = db.scalars(
        select(QueueEntry)
        .where(QueueEntry.organization_id == org.id, QueueEntry.status.in_(["waiting", "called"]))
        .order_by(QueueEntry.priority_level.desc(), QueueEntry.created_at.asc())
        .limit(30)
    ).all()
    return {
        "organization_name": org.name,
        "tokens": [
            {
                "display_code": e.public_display_code,
                "status": e.status,
                "estimated_wait_minutes": e.estimated_wait_minutes,
            }
            for e in entries
        ],
    }


# --- Wards, Beds & Admissions (Single Active Bed Assignment Guarantee) ---


@router.get("/wards")
def list_wards(
    ctx: TenantContext = Depends(require_permission("wards:read")),
    db: Session = Depends(get_db),
):
    wards = db.scalars(select(Ward).where(Ward.organization_id == ctx.organization_id)).all()
    beds = db.scalars(select(Bed).where(Bed.organization_id == ctx.organization_id).order_by(Bed.bed_number)).all()
    return {"wards": wards, "beds": beds}


@router.post("/wards", status_code=status.HTTP_201_CREATED)
def create_ward(
    payload: WardCreate,
    ctx: TenantContext = Depends(require_permission("wards:update")),
    db: Session = Depends(get_db),
):
    ward = Ward(organization_id=ctx.organization_id, **payload.model_dump())
    db.add(ward)
    db.commit()
    db.refresh(ward)
    return ward


@router.post("/beds", status_code=status.HTTP_201_CREATED)
def create_bed(
    payload: BedCreate,
    ctx: TenantContext = Depends(require_permission("beds:update")),
    db: Session = Depends(get_db),
):
    ward = db.scalar(select(Ward).where(Ward.id == payload.ward_id, Ward.organization_id == ctx.organization_id))
    if not ward:
        raise HTTPException(status_code=404, detail="Ward not found")
    bed = Bed(organization_id=ctx.organization_id, **payload.model_dump())
    db.add(bed)
    db.commit()
    db.refresh(bed)
    return bed


@router.get("/admissions")
def list_admissions(
    ctx: TenantContext = Depends(require_permission("admissions:read")),
    db: Session = Depends(get_db),
):
    return db.scalars(
        select(Admission)
        .where(Admission.organization_id == ctx.organization_id)
        .order_by(Admission.admitted_at.desc())
    ).all()


@router.post("/admissions", status_code=status.HTTP_201_CREATED)
def admit_patient(
    payload: AdmissionCreate,
    ctx: TenantContext = Depends(require_permission("admissions:create")),
    db: Session = Depends(get_db),
):
    patient = db.scalar(
        select(Patient).where(Patient.id == payload.patient_id, Patient.organization_id == ctx.organization_id)
    )
    bed = db.scalar(select(Bed).where(Bed.id == payload.bed_id, Bed.organization_id == ctx.organization_id))
    if not patient or not bed:
        raise HTTPException(status_code=404, detail="Patient or Bed not found")

    active_assignment = db.scalar(
        select(BedAssignment).where(
            BedAssignment.organization_id == ctx.organization_id,
            BedAssignment.bed_id == bed.id,
            BedAssignment.released_at.is_(None),
        )
    )
    if active_assignment or bed.status == "occupied":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Bed {bed.bed_number} already has an active admission assignment",
        )

    admission = Admission(
        organization_id=ctx.organization_id,
        patient_id=payload.patient_id,
        attending_doctor_id=payload.attending_doctor_id,
        department_id=payload.department_id,
        admission_type=payload.admission_type,
        reason=payload.reason,
        status="admitted",
    )
    db.add(admission)
    db.flush()

    assignment = BedAssignment(
        organization_id=ctx.organization_id,
        bed_id=bed.id,
        admission_id=admission.id,
    )
    bed.status = "occupied"
    db.add(assignment)
    record_audit_log(
        db,
        organization_id=ctx.organization_id,
        actor_user_id=ctx.user.id,
        actor_role=ctx.role_key,
        action="admission.created",
        resource_type="admission",
        resource_id=str(admission.id),
        details={"bed_number": bed.bed_number},
    )
    db.commit()
    db.refresh(admission)
    return {"admission": admission, "bed": bed}


@router.post("/admissions/{admission_id}/discharge")
def discharge_patient(
    admission_id: uuid.UUID,
    payload: DischargeRequest,
    ctx: TenantContext = Depends(require_permission("admissions:update")),
    db: Session = Depends(get_db),
):
    admission = db.scalar(
        select(Admission).where(Admission.id == admission_id, Admission.organization_id == ctx.organization_id)
    )
    if not admission:
        raise HTTPException(status_code=404, detail="Admission not found")
    if admission.status == "discharged":
        raise HTTPException(status_code=400, detail="Patient already discharged")

    now = datetime.now(timezone.utc)
    admission.status = "discharged"
    admission.discharged_at = now
    admission.discharge_summary = payload.discharge_summary

    active_assignments = db.scalars(
        select(BedAssignment).where(
            BedAssignment.admission_id == admission.id, BedAssignment.released_at.is_(None)
        )
    ).all()
    for assign in active_assignments:
        assign.released_at = now
        bed = db.get(Bed, assign.bed_id)
        if bed:
            bed.status = "cleaning"

    record_audit_log(
        db,
        organization_id=ctx.organization_id,
        actor_user_id=ctx.user.id,
        actor_role=ctx.role_key,
        action="admission.discharged",
        resource_type="admission",
        resource_id=str(admission.id),
    )
    db.commit()
    db.refresh(admission)
    return admission
