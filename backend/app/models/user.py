"""User, role profile, and authentication models."""

from datetime import datetime, timezone
import enum
from typing import Optional

from sqlalchemy import Boolean, DateTime, Enum, Float, ForeignKey, Index, Integer, JSON, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class UserRole(str, enum.Enum):
    FARMER = "farmer"
    BUYER = "buyer"
    LOGISTICS = "logistics"
    TRADING_CENTRE = "trading_centre"
    ADMIN = "admin"


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    """Core authenticated account for all five AgriConnect roles."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    mobile: Mapped[str] = mapped_column(String(20), nullable=False)
    role: Mapped[UserRole] = mapped_column(Enum(UserRole, name="user_role_enum"), nullable=False, index=True)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    preferred_language: Mapped[str] = mapped_column(String(12), nullable=False, default="en")
    otp_hash: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    is_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    fraud_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    farmer_profile: Mapped[Optional["FarmerProfile"]] = relationship(back_populates="user", uselist=False, cascade="all, delete-orphan")
    buyer_profile: Mapped[Optional["BuyerProfile"]] = relationship(back_populates="user", uselist=False, cascade="all, delete-orphan")
    trading_centre_profile: Mapped[Optional["TradingCentreProfile"]] = relationship(back_populates="user", uselist=False, cascade="all, delete-orphan")

    __table_args__ = (
        UniqueConstraint("mobile", "role", name="uq_users_mobile_role"),
        Index("ix_users_mobile", "mobile"),
    )


class FarmerProfile(Base):
    """Farmer-specific farm metadata; farmer tier is always free."""

    __tablename__ = "farmer_profiles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    village: Mapped[str] = mapped_column(String(120), nullable=False, default="Shivamogga Rural")
    taluk: Mapped[str] = mapped_column(String(120), nullable=False, default="Shivamogga")
    district: Mapped[str] = mapped_column(String(120), nullable=False, default="Shivamogga", index=True)
    state: Mapped[str] = mapped_column(String(80), nullable=False, default="Karnataka")
    farm_size_acres: Mapped[float] = mapped_column(Float, nullable=False, default=2.5)
    primary_crops: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    upi_masked: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    is_free_tier: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    user: Mapped[User] = relationship(back_populates="farmer_profile")


class BuyerProfile(Base):
    """Buyer business and KYC verification metadata."""

    __tablename__ = "buyer_profiles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    business_name: Mapped[str] = mapped_column(String(150), nullable=False, default="Agri Buyer")
    buyer_type: Mapped[str] = mapped_column(String(50), nullable=False, default="wholesaler")
    gst_number: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)
    city: Mapped[str] = mapped_column(String(100), nullable=False, default="Shivamogga")
    district: Mapped[str] = mapped_column(String(100), nullable=False, default="Shivamogga")
    kyc_status: Mapped[str] = mapped_column(String(30), nullable=False, default="pending")

    user: Mapped[User] = relationship(back_populates="buyer_profile")


class TradingCentreProfile(Base):
    """APMC / Trading Centre hub details for bulk lots and cold-storage planning."""

    __tablename__ = "trading_centre_profiles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    centre_name: Mapped[str] = mapped_column(String(160), nullable=False, default="Shivamogga APMC Trading Centre")
    apmc_code: Mapped[str] = mapped_column(String(40), nullable=False, default="KA-SHV-01")
    district: Mapped[str] = mapped_column(String(100), nullable=False, default="Shivamogga")
    cold_storage_capacity_kg: Mapped[float] = mapped_column(Float, nullable=False, default=25000.0)

    user: Mapped[User] = relationship(back_populates="trading_centre_profile")
