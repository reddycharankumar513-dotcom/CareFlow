from typing import Dict, List, Set

# Canonical 20 roles required by CareFlow specification (Section 4)
CANONICAL_ROLES: List[Dict[str, str]] = [
    {"key": "platform_super_admin", "name": "Platform Super Admin", "scope": "platform"},
    {"key": "hospital_owner", "name": "Hospital Owner", "scope": "organization"},
    {"key": "hospital_admin", "name": "Hospital Administrator", "scope": "organization"},
    {"key": "department_admin", "name": "Department Administrator", "scope": "department"},
    {"key": "doctor", "name": "Doctor", "scope": "clinical"},
    {"key": "duty_doctor", "name": "Duty Doctor", "scope": "clinical"},
    {"key": "icu_doctor", "name": "ICU Doctor", "scope": "critical_care"},
    {"key": "nurse", "name": "Nurse", "scope": "nursing"},
    {"key": "receptionist", "name": "Receptionist", "scope": "front_desk"},
    {"key": "pharmacist", "name": "Pharmacist", "scope": "pharmacy"},
    {"key": "lab_technician", "name": "Laboratory Technician", "scope": "laboratory"},
    {"key": "diagnostic_admin", "name": "Diagnostic Centre Administrator", "scope": "laboratory"},
    {"key": "medical_supplier", "name": "Medical Supplier", "scope": "procurement"},
    {"key": "accountant", "name": "Accountant", "scope": "finance"},
    {"key": "hr_manager", "name": "HR Manager", "scope": "hr"},
    {"key": "ambulance_driver", "name": "Ambulance Driver", "scope": "fleet"},
    {"key": "patient", "name": "Patient", "scope": "patient"},
    {"key": "patient_attendant", "name": "Authorized Patient Attendant", "scope": "patient"},
    {"key": "insurance_coordinator", "name": "Insurance Coordinator", "scope": "insurance"},
    {"key": "auditor", "name": "Auditor", "scope": "compliance"},
]

# PHI-protected resources that Platform Super Admins CANNOT read without explicit support ticket
SUPER_ADMIN_RESTRICTED_RESOURCES: Set[str] = {
    "patient_medical_records",
    "icu_records",
    "prescriptions",
    "diagnostic_reports",
    "vital_signs",
}

ALL_RESOURCES = [
    "organizations",
    "branches",
    "departments",
    "users",
    "roles",
    "subscriptions",
    "patients",
    "patient_medical_records",
    "appointments",
    "queues",
    "admissions",
    "wards",
    "beds",
    "icu_records",
    "vital_signs",
    "nursing_tasks",
    "emergencies",
    "ambulances",
    "surgeries",
    "prescriptions",
    "pharmacy",
    "diagnostics",
    "diagnostic_reports",
    "suppliers",
    "procurement",
    "billing",
    "ledger",
    "insurance",
    "hr",
    "payroll",
    "ai_workflows",
    "approvals",
    "knowledge_base",
    "audit_logs",
    "security_events",
]

ACTIONS = ["read", "create", "update", "approve", "export", "delete"]

ROLE_PERMISSION_MAP: Dict[str, Set[str]] = {
    "platform_super_admin": {
        "organizations:read", "organizations:create", "organizations:update", "organizations:approve",
        "subscriptions:read", "subscriptions:create", "subscriptions:update", "subscriptions:approve",
        "audit_logs:read", "audit_logs:export",
        "security_events:read", "security_events:update",
        "ai_workflows:read", "approvals:read", "approvals:approve",
    },
    "hospital_owner": {f"{r}:{a}" for r in ALL_RESOURCES if r != "subscriptions" for a in ACTIONS}
    | {"subscriptions:read", "subscriptions:update"},
    "hospital_admin": {
        f"{r}:{a}"
        for r in [
            "organizations", "branches", "departments", "users", "roles",
            "patients", "appointments", "queues", "admissions", "wards", "beds",
            "emergencies", "ambulances", "surgeries", "pharmacy", "diagnostics",
            "suppliers", "procurement", "billing", "insurance", "hr",
            "ai_workflows", "approvals", "knowledge_base", "audit_logs",
        ]
        for a in ["read", "create", "update", "approve", "export"]
    },
    "department_admin": {
        "departments:read", "departments:update",
        "users:read", "appointments:read", "appointments:update", "queues:read", "queues:update",
        "beds:read", "surgeries:read", "surgeries:approve", "hr:read",
    },
    "doctor": {
        "patients:read", "patients:update",
        "patient_medical_records:read", "patient_medical_records:create", "patient_medical_records:update",
        "appointments:read", "appointments:update", "queues:read", "queues:update",
        "admissions:read", "admissions:create",
        "prescriptions:read", "prescriptions:create", "prescriptions:approve",
        "diagnostics:read", "diagnostics:create", "diagnostic_reports:read",
        "surgeries:read", "surgeries:create",
        "ai_workflows:read", "ai_workflows:create", "approvals:read", "approvals:approve",
    },
    "duty_doctor": {
        "patients:read", "patients:create", "patients:update",
        "patient_medical_records:read", "patient_medical_records:create",
        "emergencies:read", "emergencies:create", "emergencies:update", "emergencies:approve",
        "admissions:read", "admissions:create", "beds:read", "beds:update",
        "vital_signs:read", "vital_signs:create",
        "prescriptions:read", "prescriptions:create", "diagnostics:read", "diagnostics:create",
    },
    "icu_doctor": {
        "patients:read", "patient_medical_records:read", "patient_medical_records:create",
        "icu_records:read", "icu_records:create", "icu_records:update", "icu_records:approve",
        "vital_signs:read", "vital_signs:create",
        "nursing_tasks:read", "nursing_tasks:create", "nursing_tasks:update",
        "emergencies:read", "emergencies:create", "emergencies:update",
        "beds:read", "beds:update", "admissions:read", "admissions:update",
        "prescriptions:read", "prescriptions:create", "prescriptions:approve",
        "ai_workflows:read", "ai_workflows:create", "approvals:read", "approvals:approve",
    },
    "nurse": {
        "patients:read", "patient_medical_records:read",
        "icu_records:read", "icu_records:create",
        "vital_signs:read", "vital_signs:create",
        "nursing_tasks:read", "nursing_tasks:create", "nursing_tasks:update",
        "beds:read", "beds:update", "admissions:read", "prescriptions:read",
    },
    "receptionist": {
        "patients:read", "patients:create", "patients:update",
        "appointments:read", "appointments:create", "appointments:update",
        "queues:read", "queues:create", "queues:update",
        "emergencies:read", "emergencies:create",
        "billing:read", "billing:create",
    },
    "pharmacist": {
        "patients:read", "prescriptions:read",
        "pharmacy:read", "pharmacy:create", "pharmacy:update", "pharmacy:approve", "pharmacy:export",
        "billing:read", "billing:create", "procurement:read", "procurement:create",
    },
    "lab_technician": {
        "patients:read",
        "diagnostics:read", "diagnostics:create", "diagnostics:update",
        "diagnostic_reports:read", "diagnostic_reports:create", "diagnostic_reports:update",
    },
    "diagnostic_admin": {
        "patients:read",
        "diagnostics:read", "diagnostics:create", "diagnostics:update", "diagnostics:approve", "diagnostics:export",
        "diagnostic_reports:read", "diagnostic_reports:create", "diagnostic_reports:update", "diagnostic_reports:approve",
        "billing:read", "billing:create",
    },
    "medical_supplier": {
        "suppliers:read", "suppliers:update",
        "procurement:read", "procurement:create", "procurement:update",
        "billing:read",
    },
    "accountant": {
        "patients:read",
        "billing:read", "billing:create", "billing:update", "billing:approve", "billing:export",
        "ledger:read", "ledger:create", "ledger:export",
        "insurance:read", "procurement:read", "payroll:read",
    },
    "hr_manager": {
        "users:read", "users:create", "users:update",
        "departments:read",
        "hr:read", "hr:create", "hr:update", "hr:approve", "hr:export",
        "payroll:read", "payroll:create", "payroll:update", "payroll:approve", "payroll:export",
    },
    "ambulance_driver": {
        "ambulances:read", "ambulances:update",
        "emergencies:read", "emergencies:update",
    },
    "patient": {
        "patients:read",
        "patient_medical_records:read",
        "appointments:read", "appointments:create",
        "queues:read",
        "prescriptions:read",
        "diagnostic_reports:read",
        "pharmacy:read", "pharmacy:create",
        "billing:read",
        "ai_workflows:read", "ai_workflows:create",
    },
    "patient_attendant": {
        "patients:read",
        "appointments:read",
        "queues:read",
        "billing:read",
        "diagnostic_reports:read",
    },
    "insurance_coordinator": {
        "patients:read", "admissions:read", "billing:read",
        "insurance:read", "insurance:create", "insurance:update", "insurance:approve", "insurance:export",
        "diagnostic_reports:read",
    },
    "auditor": {
        "audit_logs:read", "audit_logs:export",
        "security_events:read", "security_events:export",
        "ledger:read", "ledger:export",
        "billing:read", "organizations:read", "approvals:read",
    },
}


def has_permission(role_key: str, permission: str, custom_permissions: Set[str] | None = None) -> bool:
    """Evaluate permission with strict Super Admin PHI boundary."""
    resource = permission.split(":", 1)[0]
    if role_key == "platform_super_admin" and resource in SUPER_ADMIN_RESTRICTED_RESOURCES:
        return False
    allowed = set(ROLE_PERMISSION_MAP.get(role_key, set()))
    if custom_permissions:
        allowed |= custom_permissions
    return permission in allowed
