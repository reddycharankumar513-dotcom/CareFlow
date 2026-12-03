"""Initial CareFlow multi-tenant schema + PostgreSQL RLS policies

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-03
"""
from typing import Sequence, Union
from alembic import op

revision: str = "0001_initial_schema"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TENANT_SCOPED_TABLES = [
    "branches", "subscriptions", "organization_memberships", "approval_requests",
    "departments", "doctors", "employees", "patients", "patient_consents",
    "patient_medical_records", "allergies", "wards", "beds", "admissions",
    "bed_assignments", "appointments", "queues", "icu_records", "vital_signs",
    "nursing_tasks", "emergencies", "ambulances", "surgeries", "prescriptions",
    "prescription_items", "pharmacies", "medicines", "medicine_batches",
    "inventory_transactions", "pharmacy_orders", "laboratories", "diagnostic_tests",
    "diagnostic_orders", "diagnostic_samples", "diagnostic_reports", "suppliers",
    "quotations", "purchase_orders", "goods_receipts", "equipment",
    "maintenance_records", "invoices", "invoice_items", "payments", "refunds",
    "financial_ledger", "insurance_policies", "insurance_claims", "shifts",
    "attendance", "payroll", "notifications", "documents", "knowledge_base",
    "ai_workflows", "ai_agent_logs",
]


def upgrade() -> None:
    from app.core.database import Base
    import app.models  # noqa: F401

    bind = op.get_bind()
    Base.metadata.create_all(bind=bind)

    if bind.dialect.name == "postgresql":
        op.execute('CREATE EXTENSION IF NOT EXISTS "pgcrypto"')
        op.execute('CREATE EXTENSION IF NOT EXISTS "vector"')
        for tbl in TENANT_SCOPED_TABLES:
            op.execute(f"ALTER TABLE {tbl} ENABLE ROW LEVEL SECURITY")
            op.execute(f"ALTER TABLE {tbl} FORCE ROW LEVEL SECURITY")
            op.execute(
                f"CREATE POLICY tenant_iso_{tbl} ON {tbl} "
                f"USING (organization_id = NULLIF(current_setting('app.current_organization_id', true), '')::uuid)"
            )
        op.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_active_bed_slot ON bed_assignments (bed_id) WHERE released_at IS NULL"
        )
        op.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_doctor_active_slot ON appointments (doctor_id, slot_start) "
            "WHERE status NOT IN ('cancelled', 'no_show')"
        )


def downgrade() -> None:
    from app.core.database import Base
    import app.models  # noqa: F401

    Base.metadata.drop_all(bind=op.get_bind())
