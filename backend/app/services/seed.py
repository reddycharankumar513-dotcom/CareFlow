from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.rbac import ACTIONS, ALL_RESOURCES, CANONICAL_ROLES
from app.core.security import hash_password
from app.models.clinical import Ambulance, EmergencyCase, ICURecord, NursingTask, VitalSign
from app.models.ecosystem import (
    DiagnosticOrder,
    DiagnosticTest,
    Equipment,
    Laboratory,
    Medicine,
    MedicineBatch,
    Pharmacy,
    Supplier,
)
from app.models.finance_ai import (
    FinancialLedger,
    InsuranceClaim,
    InsurancePolicy,
    Invoice,
    InvoiceItem,
    KnowledgeBaseEntry,
    Notification,
)
from app.models.hospital import (
    Admission,
    Allergy,
    Appointment,
    Bed,
    BedAssignment,
    Department,
    Doctor,
    Employee,
    Patient,
    PatientConsent,
    PatientMedicalRecord,
    QueueEntry,
    Ward,
)
from app.models.tenant import (
    AuditLog,
    Branch,
    Organization,
    OrganizationMembership,
    Permission,
    Role,
    RolePermission,
    Subscription,
    SubscriptionPlan,
    User,
)

DEMO_PASSWORD = "CareFlow@2026"


def ensure_seed_data(db: Session) -> dict:
    """
    Idempotently seeds CareFlow with:
    - 4 Subscription Plans
    - 20 Canonical Roles + Granular Permissions
    - Tenant 1: RACC ICU Hospital, Rajahmundry (Enterprise Plan, synthetic demo data)
    - Tenant 2: Godavari Dental & Polyclinic (Clinic Plan, synthetic demo data for tenant isolation)
    """
    existing_org = db.scalar(select(Organization).where(Organization.slug == "racc-icu-rajahmundry"))
    if existing_org:
        return {"seeded": False, "racc_org_id": str(existing_org.id)}

    now = datetime.now(timezone.utc)

    # 1. Subscription Plans
    plans_data = [
        {
            "code": "clinic",
            "name": "Clinic Plan",
            "description": "Appointments, patient management, basic billing, and basic AI assistant.",
            "monthly_price_inr": 4999,
            "annual_price_inr": 49990,
            "max_branches": 1,
            "max_users": 25,
            "ai_monthly_token_limit": 100000,
            "features": {"appointments": True, "patient_mgmt": True, "basic_billing": True, "basic_ai": True},
        },
        {
            "code": "hospital",
            "name": "Hospital Plan",
            "description": "Complete hospital ERP, pharmacy, diagnostic management, HR, and financial analytics.",
            "monthly_price_inr": 19999,
            "annual_price_inr": 199990,
            "max_branches": 3,
            "max_users": 200,
            "ai_monthly_token_limit": 500000,
            "features": {"erp": True, "pharmacy": True, "diagnostics": True, "hr": True, "analytics": True},
        },
        {
            "code": "advanced_ai",
            "name": "Advanced AI Hospital Plan",
            "description": "Multi-agent AI, workflow automation, advanced analytics, RAG knowledge base, and voice assistant.",
            "monthly_price_inr": 39999,
            "annual_price_inr": 399990,
            "max_branches": 5,
            "max_users": 500,
            "ai_monthly_token_limit": 2500000,
            "features": {"multi_agent_ai": True, "n8n": True, "rag": True, "voice_assistant": True, "analytics": True},
        },
        {
            "code": "enterprise",
            "name": "Enterprise Plan",
            "description": "Multiple branches, ICU management, custom integrations, and dedicated infrastructure.",
            "monthly_price_inr": 74999,
            "annual_price_inr": 749990,
            "max_branches": 25,
            "max_users": 5000,
            "ai_monthly_token_limit": 10000000,
            "features": {"multi_branch": True, "icu": True, "custom_integrations": True, "multi_agent_ai": True, "rag": True},
        },
    ]
    plans = {}
    for p in plans_data:
        plan = SubscriptionPlan(**p)
        db.add(plan)
        plans[p["code"]] = plan
    db.flush()

    # 2. Permissions & 20 Canonical Roles
    perm_objs = {}
    for res in ALL_RESOURCES:
        for act in ACTIONS:
            code = f"{res}:{act}"
            perm = Permission(code=code, resource=res, action=act, description=f"{act.title()} access on {res}")
            db.add(perm)
            perm_objs[code] = perm
    db.flush()

    roles = {}
    for r in CANONICAL_ROLES:
        role = Role(key=r["key"], name=r["name"], scope=r["scope"], is_system=True, organization_id=None)
        db.add(role)
        roles[r["key"]] = role
    db.flush()

    from app.core.rbac import ROLE_PERMISSION_MAP

    for role_key, role_obj in roles.items():
        for perm_code in ROLE_PERMISSION_MAP.get(role_key, set()):
            if perm_code in perm_objs:
                db.add(RolePermission(role_id=role_obj.id, permission_id=perm_objs[perm_code].id))

    # 3. Organizations (RACC ICU Hospital + Godavari Dental Clinic)
    racc_org = Organization(
        name="RACC ICU Hospital, Rajahmundry",
        slug="racc-icu-rajahmundry",
        organization_type="icu_emergency_hospital",
        registration_number="AP-HOSP-RJY-0194",
        city="Rajahmundry",
        state="Andhra Pradesh",
        phone="+91-883-244-0108",
        email="admin@raccicu-demo.careflow.in",
        is_approved=True,
        status="active",
        branding={"primaryColor": "#0F2942", "accentColor": "#0D9488", "tagline": "24x7 Critical Care & Trauma"},
        settings={"currency": "INR", "timezone": "Asia/Kolkata", "languages": ["en", "te", "hi"]},
    )
    dental_org = Organization(
        name="Godavari Dental & Polyclinic",
        slug="godavari-dental-clinic",
        organization_type="dental_clinic",
        registration_number="AP-DEN-RJY-0441",
        city="Rajahmundry",
        state="Andhra Pradesh",
        phone="+91-883-241-9900",
        email="care@godavaridental-demo.careflow.in",
        is_approved=True,
        status="active",
        branding={"primaryColor": "#164E63", "accentColor": "#14B8A6", "tagline": "Precision Dental Care"},
        settings={"currency": "INR", "timezone": "Asia/Kolkata", "languages": ["en", "te"]},
    )
    db.add_all([racc_org, dental_org])
    db.flush()

    db.add_all([
        Subscription(organization_id=racc_org.id, plan_id=plans["enterprise"].id, billing_cycle="annual", status="active"),
        Subscription(organization_id=dental_org.id, plan_id=plans["clinic"].id, billing_cycle="monthly", status="active"),
    ])

    # 4. Branches
    racc_main = Branch(
        organization_id=racc_org.id,
        name="RACC Main Critical Care Campus",
        code="RACC-MAIN",
        address="Danavaipeta Main Road, Rajahmundry, AP 533103",
        city="Rajahmundry",
        phone="+91-883-244-0108",
        is_main=True,
    )
    racc_trauma = Branch(
        organization_id=racc_org.id,
        name="RACC Highway Trauma & Diagnostics Annex",
        code="RACC-TRAUMA",
        address="NH-16 Morampudi Junction, Rajahmundry, AP 533107",
        city="Rajahmundry",
        phone="+91-883-244-0199",
        is_main=False,
    )
    dental_main = Branch(
        organization_id=dental_org.id,
        name="Godavari Dental Main Clinic",
        code="GDC-MAIN",
        address="T. Nagar, Rajahmundry, AP 533101",
        city="Rajahmundry",
        phone="+91-883-241-9900",
        is_main=True,
    )
    db.add_all([racc_main, racc_trauma, dental_main])
    db.flush()

    # 5. Departments
    dept_icu = Department(organization_id=racc_org.id, branch_id=racc_main.id, name="Critical Care & ICU", code="ICU", department_type="critical_care")
    dept_er = Department(organization_id=racc_org.id, branch_id=racc_main.id, name="Emergency & Trauma", code="ER", department_type="emergency")
    dept_cardio = Department(organization_id=racc_org.id, branch_id=racc_main.id, name="Cardiology", code="CARD", department_type="clinical")
    dept_med = Department(organization_id=racc_org.id, branch_id=racc_main.id, name="General Medicine", code="GENMED", department_type="clinical")
    dept_dental = Department(organization_id=dental_org.id, branch_id=dental_main.id, name="Implantology & Orthodontics", code="DENT", department_type="dental")
    db.add_all([dept_icu, dept_er, dept_cardio, dept_med, dept_dental])
    db.flush()

    # 6. Synthetic Users & Memberships across all key roles
    pwd_hash = hash_password(DEMO_PASSWORD)

    def _mk_user(email: str, name: str, role_key: str, org: Organization, branch: Branch | None, is_super: bool = False, lang: str = "en") -> User:
        u = User(
            email=email,
            full_name=name,
            password_hash=pwd_hash,
            is_super_admin=is_super,
            preferred_language=lang,
            status="active",
        )
        db.add(u)
        db.flush()
        db.add(
            OrganizationMembership(
                user_id=u.id,
                organization_id=org.id,
                branch_id=branch.id if branch else None,
                role_id=roles[role_key].id,
                is_default=True,
            )
        )
        return u

    super_admin = User(
        email="superadmin@careflow.in",
        full_name="Ananya Rao (Platform Super Admin)",
        password_hash=pwd_hash,
        is_super_admin=True,
        mfa_enabled=True,
        status="active",
    )
    db.add(super_admin)
    db.flush()

    _mk_user("owner@raccicu.in", "Dr. Venkata Rao (Hospital Owner)", "hospital_owner", racc_org, racc_main)
    _mk_user("admin@raccicu.in", "Suresh Babu (Hospital Admin)", "hospital_admin", racc_org, racc_main)
    _mk_user("deptadmin@raccicu.in", "Kavitha Devi (ICU Dept Admin)", "department_admin", racc_org, racc_main)
    icu_doc_user = _mk_user("icudoctor@raccicu.in", "Dr. Raghava Krishnan (Intensivist)", "icu_doctor", racc_org, racc_main)
    doc_user = _mk_user("doctor@raccicu.in", "Dr. Padmavathi Sharma (Cardiologist)", "doctor", racc_org, racc_main)
    duty_doc_user = _mk_user("dutydoctor@raccicu.in", "Dr. Arjun Varma (ER Duty Doctor)", "duty_doctor", racc_org, racc_main)
    nurse_user = _mk_user("nurse@raccicu.in", "Sister Lakshmi Narayana (ICU Nurse)", "nurse", racc_org, racc_main)
    _mk_user("reception@raccicu.in", "Swathi Reddy (Front Desk)", "receptionist", racc_org, racc_main)
    _mk_user("pharmacist@raccicu.in", "Mahesh Gupta (Chief Pharmacist)", "pharmacist", racc_org, racc_main)
    _mk_user("labtech@raccicu.in", "Kiran Kumar (Lab Technician)", "lab_technician", racc_org, racc_main)
    _mk_user("diagadmin@raccicu.in", "Dr. Sunitha Chowdary (Diagnostics Admin)", "diagnostic_admin", racc_org, racc_main)
    _mk_user("supplier@careflow.in", "Godavari MedTech Supplies", "medical_supplier", racc_org, None)
    _mk_user("accountant@raccicu.in", "Ramesh Naidu (Chief Accountant)", "accountant", racc_org, racc_main)
    _mk_user("hr@raccicu.in", "Divya Sri (HR Manager)", "hr_manager", racc_org, racc_main)
    driver_user = _mk_user("driver@raccicu.in", "Satyanarayana Raju (ALS Ambulance)", "ambulance_driver", racc_org, racc_main)
    patient_user = _mk_user("patient@raccicu.in", "Subba Rao K (Demo Patient)", "patient", racc_org, racc_main, lang="te")
    _mk_user("attendant@raccicu.in", "Srinivas K (Patient Attendant)", "patient_attendant", racc_org, racc_main)
    _mk_user("insurance@raccicu.in", "Priya Menon (Insurance Coordinator)", "insurance_coordinator", racc_org, racc_main)
    _mk_user("auditor@raccicu.in", "Vikramaditya S (Compliance Auditor)", "auditor", racc_org, racc_main)

    # Tenant 2 isolated user (belongs ONLY to Godavari Dental)
    _mk_user("dentist@godavaridental.in", "Dr. Harish Chandra (Dental Director)", "hospital_owner", dental_org, dental_main)

    # 7. Doctors & Employees
    doc_icu = Doctor(
        organization_id=racc_org.id, user_id=icu_doc_user.id, department_id=dept_icu.id,
        full_name="Dr. Raghava Krishnan", registration_no="APMC-44210",
        qualifications="MBBS, MD (Anaesthesiology), IDCCM", specialization="Critical Care Medicine",
        consultation_fee_inr=900, is_icu_specialist=True,
        availability_schedule={"mon_sat": ["09:00-14:00", "17:00-20:00"]},
    )
    doc_cardio = Doctor(
        organization_id=racc_org.id, user_id=doc_user.id, department_id=dept_cardio.id,
        full_name="Dr. Padmavathi Sharma", registration_no="APMC-38912",
        qualifications="MBBS, MD, DM (Cardiology)", specialization="Interventional Cardiology",
        consultation_fee_inr=800, is_icu_specialist=False,
        availability_schedule={"mon_sat": ["10:00-16:00"]},
    )
    doc_duty = Doctor(
        organization_id=racc_org.id, user_id=duty_doc_user.id, department_id=dept_er.id,
        full_name="Dr. Arjun Varma", registration_no="APMC-51004",
        qualifications="MBBS, MEM", specialization="Emergency Medicine",
        consultation_fee_inr=600, is_icu_specialist=False,
        availability_schedule={"shifts": ["24x7_rotational"]},
    )
    db.add_all([doc_icu, doc_cardio, doc_duty])

    emp_nurse = Employee(
        organization_id=racc_org.id, user_id=nurse_user.id, department_id=dept_icu.id, branch_id=racc_main.id,
        employee_code="RACC-EMP-101", full_name="Sister Lakshmi Narayana", designation="Senior ICU Nurse",
        base_salary_inr=42000, certifications=[{"name": "BLS/ACLS", "expires": "2027-06-30"}],
        joined_on=date(2023, 4, 15),
    )
    emp_driver = Employee(
        organization_id=racc_org.id, user_id=driver_user.id, department_id=dept_er.id, branch_id=racc_main.id,
        employee_code="RACC-EMP-205", full_name="Satyanarayana Raju", designation="ALS Ambulance Pilot",
        base_salary_inr=28000, certifications=[{"name": "Heavy Emergency Vehicle", "expires": "2028-01-15"}],
        joined_on=date(2024, 1, 10),
    )
    db.add_all([emp_nurse, emp_driver])
    db.flush()

    # 8. Wards & Beds
    ward_icu = Ward(organization_id=racc_org.id, branch_id=racc_main.id, department_id=dept_icu.id, name="MICU Floor 2", ward_type="icu", floor="2", daily_rate_inr=8500)
    ward_gen = Ward(organization_id=racc_org.id, branch_id=racc_main.id, department_id=dept_med.id, name="General Male/Female Ward", ward_type="general", floor="3", daily_rate_inr=2200)
    db.add_all([ward_icu, ward_gen])
    db.flush()

    beds_icu = [
        Bed(organization_id=racc_org.id, ward_id=ward_icu.id, bed_number=f"ICU-0{i}", bed_type="icu", status=("occupied" if i <= 2 else "available"), has_oxygen=True, has_ventilator=True)
        for i in range(1, 7)
    ]
    beds_gen = [
        Bed(organization_id=racc_org.id, ward_id=ward_gen.id, bed_number=f"GW-10{i}", bed_type="general", status=("occupied" if i == 1 else "available"), has_oxygen=True, has_ventilator=False)
        for i in range(1, 5)
    ]
    db.add_all(beds_icu + beds_gen)
    db.flush()

    # 9. Synthetic Patients (RACC + Godavari Dental for isolation testing)
    pat_1 = Patient(
        organization_id=racc_org.id, user_id=patient_user.id,
        mrn="RACC-2026-0001", qr_code_token="QR-RACC-0001-SYNTH",
        full_name="Subba Rao K (Synthetic Demo)", date_of_birth=date(1962, 8, 14),
        gender="male", blood_group="O+", phone="+91-90000-00001",
        address="Aryapuram, Rajahmundry", emergency_contact_name="Srinivas K", emergency_contact_phone="+91-90000-00002",
        sharing_preferences={"allow_attendant_updates": True, "whatsapp_reminders": True},
    )
    pat_2 = Patient(
        organization_id=racc_org.id, mrn="RACC-2026-0002", qr_code_token="QR-RACC-0002-SYNTH",
        full_name="Mangamma Devi P (Synthetic Demo)", date_of_birth=date(1955, 3, 22),
        gender="female", blood_group="B+", phone="+91-90000-00003",
        address="Innespeta, Rajahmundry", emergency_contact_name="Prakash P", emergency_contact_phone="+91-90000-00004",
    )
    pat_dental = Patient(
        organization_id=dental_org.id, mrn="GDC-2026-0001", qr_code_token="QR-GDC-0001-SYNTH",
        full_name="Raghavendra Rao M (Dental Demo)", date_of_birth=date(1988, 11, 5),
        gender="male", blood_group="A+", phone="+91-90000-00099",
    )
    db.add_all([pat_1, pat_2, pat_dental])
    db.flush()

    db.add_all([
        Allergy(organization_id=racc_org.id, patient_id=pat_1.id, allergen="Penicillin", reaction="Skin rash", severity="moderate"),
        PatientConsent(organization_id=racc_org.id, patient_id=pat_1.id, consent_type="treatment_and_communications", scope=["ehr_internal", "whatsapp_reminders"]),
        PatientMedicalRecord(
            organization_id=racc_org.id, patient_id=pat_1.id, author_doctor_id=doc_icu.id,
            record_type="icu_progress_note", title="MICU Day 2 Stabilisation Note (Synthetic)",
            clinical_summary="Synthetic demonstration record: Patient hemodynamically stable on low-flow nasal O2 2 L/min; vitals monitored q2h.",
            ai_draft=False, approved_by_doctor_id=doc_icu.id, approved_at=now,
        ),
    ])

    # 10. Admissions, Bed Assignments, ICU Records, Vitals, Nursing Tasks, Emergency & Ambulance
    adm_1 = Admission(
        organization_id=racc_org.id, patient_id=pat_1.id, attending_doctor_id=doc_icu.id,
        department_id=dept_icu.id, admission_type="icu", status="admitted",
        reason="Acute respiratory observation (synthetic demonstration case)",
    )
    adm_2 = Admission(
        organization_id=racc_org.id, patient_id=pat_2.id, attending_doctor_id=doc_cardio.id,
        department_id=dept_cardio.id, admission_type="icu", status="admitted",
        reason="Post-angiography ICU monitoring (synthetic demonstration case)",
    )
    db.add_all([adm_1, adm_2])
    db.flush()

    db.add_all([
        BedAssignment(organization_id=racc_org.id, bed_id=beds_icu[0].id, admission_id=adm_1.id),
        BedAssignment(organization_id=racc_org.id, bed_id=beds_icu[1].id, admission_id=adm_2.id),
        ICURecord(
            organization_id=racc_org.id, admission_id=adm_1.id, patient_id=pat_1.id,
            icu_doctor_id=doc_icu.id, assigned_nurse_id=emp_nurse.id,
            ventilator_mode="Non-invasive CPAP", oxygen_flow_lpm=2.5,
            fluid_intake_ml=1450, fluid_output_ml=1320,
            handover_notes="Morning shift handover: Stable oxygenation; continue hourly SpO2 checks.",
            alert_acknowledged=True, is_simulated_device_data=True,
        ),
        VitalSign(
            organization_id=racc_org.id, patient_id=pat_1.id, admission_id=adm_1.id,
            recorded_by_user_id=nurse_user.id, heart_rate_bpm=78, systolic_bp=124,
            diastolic_bp=78, spo2_percent=97.5, temperature_c=36.9, respiratory_rate=18,
            is_simulated=True,
        ),
        NursingTask(
            organization_id=racc_org.id, admission_id=adm_1.id, patient_id=pat_1.id,
            assigned_nurse_id=emp_nurse.id, title="Q2H Vitals & ABG Sample Check",
            instructions="Verify ABG electrolyte panel and update fluid chart.",
            due_at=now + timedelta(hours=1), status="pending",
        ),
        EmergencyCase(
            organization_id=racc_org.id, temporary_identifier="EMG-RACC-9001",
            triage_level="priority_yellow", chief_complaint="Chest discomfort brought by highway patrol (synthetic)",
            assigned_duty_doctor_id=doc_duty.id, payment_bypassed_for_care=True, status="active",
            timeline=[{"event": "Registered without payment block", "at": now.isoformat()}],
        ),
        Ambulance(
            organization_id=racc_org.id, vehicle_number="AP-05-CF-1081",
            driver_employee_id=emp_driver.id, equipment_level="ALS_ICU",
            availability_status="available", gps_consent_active=True,
            last_latitude=17.000538, last_longitude=81.804035,
        ),
    ])

    # 11. Appointments & Queues
    appt_1 = Appointment(
        organization_id=racc_org.id, patient_id=pat_1.id, doctor_id=doc_cardio.id,
        department_id=dept_cardio.id, appointment_type="online",
        slot_start=now + timedelta(hours=2), slot_end=now + timedelta(hours=2, minutes=20),
        reason="Cardiology follow-up review", status="confirmed",
    )
    db.add(appt_1)
    db.flush()
    db.add(
        QueueEntry(
            organization_id=racc_org.id, appointment_id=appt_1.id, department_id=dept_cardio.id,
            doctor_id=doc_cardio.id, token_number="CARD-014", public_display_code="C-014",
            priority_level=0, estimated_wait_minutes=12, status="waiting",
        )
    )

    # 12. Pharmacy, Medicines & FEFO Batches
    pharm = Pharmacy(organization_id=racc_org.id, branch_id=racc_main.id, name="RACC 24x7 Hospital Pharmacy", license_number="AP-RJY-DL-2024-88")
    db.add(pharm)
    db.flush()
    med_1 = Medicine(organization_id=racc_org.id, sku="MED-PCM-650", barcode="8901234500011", name="Paracetamol 650mg Tablet", generic_name="Acetaminophen", requires_prescription=False, gst_rate_percent=12.0, reorder_level=50)
    med_2 = Medicine(organization_id=racc_org.id, sku="MED-PIP-4500", barcode="8901234500028", name="Piperacillin + Tazobactam 4.5g Inj", generic_name="Piperacillin/Tazobactam", requires_prescription=True, gst_rate_percent=5.0, reorder_level=25)
    db.add_all([med_1, med_2])
    db.flush()
    db.add_all([
        MedicineBatch(organization_id=racc_org.id, pharmacy_id=pharm.id, medicine_id=med_1.id, batch_number="PCM-B2601", expiry_date=date.today() + timedelta(days=90), quantity_available=180, unit_mrp_inr=32.0),
        MedicineBatch(organization_id=racc_org.id, pharmacy_id=pharm.id, medicine_id=med_1.id, batch_number="PCM-B2602", expiry_date=date.today() + timedelta(days=365), quantity_available=400, unit_mrp_inr=34.0),
        MedicineBatch(organization_id=racc_org.id, pharmacy_id=pharm.id, medicine_id=med_2.id, batch_number="PIP-B2601", expiry_date=date.today() + timedelta(days=45), quantity_available=18, unit_mrp_inr=385.0),
    ])

    # 13. Diagnostic Lab, Tests, Orders, Supplier, Equipment
    lab = Laboratory(organization_id=racc_org.id, name="RACC Central Clinical Diagnostics", accreditation_no="NABL-DEMO-9012")
    db.add(lab)
    db.flush()
    test_cbc = DiagnosticTest(organization_id=racc_org.id, laboratory_id=lab.id, code="LAB-CBC", name="Complete Blood Count (CBC)", sample_type="EDTA Blood", price_inr=450, gst_rate_percent=0)
    test_trop = DiagnosticTest(organization_id=racc_org.id, laboratory_id=lab.id, code="LAB-TROP", name="High-Sensitivity Troponin I", sample_type="Serum", price_inr=1200, gst_rate_percent=0)
    db.add_all([test_cbc, test_trop])
    db.flush()
    db.add(DiagnosticOrder(organization_id=racc_org.id, laboratory_id=lab.id, patient_id=pat_1.id, test_id=test_cbc.id, ordering_doctor_id=doc_icu.id, status="sample_collected"))

    db.add_all([
        Supplier(organization_id=racc_org.id, name="Godavari MedTech & Pharma Distributors", gstin="37AABCG1234F1Z5", contact_email="orders@godavarimedtech-demo.in", rating=4.8),
        Equipment(organization_id=racc_org.id, department_id=dept_icu.id, asset_tag="RACC-VENT-01", name="Drager Evita V600 ICU Ventilator", equipment_type="ventilator", next_maintenance_date=date.today() + timedelta(days=30)),
    ])

    # 14. Billing Invoice & Ledger
    inv = Invoice(
        organization_id=racc_org.id, patient_id=pat_1.id, invoice_number="INV-RACC-2026-0001",
        invoice_type="icu", subtotal_inr=17000, tax_inr=0, discount_inr=0, total_inr=17000, paid_inr=10000, status="partially_paid",
    )
    db.add(inv)
    db.flush()
    db.add_all([
        InvoiceItem(organization_id=racc_org.id, invoice_id=inv.id, description="MICU Bed & Monitoring (2 Days)", category="icu_stay", quantity=2, unit_price_inr=8500, tax_rate_percent=0, line_total_inr=17000),
        FinancialLedger(organization_id=racc_org.id, invoice_id=inv.id, entry_type="credit", account_head="ICU Revenue Receivable", amount_inr=17000, reference="INV-RACC-2026-0001"),
        FinancialLedger(organization_id=racc_org.id, invoice_id=inv.id, entry_type="credit", account_head="Patient Advance Cash/UPI", amount_inr=10000, reference="ADV-RACC-0001"),
    ])

    policy = InsurancePolicy(organization_id=racc_org.id, patient_id=pat_1.id, insurer_name="Star Health & Allied Insurance (Demo)", policy_number="SH-RJY-882910", sum_insured_inr=500000)
    db.add(policy)
    db.flush()
    db.add(InsuranceClaim(organization_id=racc_org.id, policy_id=policy.id, invoice_id=inv.id, claim_amount_inr=17000, preauth_approved=True, status="submitted"))

    # 15. Knowledge Base SOPs & Notifications & Audit
    db.add_all([
        KnowledgeBaseEntry(
            organization_id=racc_org.id, title="RACC ICU Visiting & Handover SOP v1",
            category="hospital_policy", version=1,
            chunk_text="ICU visiting hours at RACC ICU Hospital Rajahmundry are 11:00-12:00 and 17:00-18:00. Only one authorized attendant with a visitor badge may enter after hand hygiene.",
        ),
        KnowledgeBaseEntry(
            organization_id=racc_org.id, title="Emergency Triage Zero-Barrier Policy",
            category="sop", version=1,
            chunk_text="All emergency arrivals receive immediate clinical triage and temporary EMG identifier without waiting for advance billing or insurance verification.",
        ),
        Notification(
            organization_id=racc_org.id, user_id=patient_user.id, channel="in_app",
            title="Upcoming Cardiology Review", safe_preview="Your scheduled consultation at RACC Hospital is confirmed. Please check token C-014.",
        ),
        AuditLog(
            organization_id=racc_org.id, actor_user_id=super_admin.id, actor_role="platform_super_admin",
            action="tenant.seeded", resource_type="organization", resource_id=str(racc_org.id),
            details={"note": "Synthetic demonstration seed initialized for RACC ICU Hospital, Rajahmundry"},
        ),
    ])

    db.commit()
    return {"seeded": True, "racc_org_id": str(racc_org.id), "dental_org_id": str(dental_org.id)}
