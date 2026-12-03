import uuid
from datetime import date, datetime
from typing import List, Optional

from pydantic import BaseModel, Field


class DepartmentCreate(BaseModel):
    branch_id: Optional[uuid.UUID] = None
    name: str = Field(min_length=2, max_length=150)
    code: str = Field(min_length=2, max_length=40)
    department_type: str = "clinical"


class DoctorCreate(BaseModel):
    department_id: Optional[uuid.UUID] = None
    full_name: str = Field(min_length=2, max_length=200)
    registration_no: str = Field(min_length=2, max_length=80)
    qualifications: str = "MBBS"
    specialization: str
    consultation_fee_inr: float = Field(ge=0, default=500)
    is_icu_specialist: bool = False
    teleconsult_enabled: bool = True


class PatientCreate(BaseModel):
    full_name: str = Field(min_length=2, max_length=200)
    date_of_birth: Optional[date] = None
    gender: Optional[str] = None
    blood_group: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    address: Optional[str] = None
    emergency_contact_name: Optional[str] = None
    emergency_contact_phone: Optional[str] = None


class PatientConsentCreate(BaseModel):
    target_organization_id: Optional[uuid.UUID] = None
    consent_type: str
    scope: List[str] = Field(default_factory=list)
    expires_at: Optional[datetime] = None


class MedicalRecordCreate(BaseModel):
    record_type: str = "consultation_note"
    title: str = Field(min_length=2, max_length=200)
    clinical_summary: str = Field(min_length=2)
    ai_draft: bool = False


class AllergyCreate(BaseModel):
    allergen: str
    reaction: Optional[str] = None
    severity: str = "moderate"


class AppointmentCreate(BaseModel):
    patient_id: uuid.UUID
    doctor_id: uuid.UUID
    department_id: Optional[uuid.UUID] = None
    appointment_type: str = "online"
    slot_start: datetime
    slot_end: datetime
    reason: Optional[str] = None
    priority: int = 0


class QueuePriorityUpdate(BaseModel):
    priority_level: int = Field(ge=0, le=10)
    status: Optional[str] = None


class WardCreate(BaseModel):
    branch_id: Optional[uuid.UUID] = None
    department_id: Optional[uuid.UUID] = None
    name: str
    ward_type: str = "general"
    floor: str = "1"
    daily_rate_inr: float = Field(ge=0, default=2000)


class BedCreate(BaseModel):
    ward_id: uuid.UUID
    bed_number: str
    bed_type: str = "general"
    has_oxygen: bool = True
    has_ventilator: bool = False


class AdmissionCreate(BaseModel):
    patient_id: uuid.UUID
    attending_doctor_id: Optional[uuid.UUID] = None
    department_id: Optional[uuid.UUID] = None
    bed_id: uuid.UUID
    admission_type: str = "ipd"
    reason: Optional[str] = None


class DischargeRequest(BaseModel):
    discharge_summary: str = Field(min_length=5)
