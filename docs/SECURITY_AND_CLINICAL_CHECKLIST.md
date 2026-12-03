# CareFlow — Security, Privacy & Clinical Validation Checklist

> **Notice**: CareFlow is a demonstration software platform. Do NOT deploy to live hospital operations without completing independent cybersecurity penetration testing, clinical safety sign-off, and legal/DPDP/ABDM compliance review.

## 1. Multi-Tenant & Access Control Verification
- [x] Zero-trust tenant resolution validates `organization_memberships` for every `X-Organization-Id` request (`backend/app/middleware/tenant.py`).
- [x] Unauthorized cross-tenant attempts return `403 Forbidden` and emit a `SecurityEvent` (`unauthorized_tenant_access`).
- [x] PostgreSQL Row-Level Security policies defined for all 56 tenant-scoped tables (`migrations/versions/0001_initial_schema.py`, `infrastructure/postgres/init.sql`).
- [x] Platform Super Admin explicitly blocked from unrestricted PHI access (`patient_medical_records`, `icu_records`, `prescriptions`, `diagnostic_reports`).
- [ ] **Pre-Production Gate**: Enable `FIREBASE_PROJECT_ID` and enforce MFA on all privileged hospital/platform accounts.

## 2. Clinical & AI Safety Controls
- [x] AI outputs labeled as drafts requiring clinician approval (`ai_draft=true` / `ApprovalRequest`).
- [x] Emergency intake bypasses payment checks (`payment_bypassed_for_care=true`).
- [x] Simulated ICU telemetry explicitly labeled (`is_simulated=true`, `ai_control_allowed=false`).
- [x] Prompt injection guardrails sanitize untrusted RAG documents and block instruction overrides.
- [x] Multilingual (EN/TE/HI) emergency keyword detector immediately escalates to Emergency Coordination notice.
- [x] Experimental Computer Vision intake module rejects unsupported MIME types / >10MB uploads and flags outputs as unvalidated.
- [ ] **Pre-Production Gate**: Clinical Safety Officer review of all triage banners, FEFO pharmacy rules, and LIMS report verification workflows.

## 3. Financial & Data Integrity
- [x] Deterministic multi-rate GST invoice math executed in backend Python/SQLAlchemy (never via LLM).
- [x] Razorpay webhook HMAC-SHA256 verification + `idempotency_key` unique constraint prevents duplicate ledger entries.
- [x] Append-only `financial_ledger`, `inventory_transactions`, `audit_logs`, and `security_events` protected by DB triggers in PostgreSQL.
- [ ] **Pre-Production Gate**: Verify automated daily `scripts/backup_db.sh` and periodic `scripts/restore_db.sh` drill in staging.
