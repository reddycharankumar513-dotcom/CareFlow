import uuid
from datetime import date, datetime
from typing import Any, Dict, List, Optional

from sqlalchemy import JSON, Boolean, Date, DateTime, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import StatusMixin, TenantMixin, TimestampMixin, UUIDMixin, utcnow


class Invoice(Base, UUIDMixin, TenantMixin, TimestampMixin, StatusMixin):
    __tablename__ = "invoices"
    __table_args__ = (UniqueConstraint("organization_id", "invoice_number", name="uq_invoice_org_num"),)

    patient_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid(as_uuid=True), ForeignKey("patients.id"))
    invoice_number: Mapped[str] = mapped_column(String(60), nullable=False)
    invoice_type: Mapped[str] = mapped_column(String(40), default="opd", nullable=False)
    subtotal_inr: Mapped[float] = mapped_column(Numeric(12, 2), default=0, nullable=False)
    tax_inr: Mapped[float] = mapped_column(Numeric(12, 2), default=0, nullable=False)
    discount_inr: Mapped[float] = mapped_column(Numeric(12, 2), default=0, nullable=False)
    total_inr: Mapped[float] = mapped_column(Numeric(12, 2), default=0, nullable=False)
    paid_inr: Mapped[float] = mapped_column(Numeric(12, 2), default=0, nullable=False)


class InvoiceItem(Base, UUIDMixin, TenantMixin, TimestampMixin):
    __tablename__ = "invoice_items"

    invoice_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("invoices.id", ondelete="CASCADE"), nullable=False
    )
    description: Mapped[str] = mapped_column(String(255), nullable=False)
    category: Mapped[str] = mapped_column(String(60), default="consultation", nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    unit_price_inr: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False)
    tax_rate_percent: Mapped[float] = mapped_column(Numeric(5, 2), default=0.0, nullable=False)
    line_total_inr: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False)


class Payment(Base, UUIDMixin, TenantMixin, TimestampMixin, StatusMixin):
    __tablename__ = "payments"
    __table_args__ = (UniqueConstraint("organization_id", "idempotency_key", name="uq_payment_org_idemp"),)

    invoice_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("invoices.id"), nullable=False)
    amount_inr: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False)
    payment_method: Mapped[str] = mapped_column(String(40), default="razorpay", nullable=False)
    gateway_payment_id: Mapped[Optional[str]] = mapped_column(String(120))
    idempotency_key: Mapped[str] = mapped_column(String(120), nullable=False)
    paid_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Refund(Base, UUIDMixin, TenantMixin, TimestampMixin, StatusMixin):
    __tablename__ = "refunds"

    payment_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("payments.id"), nullable=False)
    amount_inr: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)


class FinancialLedger(Base, UUIDMixin, TenantMixin, TimestampMixin):
    """Append-only double-entry style financial ledger."""

    __tablename__ = "financial_ledger"

    invoice_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid(as_uuid=True), ForeignKey("invoices.id"))
    entry_type: Mapped[str] = mapped_column(String(20), nullable=False)  # credit, debit
    account_head: Mapped[str] = mapped_column(String(80), nullable=False)
    amount_inr: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False)
    reference: Mapped[str] = mapped_column(String(120), nullable=False)


class InsurancePolicy(Base, UUIDMixin, TenantMixin, TimestampMixin, StatusMixin):
    __tablename__ = "insurance_policies"

    patient_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("patients.id"), nullable=False)
    insurer_name: Mapped[str] = mapped_column(String(200), nullable=False)
    policy_number: Mapped[str] = mapped_column(String(100), nullable=False)
    sum_insured_inr: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False)


class InsuranceClaim(Base, UUIDMixin, TenantMixin, TimestampMixin, StatusMixin):
    __tablename__ = "insurance_claims"

    policy_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("insurance_policies.id"), nullable=False)
    invoice_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid(as_uuid=True), ForeignKey("invoices.id"))
    claim_amount_inr: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False)
    approved_amount_inr: Mapped[float] = mapped_column(Numeric(12, 2), default=0, nullable=False)
    preauth_approved: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    missing_documents: Mapped[List[str]] = mapped_column(JSON, default=list, nullable=False)


class Shift(Base, UUIDMixin, TenantMixin, TimestampMixin, StatusMixin):
    __tablename__ = "shifts"

    employee_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("employees.id"), nullable=False)
    shift_date: Mapped[date] = mapped_column(Date, nullable=False)
    shift_type: Mapped[str] = mapped_column(String(30), default="morning", nullable=False)


class Attendance(Base, UUIDMixin, TenantMixin, TimestampMixin, StatusMixin):
    __tablename__ = "attendance"

    employee_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("employees.id"), nullable=False)
    attendance_date: Mapped[date] = mapped_column(Date, nullable=False)
    check_in_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    check_out_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))


class Payroll(Base, UUIDMixin, TenantMixin, TimestampMixin, StatusMixin):
    __tablename__ = "payroll"

    employee_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("employees.id"), nullable=False)
    pay_month: Mapped[str] = mapped_column(String(20), nullable=False)
    gross_inr: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False)
    net_inr: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False)


class Notification(Base, UUIDMixin, TenantMixin, TimestampMixin, StatusMixin):
    __tablename__ = "notifications"

    user_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid(as_uuid=True), ForeignKey("users.id"))
    channel: Mapped[str] = mapped_column(String(30), default="in_app", nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    safe_preview: Mapped[str] = mapped_column(String(300), nullable=False)
    consent_verified: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class Document(Base, UUIDMixin, TenantMixin, TimestampMixin, StatusMixin):
    __tablename__ = "documents"

    patient_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid(as_uuid=True), ForeignKey("patients.id"))
    document_type: Mapped[str] = mapped_column(String(60), nullable=False)
    object_key: Mapped[str] = mapped_column(String(255), nullable=False)
    sha256_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    metadata_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)


class KnowledgeBaseEntry(Base, UUIDMixin, TenantMixin, TimestampMixin, StatusMixin):
    __tablename__ = "knowledge_base"

    title: Mapped[str] = mapped_column(String(255), nullable=False)
    category: Mapped[str] = mapped_column(String(80), nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    chunk_text: Mapped[str] = mapped_column(Text, nullable=False)
    embedding_json: Mapped[List[float]] = mapped_column(JSON, default=list, nullable=False)


class AIWorkflow(Base, UUIDMixin, TenantMixin, TimestampMixin, StatusMixin):
    __tablename__ = "ai_workflows"

    thread_id: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    initiated_by_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid(as_uuid=True), ForeignKey("users.id"))
    intent: Mapped[str] = mapped_column(String(120), nullable=False)
    checkpoint_state: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    requires_approval: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class AIAgentLog(Base, UUIDMixin, TenantMixin, TimestampMixin):
    __tablename__ = "ai_agent_logs"

    workflow_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("ai_workflows.id"), nullable=False)
    agent_name: Mapped[str] = mapped_column(String(80), nullable=False)
    provider: Mapped[str] = mapped_column(String(60), default="deterministic_fallback", nullable=False)
    action_summary: Mapped[str] = mapped_column(Text, nullable=False)
    tokens_used: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
