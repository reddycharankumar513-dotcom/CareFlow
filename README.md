# CareFlow — Intelligent Healthcare Management & Automation Platform

CareFlow is a multi-tenant healthcare SaaS ERP, critical-care operations, pharmacy/lab ecosystem, and LangGraph multi-agent automation platform.

> **Illustrative Deployment Scenario**: **RACC ICU Hospital, Rajahmundry** (seeded exclusively with synthetic demonstration data).
> **Disclaimer**: CareFlow is a software platform demonstration. Independent clinical, cybersecurity, and regulatory validation (including DPDP / ABDM compliance assessment) is required before live hospital deployment.

## Repository Structure

```text
careflow/
├── frontend/        # Next.js (TypeScript), Tailwind CSS, shadcn-style UI, Recharts, R3F
├── backend/         # FastAPI, SQLAlchemy 2.0, Alembic, RBAC, Multi-Tenant RLS, Tests
├── ai_engine/       # LangGraph Supervisor + 14 Healthcare Agents, Guardrails, RAG
├── automation/      # Background Workflows & n8n JSON Workflow Definitions
├── mobile/          # Flutter Multi-Role Mobile App (Patient, Doctor, Staff)
├── infrastructure/  # Nginx, PostgreSQL init (pgvector + RLS helpers), Monitoring
├── scripts/         # Setup, Seed & Backup Automation Scripts
├── docs/            # Architecture, ER Diagram, Implementation Plan, Manuals
└── .github/         # CI/CD Pipelines
```

## Quick Start (Local Development)

### 1. Backend API
```bash
cd careflow/backend
uv venv .venv --python 3.12
# Activate venv and install dependencies:
.venv\Scripts\activate  # Windows (or source .venv/bin/activate on Linux/macOS)
uv pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

### 2. Frontend Web App
```bash
cd careflow/frontend
npm install
npm run dev
```

### 3. Full Stack via Docker Compose (PostgreSQL + pgvector, Redis, MinIO, Backend, Frontend)
```bash
cd careflow
cp .env.example .env
docker compose up --build
```

## Documentation
- [System Architecture & Multi-Agent Design](docs/ARCHITECTURE.md)
- [Database ER Diagram & RLS Design](docs/DATABASE_ER_DIAGRAM.md)
- [Implementation Plan](docs/IMPLEMENTATION_PLAN.md)
- [Implementation Progress Tracker](docs/PROGRESS.md)

## Unified workspace

Open `http://localhost:3000/dashboard` after signing in. The sidebar combines original hospital ERP sections with appointments, pharmacy stock, linked notifications, operational agents and the multilingual assistant. The organization selector and session apply across every module. See `docs/CONNECTED_OPERATIONS.md` for the integration and reference-feature mapping.

## Proposed Vercel Services deployment

Root `vercel.json` configures Next.js plus an internal FastAPI service with a runtime binding. The browser API uses `/api/v1` on the same domain. See [Vercel Services setup and confirmation details](docs/VERCEL_SERVICES.md) for required persistent PostgreSQL/secrets, migration steps, local `vercel dev` verification and the proposed public/internal boundary. Names, ingress and binding direction are awaiting confirmation; no deployment is created by these files.
