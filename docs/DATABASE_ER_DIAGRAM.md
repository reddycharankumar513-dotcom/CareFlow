# CareFlow — Normalized Database Schema & ER Diagram

All tenant-scoped tables include `organization_id` (UUID FK to `organizations.id`), `created_at`, `updated_at`, and `status` / lifecycle fields, enforced via PostgreSQL Row-Level Security (RLS).

## 1. Entity-Relationship Diagram

```mermaid
erDiagram
    organizations ||--o{ branches : "has"
    organizations ||--o{ organization_memberships : "has"
    organizations ||--o{ roles : "defines"
    organizations ||--o{ subscriptions : "subscribes"
    subscription_plans ||--o{ subscriptions : "governs"

    users ||--o{ organization_memberships : "belongs_to"
    roles ||--o{ organization_memberships : "assigned"
    roles ||--o{ role_permissions : "grants"
    permissions ||--o{ role_permissions : "mapped"

    organizations ||--o{ departments : "contains"
    departments ||--o{ doctors : "employs"
    departments ||--o{ employees : "employs"
    departments ||--o{ wards : "manages"

    wards ||--o{ beds : "contains"
    beds ||--o{ bed_assignments : "allocated"
    patients ||--o{ admissions : "admitted"
    admissions ||--o{ bed_assignments : "uses"

    organizations ||--o{ patients : "registers"
    patients ||--o{ patient_consents : "grants"
    patients ||--o{ patient_medical_records : "owns"
    patients ||--o{ allergies : "has"
    patients ||--o{ appointments : "books"
    doctors ||--o{ appointments : "attends"
    appointments ||--o| queues : "generates"

    admissions ||--o{ icu_records : "tracks"
    patients ||--o{ vital_signs : "measured"
    admissions ||--o{ nursing_tasks : "requires"
    patients ||--o{ emergencies : "triaged"
    organizations ||--o{ ambulances : "operates"
    admissions ||--o{ surgeries : "schedules"

    doctors ||--o{ prescriptions : "writes"
    patients ||--o{ prescriptions : "receives"
    prescriptions ||--o{ prescription_items : "contains"

    organizations ||--o{ pharmacies : "operates"
    pharmacies ||--o{ medicine_batches : "stocks"
    medicines ||--o{ medicine_batches : "instantiated_as"
    medicine_batches ||--o{ inventory_transactions : "ledger"
    pharmacies ||--o{ pharmacy_orders : "fulfills"

    organizations ||--o{ laboratories : "operates"
    laboratories ||--o{ diagnostic_tests : "offers"
    patients ||--o{ diagnostic_orders : "requests"
    diagnostic_orders ||--o{ diagnostic_samples : "collects"
    diagnostic_orders ||--o{ diagnostic_reports : "produces"

    organizations ||--o{ suppliers : "partners"
    suppliers ||--o{ quotations : "submits"
    suppliers ||--o{ purchase_orders : "receives"
    purchase_orders ||--o{ goods_receipts : "verified_by"

    patients ||--o{ invoices : "billed"
    invoices ||--o{ invoice_items : "line_items"
    invoices ||--o{ payments : "paid_via"
    payments ||--o{ refunds : "refunded_via"
    invoices ||--o{ financial_ledger : "posts_to"

    patients ||--o{ insurance_policies : "covered_by"
    insurance_policies ||--o{ insurance_claims : "files"

    departments ||--o{ equipment : "owns"
    equipment ||--o{ maintenance_records : "serviced_by"

    employees ||--o{ shifts : "scheduled"
    employees ||--o{ attendance : "logs"
    employees ||--o{ payroll : "paid"

    organizations ||--o{ notifications : "dispatches"
    organizations ||--o{ documents : "stores"
    organizations ||--o{ knowledge_base : "indexes"
    organizations ||--o{ ai_workflows : "runs"
    ai_workflows ||--o{ ai_agent_logs : "traces"
    ai_workflows ||--o{ approval_requests : "gates"
    organizations ||--o{ audit_logs : "records"
    organizations ||--o{ security_events : "monitors"
```

---

## 2. Core Table Domains (55+ Normalized Tables)

1. **Multi-Tenancy, IAM & SaaS Billing**:
   - `organizations`, `branches`, `users`, `organization_memberships`, `roles`, `permissions`, `role_permissions`, `subscription_plans`, `subscriptions`
2. **Hospital Structure & Staff**:
   - `departments`, `doctors`, `employees`, `shifts`, `attendance`, `payroll`, `equipment`, `maintenance_records`
3. **Patient Journey & Clinical**:
   - `patients`, `patient_consents`, `patient_medical_records`, `allergies`, `appointments`, `queues`, `admissions`, `wards`, `beds`, `bed_assignments`, `prescriptions`, `prescription_items`
4. **Critical Care, Emergency, OT & Fleet**:
   - `icu_records`, `vital_signs`, `nursing_tasks`, `emergencies`, `ambulances`, `surgeries`
5. **Pharmacy & Procurement**:
   - `pharmacies`, `medicines`, `medicine_batches`, `inventory_transactions`, `pharmacy_orders`, `suppliers`, `quotations`, `purchase_orders`, `goods_receipts`
6. **Diagnostic Laboratories**:
   - `laboratories`, `diagnostic_tests`, `diagnostic_orders`, `diagnostic_samples`, `diagnostic_reports`
7. **Finance, Insurance & Ledgers**:
   - `invoices`, `invoice_items`, `payments`, `refunds`, `financial_ledger`, `insurance_policies`, `insurance_claims`
8. **AI, RAG, Approvals, Comms & Security**:
   - `notifications`, `documents`, `knowledge_base` (`VECTOR(1536)` via `pgvector`), `ai_workflows`, `ai_agent_logs`, `approval_requests`, `audit_logs`, `security_events`

---

## 3. PostgreSQL Row-Level Security (RLS) & Immutability

- **RLS Policy Pattern**:
  ```sql
  ALTER TABLE patients ENABLE ROW LEVEL SECURITY;
  ALTER TABLE patients FORCE ROW LEVEL SECURITY;
  CREATE POLICY tenant_isolation_patients ON patients
      USING (organization_id = NULLIF(current_setting('app.current_organization_id', true), '')::uuid);
  ```
- **Unique & Concurrency Constraints**:
  - `appointments`: partial unique index on `(doctor_id, slot_start)` where `status NOT IN ('cancelled', 'no_show')` prevents double booking at the database level.
  - `bed_assignments`: partial unique index on `(bed_id)` where `released_at IS NULL` prevents two active admissions on the same bed.
  - `payments`: unique index on `(organization_id, idempotency_key)` prevents duplicate financial postings from retried Razorpay webhooks.
- **Append-Only Tables**:
  - `audit_logs`, `security_events`, `financial_ledger`, and `inventory_transactions` have database-level `BEFORE UPDATE OR DELETE` trigger protections raising an exception to guarantee immutability.
