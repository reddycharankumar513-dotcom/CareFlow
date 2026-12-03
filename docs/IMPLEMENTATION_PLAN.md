# CareFlow — Implementation Plan & Architecture Roadmap

## Phased Execution Plan

| Phase | Scope | Verification Gate |
|-------|-------|-------------------|
| **Phase 1 — Foundation** | Repo scaffold, PostgreSQL + pgvector + Redis Docker setup, SQLAlchemy 2.0 core models & Alembic migrations, Firebase/JWT auth, RBAC (20 roles), zero-trust tenant middleware + PG RLS, Next.js UI shell, RACC ICU Hospital seed data | Backend health, DB migration, auth login/me, cross-tenant isolation pytest suite, Next.js production build |
| **Phase 2 — Hospital ERP** | Branches, departments, doctors, staff, patient registration + QR IDs, consents, EHR/allergies, transactional appointment & token queue engine, OPD/IPD admissions, ward & interactive bed floor map | Double-booking prevention test, single-active-bed constraint test, OPD-to-IPD admission API & UI verification |
| **Phase 3 — Critical Care** | ICU bed dashboard, vitals, fluid I/O, MAR, ventilator/O2 tracking, clinician alert ack, simulated telemetry labeling, zero-payment-block emergency triage, ambulance dispatch & consented GPS, nursing tasks/handover, OT scheduling & checklists | Emergency bypass test, bed transfer atomicity test, OT checklist gating test |
| **Phase 4 — Ecosystem** | Pharmacy ERP, FEFO batch dispensing + barcode/QR scan, POS GST billing, patient medicine marketplace, LIMS (test catalogue, barcode sample lifecycle, verified PDF reports), B2B supplier portal, quotations, POs, GRN | FEFO batch deduction test, inventory ledger immutability test, LIMS verification workflow test |
| **Phase 5 — Finance & SaaS** | Deterministic OPD/IPD/ICU/Pharmacy/Lab billing, multi-rate tax rules, partial/advance payments, refunds, append-only `financial_ledger`, daily cash close, P&L, Razorpay HMAC webhook + idempotency, insurance pre-auth/claims, HR/shifts/attendance/payroll, SaaS plans & Super Admin dashboard | Razorpay webhook idempotency test, ledger balance & immutability test, super-admin PHI access restriction test |
| **Phase 6 — Agentic AI** | Model router (OpenAI/Anthropic/Groq + deterministic fallback), LangGraph Supervisor + 14 specialized agents + role cards + TypedDict state + checkpoints, HITL approval queue, multilingual assistant (EN/TE/HI), CV experimental imaging intake, pgvector RAG with prompt-injection defenses | Prompt-injection guardrail tests, approval-gate checkpoint/resume tests, clinical safety boundary tests |
| **Phase 7 — Automation** | Celery/background jobs, n8n workflow definitions (JSON exports + webhook triggers), WhatsApp/SMS/Email/FCM template engine with consent & PHI-safe previews, scheduled reports, low-stock & expiry alerts | Idempotent workflow replay tests, notification PHI-redaction tests |
| **Phase 8 — Mobile** | Flutter multi-role mobile app (Patient, Doctor, Staff) with encrypted local storage (`flutter_secure_storage`), QR scanner, appointments, reports, medicine ordering, AI chat | Static analysis & API contract alignment verification |
| **Phase 9 — Security & Testing** | Comprehensive pytest suite (unit, integration, tenant isolation, RBAC, financial idempotency, AI safety evals), rate limiting, security headers, upload validation, E2E smoke scripts | Full automated test pass + zero lint/type errors |
| **Phase 10 — Deployment** | Dockerfiles (backend/frontend/worker), `docker-compose.yml`, Nginx TLS reverse proxy, backup/restore scripts, CI/CD GitHub Actions, Vercel frontend config, technical docs & user manuals | Docker compose config validation, clean local run instructions |

---

## Development Principles
1. **No placeholder APIs**: Every endpoint reads/writes the database with proper validation and RBAC checks.
2. **Deterministic core**: Financial totals, tax splits, bed assignments, appointment slots, and batch stock deductions run inside ACID transactions — never via LLM output.
3. **Clear simulator labeling**: Simulated ICU telemetry, sandbox payment gateways, and unconfigured external channels are explicitly badged as `[SIMULATOR / SANDBOX]`.
