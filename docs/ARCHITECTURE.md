# CareFlow — System Architecture & Multi-Agent Design

> **CareFlow** is a multi-tenant healthcare management and automation SaaS platform supporting multispeciality hospitals, ICU/emergency hospitals, private clinics, dental clinics, eye hospitals, independent pharmacies, diagnostic laboratories, medical suppliers, and ambulance providers.
> Initial illustrative tenant: **RACC ICU Hospital, Rajahmundry** (synthetic demonstration data only).

---

## 1. High-Level System Architecture

```mermaid
flowchart TB
    subgraph Clients["Client Channels"]
        Web["Next.js + TypeScript Web App\n(Role-Based Dashboards + R3F Landing)"]
        Mobile["Flutter Mobile App\n(Patient / Doctor / Staff)"]
        Public["Public Queue Display & QR Scanner"]
    end

    subgraph Edge["Edge & Gateway"]
        Nginx["Nginx Reverse Proxy\n(TLS 1.3, Rate Limiting, Security Headers)"]
    end

    subgraph AppTier["Backend & Real-Time Services (FastAPI + Python 3.12)"]
        API["FastAPI REST + OpenAPI v1"]
        WS["WebSocket / SSE Hub\n(Live Queues, ICU Alerts, Approvals)"]
        TenantMW["Tenant & Auth Middleware\n(Firebase JWT / Dev JWT + Membership Check + PG RLS Context)"]
        Worker["Celery / Background Workers\n(Notifications, Billing, Reports, Reminders)"]
    end

    subgraph AIEngine["Agentic AI Engine (LangGraph + Multi-Provider Routing)"]
        Sup["Supervisor Agent\n(Intent Routing, RBAC, Approval Gates)"]
        Agents["14 Specialized Healthcare Agents\n(Reception, Appointment, Patient Support, Clinical Docs,\nEmergency, ICU, Pharmacy, Diagnostic, Billing,\nInsurance, Procurement, HR, Analytics, Compliance)"]
        Guard["Guardrails & Prompt-Injection Defense\n(PII Redaction, Tool Allowlists, HITL Approvals)"]
        RAG["Tenant-Isolated RAG Pipeline\n(Untrusted Doc Sandboxing + Citations)"]
    end

    subgraph Automation["Workflow & Messaging Integrations"]
        N8N["n8n Workflow Engine\n(Idempotent Webhooks & Schedules)"]
        Comms["WhatsApp Business / SMS / Email / FCM"]
        Pay["Razorpay Gateway\n(HMAC Signature + Idempotent Webhooks)"]
        Health["ABDM / HL7-FHIR / DICOM Adapters\n(Optional, Explicitly Gated)"]
    end

    subgraph DataTier["Private Data & Storage Layer"]
        PG[("PostgreSQL 16 + pgvector\nRow-Level Security (RLS)\nAppend-Only Audit & Ledger")]
        Redis[("Redis 7\nCache, Queues, Rate Limits, Short-lived Locks")]
        S3[("MinIO / S3 Private Object Storage\nEncrypted Medical Docs & Reports")]
    end

    Clients --> Nginx
    Nginx --> API
    Nginx --> WS
    API --> TenantMW
    WS --> TenantMW
    TenantMW --> PG
    API --> Redis
    API --> S3
    API --> Sup
    Sup --> Agents
    Agents --> Guard
    Agents --> RAG
    RAG --> PG
    API --> Worker
    Worker --> Redis
    Worker --> PG
    Worker --> N8N
    Worker --> Comms
    API --> Pay
    API --> Health
```

---

## 2. Multi-Tenant Isolation & Security Architecture

CareFlow enforces defense-in-depth tenant isolation across every layer:

1. **Identity Verification (`Firebase Authentication` + Local JWT Dev Mode)**:
   - Every authenticated request carries a Bearer token verified server-side.
   - A `user` can belong to one or more `organizations` via `organization_memberships` (`user_id`, `organization_id`, `role_id`, `branch_id`, `is_active`).
   - **Zero-Trust Tenant Resolution**: The backend *never* trusts a client-supplied `X-Organization-Id` or `organization_id` parameter on its own. It verifies an active `organization_memberships` row linking the authenticated `user_id` to the requested `organization_id`.
2. **PostgreSQL Row-Level Security (RLS)**:
   - Every tenant-scoped table includes `organization_id UUID NOT NULL REFERENCES organizations(id)`.
   - Before executing tenant queries, the repository session sets `SET LOCAL app.current_organization_id = '<uuid>'` and `SET LOCAL app.is_super_admin = 'false'`.
   - RLS policies enforce `organization_id = current_setting('app.current_organization_id', true)::uuid`.
3. **Controlled Super Admin Support Access**:
   - Platform Super Admins manage organizations, subscriptions, pricing, AI provider quotas, and system health.
   - Super Admins **do not** have unrestricted access to clinical patient records (`patients`, `patient_medical_records`, `icu_records`, `prescriptions`, `diagnostic_reports`).
   - Any support inspection requires an explicit `approval_request` / support ticket with justification, time-bound expiry, and immutable `audit_logs` entries.
4. **Consent-Aware Cross-Organization Record Sharing**:
   - Inter-organization sharing (e.g., referral from clinic to RACC ICU Hospital or external diagnostic lab) is governed by `patient_consents` with explicit `patient_id`, `source_organization_id`, `target_organization_id`, `scope`, `expires_at`, and `revoked_at`.
5. **Immutable Financial & Audit Records**:
   - `audit_logs`, `security_events`, `financial_ledger`, and `inventory_transactions` are append-only; updates and deletes are blocked at both application service and DB trigger/policy layers.

---

## 3. Role-Based Access Control (20 Core Roles + Custom Roles)

| # | Role Key | Scope | Primary Workspace |
|---|----------|-------|-------------------|
| 1 | `platform_super_admin` | Platform | SaaS admin, billing plans, org approvals, AI usage, security events (no unrestricted PHI) |
| 2 | `hospital_owner` | Organization | Executive KPIs, P&L, branches, approvals, settings |
| 3 | `hospital_admin` | Organization | Hospital ERP, staff, beds, OPD/IPD, procurement |
| 4 | `department_admin` | Department | Department schedules, doctors, queues, equipment |
| 5 | `doctor` | Clinical | OPD/IPD patients, clinical notes, e-prescriptions, lab orders, AI draft review |
| 6 | `duty_doctor` | Clinical / ER | Triage, emergency intake, ward rounds, transfers |
| 7 | `icu_doctor` | Critical Care | ICU beds, vitals, ventilator/O2 logs, ICU orders, handovers |
| 8 | `nurse` | Ward / ICU | Assigned patients, MAR, vitals, fluid I/O, nursing tasks, shift handovers |
| 9 | `receptionist` | Front Desk | Registration, QR patient IDs, walk-in/online tokens, queue priority requests |
| 10 | `pharmacist` | Pharmacy | Barcode/QR dispensing, FEFO batches, POS GST billing, stock & expiry |
| 11 | `lab_technician` | Lab | Sample barcodes, processing status, draft reports, QC records |
| 12 | `diagnostic_admin` | Lab | Test catalogue, packages, home collection, report verification oversight |
| 13 | `medical_supplier` | B2B Portal | Product catalogue, quotations, PO fulfillment, GRN, invoices |
| 14 | `accountant` | Finance | OPD/IPD/ICU/Pharmacy ledgers, daily cash close, refunds, P&L, Razorpay |
| 15 | `hr_manager` | HR | Staff onboarding, shifts, attendance, leave, payroll, certification alerts |
| 16 | `ambulance_driver` | Fleet | Dispatch requests, consented GPS telemetry, trip status, vehicle checks |
| 17 | `patient` | Portal / Mobile | Profile, QR card, appointments, approved reports, medicine orders, payments |
| 18 | `patient_attendant` | Portal / Mobile | Consent-scoped view of patient updates, bills, family communications |
| 19 | `insurance_coordinator` | Insurance | Eligibility, pre-auth, cashless requests, claims, rejections, settlements |
| 20 | `auditor` | Compliance | Read-only audit trails, ledger inspection, consent logs, compliance checklists |

Granular permissions follow `<resource>:<action>` (`read`, `create`, `update`, `approve`, `export`, `delete`) and can be customized per organization in `roles` + `permissions`.

---

## 4. LangGraph Multi-Agent Architecture & Approval Gates

```mermaid
flowchart LR
    User["User / Staff / Patient Input\n(Text / Voice: EN, TE, HI)"] --> GuardIn["Input Guardrails\n(Injection Check, Emergency Detector, PII Masking)"]
    GuardIn -->|Emergency Keyword / Red Flag| EmgAgent["Emergency Coordination Agent\n(Immediate Escalation Banner + Staff Alert)"]
    GuardIn -->|Standard Request| Sup["Supervisor Agent\n(Intent Classification + Role Permission Check)"]

    Sup --> Rec["Reception Agent"]
    Sup --> Appt["Appointment Agent"]
    Sup --> Pat["Patient Support Agent"]
    Sup --> Clin["Clinical Docs Agent"]
    Sup --> ICU["ICU Workflow Agent"]
    Sup --> Pharm["Pharmacy Agent"]
    Sup --> Diag["Diagnostic Agent"]
    Sup --> Bill["Billing Agent"]
    Sup --> Ins["Insurance Agent"]
    Sup --> Proc["Procurement Agent"]
    Sup --> HR["HR Agent"]
    Sup --> Ana["Analytics Agent"]
    Sup --> Comp["Compliance Agent"]

    Clin & Bill & Ins & Proc & Pharm --> Gate{"Human-in-the-Loop\nApproval Gate?"}
    Gate -->|Yes: Clinical / Financial / External| HITL["Create approval_requests Row\nCheckpoint Graph State\nNotify Authorized Role"]
    HITL -->|Approved| Exec["Deterministic Backend Service\n(DB Transaction + Audit Log)"]
    Gate -->|No: Read-only / Safe Draft| Out["Consolidated Grounded Response\n(Citations + Safety Disclaimers)"]
    Exec --> Out
```

### Hard Clinical & Safety Boundaries
- **No autonomous diagnosis or prescribing**: AI produces drafts labeled `DRAFT — REQUIRES CLINICIAN APPROVAL`.
- **No autonomous life-support or device control**: ICU device panels are strictly read-only/manual-ack; simulated device streams carry explicit `SIMULATED DATA — NOT LIVE PATIENT TELEMETRY` labels.
- **Deterministic financial & stock math**: Billing totals, GST splits, and FEFO batch deductions execute in deterministic Python/SQLAlchemy transactions, never via LLM arithmetic.
- **No payment gating on emergency care**: Emergency registration bypasses payment checks and creates an immediate temporary identifier (`EMG-...`).

---

## 5. Technology Versions & Standards

| Layer | Technology | Target Version |
|-------|------------|----------------|
| Frontend | Next.js (App Router), React, TypeScript | Next.js `15.x`/`16.x`, React `19.x`, TypeScript `5.x` |
| Styling & UI | Tailwind CSS, shadcn/ui patterns, Framer Motion, Recharts, React Three Fiber | Tailwind `4.x`, Lucide icons, Zod, RHF, TanStack Query `5.x`, Zustand `5.x` |
| Backend | Python, FastAPI, SQLAlchemy, Alembic, Pydantic | Python `3.12`, FastAPI `0.115+`, SQLAlchemy `2.0+`, Alembic `1.14+`, Pydantic `2.x` |
| Database | PostgreSQL + `pgvector`, Redis | PostgreSQL `16` (`pgvector:pg16`), Redis `7` |
| AI Engine | LangGraph, LangChain, OpenAI / Anthropic / Groq SDKs | LangGraph `0.2+`, LangChain `0.3+` |
| Mobile | Flutter (Material 3) + `flutter_secure_storage` | Flutter `3.24+` / Dart `3.5+` |
| Infra | Docker, Docker Compose, Nginx, Prometheus/Health endpoints | Compose v2 |
