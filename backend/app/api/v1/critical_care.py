import random
import uuid
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.middleware.tenant import TenantContext, require_permission
from app.models.clinical import (
    Ambulance,
    EmergencyCase,
    ICURecord,
    NursingTask,
    Prescription,
    PrescriptionItem,
    Surgery,
    VitalSign,
)
from app.models.hospital import Admission, Bed, Patient
from app.services.audit import record_audit_log

router = APIRouter(prefix="/critical-care", tags=["Critical Care, ER, Ambulance & OT (Phase 3)"])


class VitalCreate(BaseModel):
    patient_id: uuid.UUID
    admission_id: Optional[uuid.UUID] = None
    heart_rate_bpm: int = Field(ge=20, le=260)
    systolic_bp: int = Field(ge=40, le=260)
    diastolic_bp: int = Field(ge=20, le=180)
    spo2_percent: float = Field(ge=40.0, le=100.0)
    temperature_c: float = Field(ge=30.0, le=45.0)
    respiratory_rate: int = Field(ge=4, le=60)
    is_simulated: bool = False


class EmergencyIntake(BaseModel):
    chief_complaint: str = Field(min_length=3)
    patient_id: Optional[uuid.UUID] = None
    triage_level: str = "pending_clinician_triage"
    assigned_duty_doctor_id: Optional[uuid.UUID] = None


class AmbulanceDispatchRequest(BaseModel):
    pickup_address: str
    emergency_case_id: Optional[uuid.UUID] = None
    gps_consent_verified: bool = True


class NursingTaskCreate(BaseModel):
    admission_id: uuid.UUID
    patient_id: uuid.UUID
    title: str = Field(min_length=3, max_length=200)
    instructions: Optional[str] = None


class SurgeryScheduleCreate(BaseModel):
    admission_id: uuid.UUID
    patient_id: uuid.UUID
    surgeon_id: uuid.UUID
    ot_room_code: str
    procedure_name: str
    scheduled_start: datetime
    preop_checklist_completed: bool = False
    consent_verified: bool = False
    sterilization_verified: bool = False


class PrescriptionDraftItem(BaseModel):
    medicine_name: str
    dosage: str
    frequency: str
    duration_days: int = 5
    quantity: int = 10


class PrescriptionCreate(BaseModel):
    patient_id: uuid.UUID
    doctor_id: uuid.UUID
    notes: Optional[str] = None
    ai_drafted: bool = False
    items: list[PrescriptionDraftItem] = Field(min_length=1)


# --- ICU Management ---


@router.get("/icu/overview")
def icu_overview(
    ctx: TenantContext = Depends(require_permission("icu_records:read")),
    db: Session = Depends(get_db),
):
    icu_beds = db.scalars(
        select(Bed).where(Bed.organization_id == ctx.organization_id, Bed.bed_type == "icu")
    ).all()
    records = db.scalars(
        select(ICURecord).where(ICURecord.organization_id == ctx.organization_id).order_by(ICURecord.created_at.desc())
    ).all()
    vitals = db.scalars(
        select(VitalSign).where(VitalSign.organization_id == ctx.organization_id).order_by(VitalSign.recorded_at.desc()).limit(25)
    ).all()
    return {
        "icu_beds": icu_beds,
        "icu_records": records,
        "recent_vitals": vitals,
        "telemetry_notice": "Simulated device metrics are clearly tagged is_simulated=true. AI never controls life-support devices.",
    }


@router.post("/icu/vitals", status_code=status.HTTP_201_CREATED)
def record_vitals(
    payload: VitalCreate,
    ctx: TenantContext = Depends(require_permission("vital_signs:create")),
    db: Session = Depends(get_db),
):
    patient = db.scalar(
        select(Patient).where(Patient.id == payload.patient_id, Patient.organization_id == ctx.organization_id)
    )
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found")
    vital = VitalSign(
        organization_id=ctx.organization_id,
        recorded_by_user_id=ctx.user.id,
        **payload.model_dump(),
    )
    db.add(vital)
    db.commit()
    db.refresh(vital)
    return vital


@router.post("/icu/records/{record_id}/ack-alert")
def acknowledge_icu_alert(
    record_id: uuid.UUID,
    ctx: TenantContext = Depends(require_permission("icu_records:update")),
    db: Session = Depends(get_db),
):
    rec = db.scalar(
        select(ICURecord).where(ICURecord.id == record_id, ICURecord.organization_id == ctx.organization_id)
    )
    if not rec:
        raise HTTPException(status_code=404, detail="ICU record not found")
    rec.alert_acknowledged = True
    record_audit_log(
        db,
        organization_id=ctx.organization_id,
        actor_user_id=ctx.user.id,
        actor_role=ctx.role_key,
        action="icu.alert_acknowledged",
        resource_type="icu_record",
        resource_id=str(rec.id),
    )
    db.commit()
    return {"acknowledged": True, "record_id": str(rec.id)}


@router.get("/icu/simulated-telemetry")
def simulated_device_telemetry(
    ctx: TenantContext = Depends(require_permission("icu_records:read")),
):
    """Explicitly labeled simulated monitor preview — NEVER represented as live patient readings."""
    return {
        "is_simulated": True,
        "label": "SIMULATED DATA — NOT LIVE PATIENT TELEMETRY",
        "device_channel": "simulator-icu-01",
        "heart_rate_bpm": random.randint(68, 92),
        "spo2_percent": round(random.uniform(95.5, 99.2), 1),
        "respiratory_rate": random.randint(14, 20),
        "ventilator_peep_cmh2o": 5.0,
        "ai_control_allowed": False,
    }


# --- Emergency Department (Zero Payment Block) ---


@router.get("/emergencies")
def list_emergencies(
    ctx: TenantContext = Depends(require_permission("emergencies:read")),
    db: Session = Depends(get_db),
):
    return db.scalars(
        select(EmergencyCase)
        .where(EmergencyCase.organization_id == ctx.organization_id)
        .order_by(EmergencyCase.created_at.desc())
    ).all()


@router.post("/emergencies", status_code=status.HTTP_201_CREATED)
def register_emergency(
    payload: EmergencyIntake,
    ctx: TenantContext = Depends(require_permission("emergencies:create")),
    db: Session = Depends(get_db),
):
    """Rapid emergency registration: never blocks care due to pending billing or insurance."""
    temp_id = f"EMG-{ctx.organization.slug[:4].upper()}-{uuid.uuid4().hex[:6].upper()}"
    now_iso = datetime.now(timezone.utc).isoformat()
    case = EmergencyCase(
        organization_id=ctx.organization_id,
        patient_id=payload.patient_id,
        temporary_identifier=temp_id,
        triage_level=payload.triage_level,
        chief_complaint=payload.chief_complaint,
        assigned_duty_doctor_id=payload.assigned_duty_doctor_id,
        payment_bypassed_for_care=True,
        status="active",
        timeline=[{"event": "Rapid ER registration completed without payment gate", "at": now_iso}],
    )
    db.add(case)
    record_audit_log(
        db,
        organization_id=ctx.organization_id,
        actor_user_id=ctx.user.id,
        actor_role=ctx.role_key,
        action="emergency.registered",
        resource_type="emergency_case",
        details={"temporary_identifier": temp_id, "payment_bypassed": True},
    )
    db.commit()
    db.refresh(case)
    return case


# --- Ambulance Dispatch ---


@router.get("/ambulances")
def list_ambulances(
    ctx: TenantContext = Depends(require_permission("ambulances:read")),
    db: Session = Depends(get_db),
):
    return db.scalars(select(Ambulance).where(Ambulance.organization_id == ctx.organization_id)).all()


@router.post("/ambulances/{ambulance_id}/dispatch")
def dispatch_ambulance(
    ambulance_id: uuid.UUID,
    payload: AmbulanceDispatchRequest,
    ctx: TenantContext = Depends(require_permission("ambulances:read")),
    db: Session = Depends(get_db),
):
    if ctx.role_key not in {"hospital_owner", "hospital_admin", "duty_doctor", "icu_doctor", "receptionist", "ambulance_driver"}:
        raise HTTPException(status_code=403, detail="Unauthorized to dispatch ambulance")
    amb = db.scalar(
        select(Ambulance).where(Ambulance.id == ambulance_id, Ambulance.organization_id == ctx.organization_id)
    )
    if not amb:
        raise HTTPException(status_code=404, detail="Ambulance not found")
    amb.availability_status = "dispatched"
    amb.gps_consent_active = payload.gps_consent_verified
    record_audit_log(
        db,
        organization_id=ctx.organization_id,
        actor_user_id=ctx.user.id,
        actor_role=ctx.role_key,
        action="ambulance.dispatched",
        resource_type="ambulance",
        resource_id=str(amb.id),
        details={"pickup": payload.pickup_address},
    )
    db.commit()
    db.refresh(amb)
    return amb


# --- Nursing Tasks & Operation Theatre ---


@router.get("/nursing/tasks")
def list_nursing_tasks(
    ctx: TenantContext = Depends(require_permission("nursing_tasks:read")),
    db: Session = Depends(get_db),
):
    return db.scalars(
        select(NursingTask).where(NursingTask.organization_id == ctx.organization_id).order_by(NursingTask.created_at.desc())
    ).all()


@router.post("/nursing/tasks", status_code=status.HTTP_201_CREATED)
def create_nursing_task(
    payload: NursingTaskCreate,
    ctx: TenantContext = Depends(require_permission("nursing_tasks:create")),
    db: Session = Depends(get_db),
):
    task = NursingTask(organization_id=ctx.organization_id, status="pending", **payload.model_dump())
    db.add(task)
    db.commit()
    db.refresh(task)
    return task


@router.post("/nursing/tasks/{task_id}/complete")
def complete_nursing_task(
    task_id: uuid.UUID,
    ctx: TenantContext = Depends(require_permission("nursing_tasks:update")),
    db: Session = Depends(get_db),
):
    task = db.scalar(
        select(NursingTask).where(NursingTask.id == task_id, NursingTask.organization_id == ctx.organization_id)
    )
    if not task:
        raise HTTPException(status_code=404, detail="Nursing task not found")
    task.status = "completed"
    task.completed_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(task)
    return task


@router.get("/surgeries")
def list_surgeries(
    ctx: TenantContext = Depends(require_permission("surgeries:read")),
    db: Session = Depends(get_db),
):
    return db.scalars(
        select(Surgery).where(Surgery.organization_id == ctx.organization_id).order_by(Surgery.scheduled_start.asc())
    ).all()


@router.post("/surgeries", status_code=status.HTTP_201_CREATED)
def schedule_surgery(
    payload: SurgeryScheduleCreate,
    ctx: TenantContext = Depends(require_permission("surgeries:create")),
    db: Session = Depends(get_db),
):
    admission = db.scalar(
        select(Admission).where(Admission.id == payload.admission_id, Admission.organization_id == ctx.organization_id)
    )
    if not admission:
        raise HTTPException(status_code=404, detail="Admission not found")
    surgery = Surgery(organization_id=ctx.organization_id, status="scheduled", **payload.model_dump())
    db.add(surgery)
    db.commit()
    db.refresh(surgery)
    return surgery


# --- Prescriptions (Clinician Approval Gate) ---


@router.get("/prescriptions")
def list_prescriptions(
    ctx: TenantContext = Depends(require_permission("prescriptions:read")),
    db: Session = Depends(get_db),
):
    return db.scalars(
        select(Prescription).where(Prescription.organization_id == ctx.organization_id).order_by(Prescription.created_at.desc())
    ).all()


@router.post("/prescriptions", status_code=status.HTTP_201_CREATED)
def create_prescription(
    payload: PrescriptionCreate,
    ctx: TenantContext = Depends(require_permission("prescriptions:create")),
    db: Session = Depends(get_db),
):
    if payload.ai_drafted and ctx.role_key not in {"doctor", "duty_doctor", "icu_doctor"}:
        # AI drafts cannot self-approve
        approved = False
    else:
        approved = not payload.ai_drafted and ctx.can("prescriptions:approve")

    rx = Prescription(
        organization_id=ctx.organization_id,
        patient_id=payload.patient_id,
        doctor_id=payload.doctor_id,
        notes=payload.notes,
        ai_drafted=payload.ai_drafted,
        clinician_approved=approved,
        approved_at=datetime.now(timezone.utc) if approved else None,
        status="approved" if approved else "draft_pending_clinician_approval",
    )
    db.add(rx)
    db.flush()
    for item in payload.items:
        db.add(
            PrescriptionItem(
                organization_id=ctx.organization_id,
                prescription_id=rx.id,
                **item.model_dump(),
            )
        )
    db.commit()
    db.refresh(rx)
    return rx
