import uuid
from datetime import date, datetime
from typing import Any, Dict, List, Optional

from sqlalchemy import JSON, Boolean, Date, DateTime, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import StatusMixin, TenantMixin, TimestampMixin, UUIDMixin, utcnow


class Pharmacy(Base, UUIDMixin, TenantMixin, TimestampMixin, StatusMixin):
    __tablename__ = "pharmacies"

    branch_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid(as_uuid=True), ForeignKey("branches.id"))
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    license_number: Mapped[str] = mapped_column(String(100), nullable=False)
    is_marketplace_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class Medicine(Base, UUIDMixin, TenantMixin, TimestampMixin, StatusMixin):
    __tablename__ = "medicines"
    __table_args__ = (UniqueConstraint("organization_id", "sku", name="uq_med_org_sku"),)

    sku: Mapped[str] = mapped_column(String(80), nullable=False)
    barcode: Mapped[Optional[str]] = mapped_column(String(120), index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    generic_name: Mapped[Optional[str]] = mapped_column(String(200))
    requires_prescription: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    gst_rate_percent: Mapped[float] = mapped_column(Numeric(5, 2), default=12.0, nullable=False)
    reorder_level: Mapped[int] = mapped_column(Integer, default=20, nullable=False)


class MedicineBatch(Base, UUIDMixin, TenantMixin, TimestampMixin, StatusMixin):
    __tablename__ = "medicine_batches"
    __table_args__ = (UniqueConstraint("pharmacy_id", "medicine_id", "batch_number", name="uq_pharm_med_batch"),)

    pharmacy_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("pharmacies.id"), nullable=False)
    medicine_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("medicines.id"), nullable=False)
    batch_number: Mapped[str] = mapped_column(String(80), nullable=False)
    expiry_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    quantity_available: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    unit_mrp_inr: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False)


class InventoryTransaction(Base, UUIDMixin, TenantMixin, TimestampMixin):
    """Append-only inventory ledger."""

    __tablename__ = "inventory_transactions"

    pharmacy_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("pharmacies.id"), nullable=False)
    batch_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("medicine_batches.id"), nullable=False)
    transaction_type: Mapped[str] = mapped_column(String(40), nullable=False)  # purchase, dispense, transfer, return
    quantity_delta: Mapped[int] = mapped_column(Integer, nullable=False)
    reference_id: Mapped[Optional[str]] = mapped_column(String(80))
    actor_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid(as_uuid=True), ForeignKey("users.id"))


class PharmacyOrder(Base, UUIDMixin, TenantMixin, TimestampMixin, StatusMixin):
    __tablename__ = "pharmacy_orders"

    pharmacy_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("pharmacies.id"), nullable=False)
    patient_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid(as_uuid=True), ForeignKey("patients.id"))
    prescription_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid(as_uuid=True), ForeignKey("prescriptions.id"))
    order_channel: Mapped[str] = mapped_column(String(30), default="pos", nullable=False)
    items: Mapped[List[Dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    total_inr: Mapped[float] = mapped_column(Numeric(12, 2), default=0, nullable=False)


class Laboratory(Base, UUIDMixin, TenantMixin, TimestampMixin, StatusMixin):
    __tablename__ = "laboratories"

    name: Mapped[str] = mapped_column(String(200), nullable=False)
    accreditation_no: Mapped[Optional[str]] = mapped_column(String(100))


class DiagnosticTest(Base, UUIDMixin, TenantMixin, TimestampMixin, StatusMixin):
    __tablename__ = "diagnostic_tests"

    laboratory_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("laboratories.id"), nullable=False)
    code: Mapped[str] = mapped_column(String(60), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    sample_type: Mapped[str] = mapped_column(String(60), default="blood", nullable=False)
    price_inr: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False)
    gst_rate_percent: Mapped[float] = mapped_column(Numeric(5, 2), default=0.0, nullable=False)


class DiagnosticOrder(Base, UUIDMixin, TenantMixin, TimestampMixin, StatusMixin):
    __tablename__ = "diagnostic_orders"

    laboratory_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("laboratories.id"), nullable=False)
    patient_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("patients.id"), nullable=False)
    test_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("diagnostic_tests.id"), nullable=False)
    ordering_doctor_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid(as_uuid=True), ForeignKey("doctors.id"))
    home_collection: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class DiagnosticSample(Base, UUIDMixin, TenantMixin, TimestampMixin, StatusMixin):
    __tablename__ = "diagnostic_samples"

    order_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("diagnostic_orders.id"), nullable=False)
    barcode: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    collected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class DiagnosticReport(Base, UUIDMixin, TenantMixin, TimestampMixin, StatusMixin):
    __tablename__ = "diagnostic_reports"

    order_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("diagnostic_orders.id"), nullable=False)
    findings: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    ai_draft_summary: Mapped[Optional[str]] = mapped_column(Text)
    verified_by_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid(as_uuid=True), ForeignKey("users.id"))
    verified_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    pdf_object_key: Mapped[Optional[str]] = mapped_column(String(255))


class Supplier(Base, UUIDMixin, TenantMixin, TimestampMixin, StatusMixin):
    __tablename__ = "suppliers"

    name: Mapped[str] = mapped_column(String(200), nullable=False)
    gstin: Mapped[Optional[str]] = mapped_column(String(30))
    contact_email: Mapped[Optional[str]] = mapped_column(String(200))
    rating: Mapped[float] = mapped_column(Numeric(3, 2), default=4.5, nullable=False)


class Quotation(Base, UUIDMixin, TenantMixin, TimestampMixin, StatusMixin):
    __tablename__ = "quotations"

    supplier_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("suppliers.id"), nullable=False)
    items: Mapped[List[Dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    total_inr: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False)


class PurchaseOrder(Base, UUIDMixin, TenantMixin, TimestampMixin, StatusMixin):
    __tablename__ = "purchase_orders"

    supplier_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("suppliers.id"), nullable=False)
    po_number: Mapped[str] = mapped_column(String(60), unique=True, nullable=False)
    items: Mapped[List[Dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    total_inr: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False)
    approved_by_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid(as_uuid=True), ForeignKey("users.id"))


class GoodsReceipt(Base, UUIDMixin, TenantMixin, TimestampMixin, StatusMixin):
    __tablename__ = "goods_receipts"

    purchase_order_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("purchase_orders.id"), nullable=False
    )
    grn_number: Mapped[str] = mapped_column(String(60), unique=True, nullable=False)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Equipment(Base, UUIDMixin, TenantMixin, TimestampMixin, StatusMixin):
    __tablename__ = "equipment"

    department_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid(as_uuid=True), ForeignKey("departments.id"))
    asset_tag: Mapped[str] = mapped_column(String(80), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    equipment_type: Mapped[str] = mapped_column(String(80), nullable=False)
    next_maintenance_date: Mapped[Optional[date]] = mapped_column(Date)


class MaintenanceRecord(Base, UUIDMixin, TenantMixin, TimestampMixin, StatusMixin):
    __tablename__ = "maintenance_records"

    equipment_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("equipment.id"), nullable=False)
    performed_on: Mapped[date] = mapped_column(Date, nullable=False)
    notes: Mapped[Optional[str]] = mapped_column(Text)
    cost_inr: Mapped[float] = mapped_column(Numeric(10, 2), default=0, nullable=False)
