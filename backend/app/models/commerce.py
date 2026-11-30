"""Rewards, equipment store, carts, orders, and prepaid sandbox wallet models."""

from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import Boolean, CheckConstraint, DateTime, Float, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Reward(Base):
    """Loyalty points ledger (strictly non-cash loyalty credits)."""

    __tablename__ = "rewards"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    points_delta: Mapped[int] = mapped_column(Integer, nullable=False)
    balance_after: Mapped[int] = mapped_column(Integer, nullable=False)
    reason_code: Mapped[str] = mapped_column(String(60), nullable=False)
    reference_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    description: Mapped[str] = mapped_column(String(255), nullable=False)
    is_loyalty_credit_only: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class EquipmentProduct(Base):
    """Seeds, fertilizers, farm tools, and cold-chain supplies in the Equipment Store."""

    __tablename__ = "equipment_products"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False, index=True)
    category: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    price: Mapped[float] = mapped_column(Float, nullable=False)
    weight_kg: Mapped[float] = mapped_column(Float, nullable=False, default=1.5)
    sponsor_name: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    discount_percent: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    max_points_redeemable: Mapped[int] = mapped_column(Integer, nullable=False, default=100)
    stock_qty: Mapped[int] = mapped_column(Integer, nullable=False, default=50)
    image_url: Mapped[str] = mapped_column(Text, nullable=False, default="")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class Cart(Base):
    """Per-user equipment store shopping cart."""

    __tablename__ = "carts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    items_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class Order(Base):
    """Completed equipment store order with points & sponsor discount tracking."""

    __tablename__ = "orders"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    items_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    subtotal: Mapped[float] = mapped_column(Float, nullable=False)
    discount_amount: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    points_used: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    points_discount: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    total_paid: Mapped[float] = mapped_column(Float, nullable=False)
    payment_method: Mapped[str] = mapped_column(String(40), nullable=False, default="wallet")
    status: Mapped[str] = mapped_column(String(40), nullable=False, default="placed")
    drone_eligible: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    tracking_code: Mapped[str] = mapped_column(String(50), nullable=False, unique=True)
    delivery_address: Mapped[str] = mapped_column(String(255), nullable=False, default="Shivamogga")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Wallet(Base):
    """Prepaid sandbox wallet for buyers and payouts."""

    __tablename__ = "wallets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False, index=True)
    available_balance: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    held_balance: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    low_balance_threshold: Mapped[float] = mapped_column(Float, nullable=False, default=1000.0)
    currency: Mapped[str] = mapped_column(String(10), nullable=False, default="INR")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    __table_args__ = (
        CheckConstraint("available_balance >= 0", name="ck_wallet_avail_nonneg"),
        CheckConstraint("held_balance >= 0", name="ck_wallet_held_nonneg"),
    )


class WalletTransaction(Base):
    """Ledger entries for wallet top-ups, early-order holds, payments, and refunds."""

    __tablename__ = "wallet_transactions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    wallet_id: Mapped[int] = mapped_column(ForeignKey("wallets.id", ondelete="CASCADE"), nullable=False, index=True)
    tx_type: Mapped[str] = mapped_column(String(30), nullable=False)
    amount: Mapped[float] = mapped_column(Float, nullable=False)
    balance_after: Mapped[float] = mapped_column(Float, nullable=False)
    reference_type: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    reference_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    gateway_label: Mapped[str] = mapped_column(String(60), nullable=False, default="Sandbox Gateway (Simulated)")
    receipt_no: Mapped[str] = mapped_column(String(60), nullable=False, unique=True)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="completed")
    notes: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
