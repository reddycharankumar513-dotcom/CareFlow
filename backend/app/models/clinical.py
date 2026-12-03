import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Numeric, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import StatusMixin, TenantMixin, TimestampMixin, UUIDMixin, utcnow


class ICURecord(Base, UUIDMixin, TenantMixin, TimestampMixin, StatusMixin):
    __tablename__ = "icu_records"

    admission_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("admissions.id"), nullable=False)
    patient_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("patients.id"), nullable=False)
    icu_doctor_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid(as_uuid=True), ForeignKey("doctors.id"))
    assigned_nurse_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid(as_uuid=True), ForeignKey("employees.id"))
    ventilator_mode: Mapped[Optional[str]] = mapped_column(String(80))
    oxygen_flow_lpm: Mapped[Optional[float]] = mapped_column(Numeric(6, 2))
    fluid_intake_ml: Mapped[float] = mapped_column(Numeric(8, 2), default=0, nullable=False)
    fluid_output_ml: Mapped[float] = mapped_column(Numeric(8, 2), default=0, nullable=False)
    mar_notes: Mapped[List[Dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    handover_notes: Mapped[Optional[str]] = mapped_column(Text)
    alert_acknowledged: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_simulated_device_data: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class VitalSign(Base, UUIDMixin, TenantMixin, TimestampMixin, StatusMixin):
    __tablename__ = "vital_signs"

    patient_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("patients.id"), nullable=False, index=True)
    admission_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid(as_uuid=True), ForeignKey("admissions.id"))
    recorded_by_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid(as_uuid=True), ForeignKey("users.id"))
    heart_rate_bpm: Mapped[Optional[int]] = mapped_column()
    systolic_bp: Mapped[Optional[int]] = mapped_column()
    diastolic_bp: Mapped[Optional[int]] = mapped_column()
    spo2_percent: Mapped[Optional[float]] = mapped_column(Numeric(5, 2))
    temperature_c: Mapped[Optional[float]] = mapped_column(Numeric(4, 1))
    respiratory_rate: Mapped[Optional[int]] = mapped_column()
    is_simulated: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class NursingTask(Base, UUIDMixin, TenantMixin, TimestampMixin, StatusMixin):
    __tablename__ = "nursing_tasks"

    admission_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("admissions.id"), nullable=False)
    patient_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("patients.id"), nullable=False)
    assigned_nurse_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid(as_uuid=True), ForeignKey("employees.id"))
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    instructions: Mapped[Optional[str]] = mapped_column(Text)
    due_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))


class EmergencyCase(Base, UUIDMixin, TenantMixin, TimestampMixin, StatusMixin):
    __tablename__ = "emergencies"

    patient_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid(as_uuid=True), ForeignKey("patients.id"))
    temporary_identifier: Mapped[str] = mapped_column(String(60), unique=True, nullable=False)
    triage_level: Mapped[str] = mapped_column(String(40), default="pending_clinician_triage", nullable=False)
    chief_complaint: Mapped[str] = mapped_column(Text, nullable=False)
    assigned_duty_doctor_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid(as_uuid=True), ForeignKey("doctors.id"))
    bed_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid(as_uuid=True), ForeignKey("beds.id"))
    payment_bypassed_for_care: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    timeline: Mapped[List[Dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)


class Ambulance(Base, UUIDMixin, TenantMixin, TimestampMixin, StatusMixin):
    __tablename__ = "ambulances"

    vehicle_number: Mapped[str] = mapped_column(String(40), nullable=False)
    driver_employee_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid(as_uuid=True), ForeignKey("employees.id"))
    equipment_level: Mapped[str] = mapped_column(String(40), default="ALS_ICU", nullable=False)
    availability_status: Mapped[str] = mapped_column(String(30), default="available", nullable=False)
    gps_consent_active: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    last_latitude: Mapped[Optional[float]] = mapped_column(Numeric(9, 6))
    last_longitude: Mapped[Optional[float]] = mapped_column(Numeric(9, 6))


class Surgery(Base, UUIDMixin, TenantMixin, TimestampMixin, StatusMixin):
    __tablename__ = "surgeries"

    admission_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("admissions.id"), nullable=False)
    patient_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("patients.id"), nullable=False)
    surgeon_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("doctors.id"), nullable=False)
    anesthesiologist_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid(as_uuid=True), ForeignKey("doctors.id"))
    ot_room_code: Mapped[str] = mapped_column(String(40), nullable=False)
    procedure_name: Mapped[str] = mapped_column(String(200), nullable=False)
    scheduled_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    preop_checklist_completed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    consent_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    sterilization_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class Prescription(Base, UUIDMixin, TenantMixin, TimestampMixin, StatusMixin):
    __tablename__ = "prescriptions"

    patient_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("patients.id"), nullable=False, index=True)
    doctor_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("doctors.id"), nullable=False)
    ai_drafted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    clinician_approved: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    approved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    notes: Mapped[Optional[str]] = mapped_column(Text)


class PrescriptionItem(Base, UUIDMixin, TenantMixin, TimestampMixin):
    __tablename__ = "prescription_items"

    prescription_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("prescriptions.id", ondelete="CASCADE"), nullable=False
    )
    medicine_name: Mapped[str] = mapped_column(String(200), nullable=False)
    dosage: Mapped[str] = mapped_column(String(80), nullable=False)
    frequency: Mapped[str] = mapped_column(String(80), nullable=False)
    duration_days: Mapped[int] = mapped_column(default=5, nullable=False)
    quantity: Mapped[int] = mapped_column(default=10, nullable=False)
