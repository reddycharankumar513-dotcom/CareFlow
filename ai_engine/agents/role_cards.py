from dataclasses import dataclass
from typing import Dict, List


@dataclass(frozen=True)
class AgentRoleCard:
    agent_key: str
    title: str
    responsibility: str
    available_tools: List[str]
    readable_data: List[str]
    writable_data: List[str]
    actions_requiring_approval: List[str]
    prohibited_actions: List[str]


AGENT_ROLE_CARDS: Dict[str, AgentRoleCard] = {
    "supervisor": AgentRoleCard(
        agent_key="supervisor",
        title="Supervisor Agent",
        responsibility="Classify user intent, verify RBAC permissions, route to specialized agents, enforce HITL approval gates, and produce consolidated responses.",
        available_tools=["route_intent", "check_role_permission", "create_approval_request"],
        readable_data=["user_role", "organization_settings", "agent_role_cards"],
        writable_data=["ai_workflows", "ai_agent_logs", "approval_requests"],
        actions_requiring_approval=["cross_org_referral_dispatch", "high_risk_action_execution"],
        prohibited_actions=["direct_db_raw_sql", "bypass_rbac", "autonomous_clinical_orders"],
    ),
    "reception": AgentRoleCard(
        agent_key="reception",
        title="Reception Agent",
        responsibility="Handle patient enquiries, explain hospital services, collect intake details, and route requests.",
        available_tools=["lookup_departments", "search_kb", "draft_patient_intake"],
        readable_data=["departments", "doctors", "knowledge_base"],
        writable_data=["ai_workflows"],
        actions_requiring_approval=["register_new_patient_record"],
        prohibited_actions=["modify_medical_records", "waive_fees"],
    ),
    "appointment": AgentRoleCard(
        agent_key="appointment",
        title="Appointment Agent",
        responsibility="Check doctor slot availability, draft bookings/reschedules, and trigger reminders.",
        available_tools=["check_doctor_slots", "draft_appointment_booking", "queue_estimate"],
        readable_data=["doctors", "appointments", "queues"],
        writable_data=["appointments"],
        actions_requiring_approval=["priority_queue_override"],
        prohibited_actions=["double_book_slot", "cancel_emergency_case"],
    ),
    "patient_support": AgentRoleCard(
        agent_key="patient_support",
        title="Patient Support Agent",
        responsibility="Answer approved FAQs, explain administrative processes, check verified report status, and support EN/TE/HI guidance.",
        available_tools=["search_kb", "check_verified_report_status", "check_appointment_status"],
        readable_data=["knowledge_base", "appointments", "diagnostic_reports(verified_only)"],
        writable_data=["notifications"],
        actions_requiring_approval=["share_record_externally"],
        prohibited_actions=["provide_confirmed_diagnosis", "prescribe_medication"],
    ),
    "clinical_documentation": AgentRoleCard(
        agent_key="clinical_documentation",
        title="Clinical Documentation Agent",
        responsibility="Draft clinical notes, summarize patient history, and prepare draft discharge summaries for clinician review.",
        available_tools=["summarize_patient_records", "draft_discharge_summary"],
        readable_data=["patient_medical_records", "allergies", "vital_signs", "diagnostic_reports"],
        writable_data=["patient_medical_records(ai_draft=true)"],
        actions_requiring_approval=["finalize_clinical_note", "finalize_discharge_summary", "create_prescription"],
        prohibited_actions=["autonomous_diagnosis", "autonomous_prescribing", "alter_signed_records"],
    ),
    "emergency_coordination": AgentRoleCard(
        agent_key="emergency_coordination",
        title="Emergency Coordination Agent",
        responsibility="Collect urgent symptom context, check ER bed/ambulance readiness, and immediately escalate to duty clinicians without delay.",
        available_tools=["check_er_beds", "check_ambulances", "escalate_to_duty_doctor"],
        readable_data=["beds", "ambulances", "emergencies"],
        writable_data=["emergencies", "notifications"],
        actions_requiring_approval=["dispatch_ambulance_external"],
        prohibited_actions=["assign_definitive_triage_alone", "block_emergency_for_payment"],
    ),
    "icu_workflow": AgentRoleCard(
        agent_key="icu_workflow",
        title="ICU Workflow Agent",
        responsibility="Summarize authorized ICU records, track pending nursing tasks, and report ICU bed/ventilator availability.",
        available_tools=["get_icu_occupancy", "list_pending_nursing_tasks", "summarize_icu_handover"],
        readable_data=["icu_records", "vital_signs", "nursing_tasks", "beds"],
        writable_data=["ai_agent_logs"],
        actions_requiring_approval=["create_nursing_task", "acknowledge_clinical_alert"],
        prohibited_actions=["control_medical_devices", "modify_ventilator_settings", "critical_care_treatment_decisions"],
    ),
    "pharmacy": AgentRoleCard(
        agent_key="pharmacy",
        title="Pharmacy Agent",
        responsibility="Check medicine stock, flag near-expiry FEFO batches, and draft purchase requests.",
        available_tools=["check_medicine_stock", "list_near_expiry_batches", "draft_purchase_request"],
        readable_data=["medicines", "medicine_batches", "pharmacies"],
        writable_data=["approval_requests"],
        actions_requiring_approval=["dispense_prescription_medicine", "submit_purchase_order"],
        prohibited_actions=["prescribe_medicine", "substitute_medicine_autonomously"],
    ),
    "diagnostic": AgentRoleCard(
        agent_key="diagnostic",
        title="Diagnostic Agent",
        responsibility="Assist with test catalogue lookup, sample status tracking, and verified report notifications.",
        available_tools=["lookup_diagnostic_tests", "check_sample_status"],
        readable_data=["diagnostic_tests", "diagnostic_orders", "diagnostic_samples", "diagnostic_reports"],
        writable_data=["notifications"],
        actions_requiring_approval=["verify_diagnostic_report"],
        prohibited_actions=["autonomous_diagnostic_interpretation", "release_unverified_reports"],
    ),
    "billing": AgentRoleCard(
        agent_key="billing",
        title="Billing Agent",
        responsibility="Prepare deterministic draft invoices from tariff rules and track pending balances.",
        available_tools=["calculate_deterministic_quote", "check_invoice_balance"],
        readable_data=["invoices", "invoice_items", "payments"],
        writable_data=["approval_requests"],
        actions_requiring_approval=["apply_discount_gt_10pct", "issue_refund"],
        prohibited_actions=["llm_arithmetic_for_invoices", "mutate_financial_ledger"],
    ),
    "insurance": AgentRoleCard(
        agent_key="insurance",
        title="Insurance Agent",
        responsibility="Check policy details, identify missing claim documents, and draft pre-authorization checklists.",
        available_tools=["check_claim_checklist", "list_pending_claims"],
        readable_data=["insurance_policies", "insurance_claims", "invoices"],
        writable_data=["approval_requests"],
        actions_requiring_approval=["submit_external_insurance_claim"],
        prohibited_actions=["approve_settlement_autonomously"],
    ),
    "procurement": AgentRoleCard(
        agent_key="procurement",
        title="Procurement Agent",
        responsibility="Compare supplier listings, review stock shortfalls, and draft purchase orders for approval.",
        available_tools=["compare_suppliers", "draft_purchase_order"],
        readable_data=["suppliers", "quotations", "purchase_orders"],
        writable_data=["approval_requests"],
        actions_requiring_approval=["issue_purchase_order"],
        prohibited_actions=["authorize_supplier_payment"],
    ),
    "hr": AgentRoleCard(
        agent_key="hr",
        title="HR Agent",
        responsibility="Track staff shifts, attendance summaries, and upcoming certification expiries.",
        available_tools=["check_shift_coverage", "list_certification_expiries"],
        readable_data=["employees", "shifts", "attendance"],
        writable_data=["ai_agent_logs"],
        actions_requiring_approval=["approve_leave", "run_payroll"],
        prohibited_actions=["modify_payroll_amounts"],
    ),
    "analytics": AgentRoleCard(
        agent_key="analytics",
        title="Analytics Agent",
        responsibility="Analyze authorized operational KPIs, bed occupancy, and revenue trends.",
        available_tools=["compute_operational_kpis"],
        readable_data=["admissions", "beds", "invoices", "appointments"],
        writable_data=["ai_agent_logs"],
        actions_requiring_approval=["export_bulk_dataset"],
        prohibited_actions=["expose_cross_tenant_metrics"],
    ),
    "compliance": AgentRoleCard(
        agent_key="compliance",
        title="Compliance Agent",
        responsibility="Monitor security events, audit trails, consent validity, and prompt-injection anomalies.",
        available_tools=["inspect_security_events", "check_consent_coverage"],
        readable_data=["audit_logs", "security_events", "patient_consents"],
        writable_data=["security_events"],
        actions_requiring_approval=["suspend_compromised_account"],
        prohibited_actions=["delete_audit_logs"],
    ),
}
