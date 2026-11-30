"""Automated invoices, receipts, credit notes, tax settings, and transaction report models."""

from datetime import datetime, timezone
from decimal import Decimal
from typing import List, Optional

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    JSON,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Document(Base):
    """Immutable financial/loyalty document (invoice, receipt, credit note, voucher)."""

    __tablename__ = "documents"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    doc_type: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    number: Mapped[str] = mapped_column(String(60), nullable=False, unique=True, index=True)
    financial_year: Mapped[str] = mapped_column(String(12), nullable=False, index=True)

    event_type: Mapped[str] = mapped_column(String(50), nullable=False)
    event_id: Mapped[int] = mapped_column(Integer, nullable=False)

    issuer_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    recipient_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)

    transaction_id: Mapped[Optional[int]] = mapped_column(ForeignKey("transactions.id", ondelete="SET NULL"), nullable=True, index=True)
    shipment_id: Mapped[Optional[int]] = mapped_column(ForeignKey("shipments.id", ondelete="SET NULL"), nullable=True, index=True)
    order_id: Mapped[Optional[int]] = mapped_column(ForeignKey("orders.id", ondelete="SET NULL"), nullable=True, index=True)
    early_order_id: Mapped[Optional[int]] = mapped_column(ForeignKey("early_orders.id", ondelete="SET NULL"), nullable=True, index=True)
    wallet_transaction_id: Mapped[Optional[int]] = mapped_column(ForeignKey("wallet_transactions.id", ondelete="SET NULL"), nullable=True, index=True)
    reward_id: Mapped[Optional[int]] = mapped_column(ForeignKey("rewards.id", ondelete="SET NULL"), nullable=True, index=True)

    subtotal: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False, default=Decimal("0.00"))
    tax_total: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False, default=Decimal("0.00"))
    discount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False, default=Decimal("0.00"))
    fee: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False, default=Decimal("0.00"))
    advance_adjusted: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False, default=Decimal("0.00"))
    round_off: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False, default=Decimal("0.00"))
    grand_total: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False, default=Decimal("0.00"))
    currency: Mapped[str] = mapped_column(String(10), nullable=False, default="INR")

    status: Mapped[str] = mapped_column(String(24), nullable=False, default="issued", index=True)
    language: Mapped[str] = mapped_column(String(16), nullable=False, default="en")
    is_simulated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    pdf_path: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    qr_payload: Mapped[str] = mapped_column(Text, nullable=False, default="")
    parent_document_id: Mapped[Optional[int]] = mapped_column(ForeignKey("documents.id", ondelete="SET NULL"), nullable=True)

    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)
    metadata_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)

    items: Mapped[List["DocumentItem"]] = relationship(
        back_populates="document", cascade="all, delete-orphan", order_by="DocumentItem.id"
    )

    __table_args__ = (
        UniqueConstraint("event_type", "event_id", "doc_type", name="uq_doc_event_type_id"),
        Index("ix_docs_issuer_issued", "issuer_id", "issued_at"),
        Index("ix_docs_recipient_issued", "recipient_id", "issued_at"),
        CheckConstraint("grand_total >= 0", name="ck_doc_grand_total_nonneg"),
    )


class DocumentItem(Base):
    """Immutable line items on an invoice, receipt, or credit note."""

    __tablename__ = "document_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True)
    description: Mapped[str] = mapped_column(String(255), nullable=False)
    hsn_code: Mapped[str] = mapped_column(String(30), nullable=False, default="0702")
    qty: Mapped[Decimal] = mapped_column(Numeric(14, 3), nullable=False, default=Decimal("1.000"))
    unit: Mapped[str] = mapped_column(String(30), nullable=False, default="unit")
    rate: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False, default=Decimal("0.00"))
    tax_rate: Mapped[Decimal] = mapped_column(Numeric(6, 2), nullable=False, default=Decimal("0.00"))
    tax_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False, default=Decimal("0.00"))
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False, default=Decimal("0.00"))

    document: Mapped[Document] = relationship(back_populates="items")


class DocumentSequence(Base):
    """Locked per-type, per-financial-year sequential counter for gapless document numbers."""

    __tablename__ = "document_sequences"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    doc_type: Mapped[str] = mapped_column(String(20), nullable=False)
    financial_year: Mapped[str] = mapped_column(String(12), nullable=False)
    last_number: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    __table_args__ = (
        UniqueConstraint("doc_type", "financial_year", name="uq_doc_seq_type_fy"),
        CheckConstraint("last_number >= 0", name="ck_doc_seq_nonneg"),
    )


class ReportRun(Base):
    """Audit trail of generated role-scoped reports (PDF, CSV, XLSX)."""

    __tablename__ = "report_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    role: Mapped[str] = mapped_column(String(30), nullable=False)
    report_type: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    filters_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    format: Mapped[str] = mapped_column(String(10), nullable=False, default="pdf")
    file_path: Mapped[str] = mapped_column(String(500), nullable=False)
    row_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_simulated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)


class ReportSchedule(Base):
    """User and admin scheduled automated report delivery settings."""

    __tablename__ = "report_schedules"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    report_type: Mapped[str] = mapped_column(String(60), nullable=False)
    frequency: Mapped[str] = mapped_column(String(20), nullable=False, default="monthly")
    delivery: Mapped[str] = mapped_column(String(20), nullable=False, default="in_app")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    last_run_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    __table_args__ = (
        UniqueConstraint("user_id", "report_type", "frequency", name="uq_report_sched_user_type_freq"),
    )


class TaxSetting(Base):
    """Admin-configurable tax rate, HSN code, and exemption flags per category."""

    __tablename__ = "tax_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    category: Mapped[str] = mapped_column(String(80), nullable=False, unique=True, index=True)
    hsn_code: Mapped[str] = mapped_column(String(30), nullable=False, default="0702")
    rate: Mapped[Decimal] = mapped_column(Numeric(6, 2), nullable=False, default=Decimal("0.00"))
    exempt: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    notes: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    updated_by_admin_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    __table_args__ = (CheckConstraint("rate >= 0 AND rate <= 100", name="ck_tax_rate_range"),)


class DocumentAccessLog(Base):
    """Audit log recording every document view, PDF download, resend, and verification."""

    __tablename__ = "document_access_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    action: Mapped[str] = mapped_column(String(30), nullable=False)
    ip_address: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)
