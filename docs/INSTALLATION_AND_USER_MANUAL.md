# CareFlow — Installation Guide & Role User Manual

## 1. Prerequisites
- Python 3.12 (`uv` or `pip`)
- Node.js 22+ & `npm`
- Docker Desktop / Docker Engine (for PostgreSQL + `pgvector`, Redis, MinIO, Nginx)
- Flutter 3.24+ (optional, for building the Android/iOS mobile app)

## 2. Local Development Setup

### Backend (FastAPI + LangGraph)
```bash
cd careflow/backend
uv venv .venv --python 3.12
.venv\Scripts\activate      # Windows (source .venv/bin/activate on Linux/macOS)
uv pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```
- OpenAPI Swagger UI: `http://localhost:8000/docs`
- Health endpoint: `http://localhost:8000/health`

### Frontend (Next.js + TypeScript)
```bash
cd careflow/frontend
npm install
npm run dev
```
- Web App: `http://localhost:3000`
- Public Queue Display (RACC ICU Hospital): `http://localhost:3000/queue/racc-icu-rajahmundry`

### Production / Staging Containers
```bash
cd careflow
cp .env.example .env
# Edit .env with production SECRET_KEY, POSTGRES_PASSWORD, FIREBASE_PROJECT_ID, RAZORPAY_*, and AI keys
docker compose up -d --build
```

## 3. Synthetic Demonstration Accounts (RACC ICU Hospital, Rajahmundry)
Password for all synthetic seed accounts: `CareFlow@2026`
- Platform Super Admin: `superadmin@careflow.in`
- Hospital Owner: `owner@raccicu.in`
- Hospital Admin: `admin@raccicu.in`
- ICU Doctor: `icudoctor@raccicu.in`
- Cardiologist: `doctor@raccicu.in`
- Pharmacist: `pharmacist@raccicu.in`
- Accountant: `accountant@raccicu.in`
- Patient (Telugu preferred): `patient@raccicu.in`
- Isolated 2nd Tenant (Godavari Dental): `dentist@godavaridental.in`

## 4. Role Workflow Highlights
- **Front Desk / Reception**: Register patients, print QR patient cards, manage token queues, or file rapid emergency intake without payment delays.
- **Clinicians & ICU**: View wards/beds, acknowledge ICU alerts, review AI-drafted clinical notes/prescriptions in the HITL Approval Queue.
- **Pharmacy**: Dispense medicines using deterministic FEFO (First-Expiry-First-Out) batch allocation with prescription verification and GST calculation.
- **Finance**: Generate multi-tax invoices, capture Razorpay webhooks idempotently, and export CSV financial reports.
