import uuid
from datetime import date, datetime
from typing import Any, Dict, List, Optional

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import StatusMixin, TenantMixin, TimestampMixin, UUIDMixin, utcnow


class Department(Base, UUIDMixin, TenantMixin, TimestampMixin, StatusMixin):
    __tablename__ = "departments"
    __table_args__ = (UniqueConstraint("organization_id", "code", name="uq_dept_org_code"),)

    branch_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid(as_uuid=True), ForeignKey("branches.id"))
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    code: Mapped[str] = mapped_column(String(40), nullable=False)
    department_type: Mapped[str] = mapped_column(String(60), default="clinical", nullable=False)
    head_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid(as_uuid=True), ForeignKey("users.id"))


class Doctor(Base, UUIDMixin, TenantMixin, TimestampMixin, StatusMixin):
    __tablename__ = "doctors"
    __table_args__ = (UniqueConstraint("organization_id", "registration_no", name="uq_doctor_org_reg"),)

    user_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid(as_uuid=True), ForeignKey("users.id"))
    department_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid(as_uuid=True), ForeignKey("departments.id"))
    full_name: Mapped[str] = mapped_column(String(200), nullable=False)
    registration_no: Mapped[str] = mapped_column(String(80), nullable=False)
    qualifications: Mapped[str] = mapped_column(String(255), nullable=False, default="MBBS")
    specialization: Mapped[str] = mapped_column(String(120), nullable=False)
    consultation_fee_inr: Mapped[float] = mapped_column(Numeric(10, 2), default=500, nullable=False)
    availability_schedule: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    is_icu_specialist: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    teleconsult_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class Employee(Base, UUIDMixin, TenantMixin, TimestampMixin, StatusMixin):
    __tablename__ = "employees"
    __table_args__ = (UniqueConstraint("organization_id", "employee_code", name="uq_emp_org_code"),)

    user_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid(as_uuid=True), ForeignKey("users.id"))
    department_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid(as_uuid=True), ForeignKey("departments.id"))
    branch_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid(as_uuid=True), ForeignKey("branches.id"))
    employee_code: Mapped[str] = mapped_column(String(60), nullable=False)
    full_name: Mapped[str] = mapped_column(String(200), nullable=False)
    designation: Mapped[str] = mapped_column(String(120), nullable=False)
    base_salary_inr: Mapped[float] = mapped_column(Numeric(12, 2), default=25000, nullable=False)
    certifications: Mapped[List[Dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    joined_on: Mapped[Optional[date]] = mapped_column(Date)


class Patient(Base, UUIDMixin, TenantMixin, TimestampMixin, StatusMixin):
    __tablename__ = "patients"
    __table_args__ = (UniqueConstraint("organization_id", "mrn", name="uq_patient_org_mrn"),)

    user_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid(as_uuid=True), ForeignKey("users.id"))
    mrn: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    qr_code_token: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(200), nullable=False)
    date_of_birth: Mapped[Optional[date]] = mapped_column(Date)
    gender: Mapped[Optional[str]] = mapped_column(String(30))
    blood_group: Mapped[Optional[str]] = mapped_column(String(12))
    phone: Mapped[Optional[str]] = mapped_column(String(30))
    email: Mapped[Optional[str]] = mapped_column(String(200))
    address: Mapped[Optional[str]] = mapped_column(Text)
    emergency_contact_name: Mapped[Optional[str]] = mapped_column(String(200))
    emergency_contact_phone: Mapped[Optional[str]] = mapped_column(String(30))
    is_temporary_emergency: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    sharing_preferences: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)


class PatientConsent(Base, UUIDMixin, TenantMixin, TimestampMixin, StatusMixin):
    __tablename__ = "patient_consents"

    patient_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("patients.id", ondelete="CASCADE"), nullable=False, index=True
    )
    target_organization_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="SET NULL")
    )
    consent_type: Mapped[str] = mapped_column(String(80), nullable=False)
    scope: Mapped[List[str]] = mapped_column(JSON, default=list, nullable=False)
    granted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))


class PatientMedicalRecord(Base, UUIDMixin, TenantMixin, TimestampMixin, StatusMixin):
    __tablename__ = "patient_medical_records"

    patient_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("patients.id", ondelete="CASCADE"), nullable=False, index=True
    )
    author_doctor_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid(as_uuid=True), ForeignKey("doctors.id"))
    record_type: Mapped[str] = mapped_column(String(60), default="consultation_note", nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    clinical_summary: Mapped[str] = mapped_column(Text, nullable=False)
    ai_draft: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    approved_by_doctor_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid(as_uuid=True), ForeignKey("doctors.id"))
    approved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))


class Allergy(Base, UUIDMixin, TenantMixin, TimestampMixin, StatusMixin):
    __tablename__ = "allergies"

    patient_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("patients.id", ondelete="CASCADE"), nullable=False, index=True
    )
    allergen: Mapped[str] = mapped_column(String(160), nullable=False)
    reaction: Mapped[Optional[str]] = mapped_column(String(255))
    severity: Mapped[str] = mapped_column(String(30), default="moderate", nullable=False)


class Ward(Base, UUIDMixin, TenantMixin, TimestampMixin, StatusMixin):
    __tablename__ = "wards"

    branch_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid(as_uuid=True), ForeignKey("branches.id"))
    department_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid(as_uuid=True), ForeignKey("departments.id"))
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    ward_type: Mapped[str] = mapped_column(String(50), default="general", nullable=False)  # icu, general, private, isolation
    floor: Mapped[str] = mapped_column(String(40), default="1", nullable=False)
    daily_rate_inr: Mapped[float] = mapped_column(Numeric(10, 2), default=2000, nullable=False)


class Bed(Base, UUIDMixin, TenantMixin, TimestampMixin, StatusMixin):
    __tablename__ = "beds"
    __table_args__ = (UniqueConstraint("ward_id", "bed_number", name="uq_ward_bed_number"),)

    ward_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("wards.id", ondelete="CASCADE"), nullable=False)
    bed_number: Mapped[str] = mapped_column(String(40), nullable=False)
    bed_type: Mapped[str] = mapped_column(String(40), default="general", nullable=False)
    # status: available, occupied, reserved, cleaning, maintenance
    has_oxygen: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    has_ventilator: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class Admission(Base, UUIDMixin, TenantMixin, TimestampMixin, StatusMixin):
    __tablename__ = "admissions"

    patient_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("patients.id"), nullable=False, index=True)
    attending_doctor_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid(as_uuid=True), ForeignKey("doctors.id"))
    department_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid(as_uuid=True), ForeignKey("departments.id"))
    admission_type: Mapped[str] = mapped_column(String(30), default="ipd", nullable=False)  # ipd, icu, emergency
    admitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    discharged_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    reason: Mapped[Optional[str]] = mapped_column(Text)
    discharge_summary: Mapped[Optional[str]] = mapped_column(Text)


class BedAssignment(Base, UUIDMixin, TenantMixin, TimestampMixin, StatusMixin):
    __tablename__ = "bed_assignments"
    __table_args__ = (Index("ix_active_bed_assignment", "bed_id", "released_at"),)

    bed_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("beds.id"), nullable=False)
    admission_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("admissions.id"), nullable=False)
    assigned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    released_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))


class Appointment(Base, UUIDMixin, TenantMixin, TimestampMixin, StatusMixin):
    __tablename__ = "appointments"
    __table_args__ = (
        Index("ix_appt_org_doctor_slot", "organization_id", "doctor_id", "slot_start"),
    )

    patient_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("patients.id"), nullable=False, index=True)
    doctor_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("doctors.id"), nullable=False, index=True)
    department_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid(as_uuid=True), ForeignKey("departments.id"))
    appointment_type: Mapped[str] = mapped_column(String(30), default="online", nullable=False)  # online, walk_in, teleconsult
    slot_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    slot_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    reason: Mapped[Optional[str]] = mapped_column(Text)
    priority: Mapped[int] = mapped_column(Integer, default=0, nullable=False)


class QueueEntry(Base, UUIDMixin, TenantMixin, TimestampMixin, StatusMixin):
    __tablename__ = "queues"

    appointment_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid(as_uuid=True), ForeignKey("appointments.id"))
    department_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid(as_uuid=True), ForeignKey("departments.id"))
    doctor_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid(as_uuid=True), ForeignKey("doctors.id"))
    token_number: Mapped[str] = mapped_column(String(30), nullable=False)
    public_display_code: Mapped[str] = mapped_column(String(30), nullable=False)
    priority_level: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    estimated_wait_minutes: Mapped[int] = mapped_column(Integer, default=15, nullable=False)
    called_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
