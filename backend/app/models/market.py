"""Marketplace, live bidding, early orders, transactions, and market prices models."""

from datetime import date, datetime, timezone
import enum
from typing import List, Optional

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class ListingStatus(str, enum.Enum):
    ACTIVE = "active"
    CLOSED = "closed"
    SOLD = "sold"
    CANCELLED = "cancelled"
    REMOVED = "removed"


class BidStatus(str, enum.Enum):
    ACTIVE = "active"
    OUTBID = "outbid"
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    WITHDRAWN = "withdrawn"


class EarlyOrderStatus(str, enum.Enum):
    PENDING_FARMER = "pending_farmer"
    CONFIRMED = "confirmed"
    FULFILLED = "fulfilled"
    REJECTED = "rejected"
    HARVEST_FAILED = "harvest_failed"
    CANCELLED = "cancelled"


class CropListing(Base):
    """Produce listing posted by a farmer for live bidding and/or early orders."""

    __tablename__ = "crop_listings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    farmer_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    crop_name: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    category: Mapped[str] = mapped_column(String(80), nullable=False, default="Vegetables")
    quantity: Mapped[float] = mapped_column(Float, nullable=False)
    unit: Mapped[str] = mapped_column(String(30), nullable=False, default="kg")
    grade: Mapped[str] = mapped_column(String(30), nullable=False, default="A")
    harvest_date: Mapped[date] = mapped_column(Date, nullable=False)
    expected_price: Mapped[float] = mapped_column(Float, nullable=False)
    minimum_price: Mapped[float] = mapped_column(Float, nullable=False)
    current_highest_bid: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    location_name: Mapped[str] = mapped_column(String(140), nullable=False, index=True)
    latitude: Mapped[float] = mapped_column(Float, nullable=False, default=13.9299)
    longitude: Mapped[float] = mapped_column(Float, nullable=False, default=75.5681)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    is_perishable: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)
    early_order_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    prebooked_quantity: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    auction_ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    status: Mapped[ListingStatus] = mapped_column(
        Enum(ListingStatus, name="listing_status_enum"),
        nullable=False,
        default=ListingStatus.ACTIVE,
        index=True,
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    images: Mapped[List["ProductImage"]] = relationship(
        back_populates="listing", cascade="all, delete-orphan", order_by="ProductImage.sort_order"
    )
    bids: Mapped[List["Bid"]] = relationship(
        back_populates="listing", cascade="all, delete-orphan", order_by="Bid.amount_per_unit.desc()"
    )

    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_listing_qty_pos"),
        CheckConstraint("minimum_price > 0", name="ck_listing_min_price_pos"),
        CheckConstraint("expected_price >= minimum_price", name="ck_listing_exp_ge_min"),
    )


class ProductImage(Base):
    """Images attached to a farmer's crop listing."""

    __tablename__ = "product_images"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    listing_id: Mapped[int] = mapped_column(ForeignKey("crop_listings.id", ondelete="CASCADE"), nullable=False, index=True)
    image_url: Mapped[str] = mapped_column(Text, nullable=False)
    caption: Mapped[Optional[str]] = mapped_column(String(160), nullable=True)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    listing: Mapped[CropListing] = relationship(back_populates="images")


class Bid(Base):
    """Buyer or Trading Centre bid placed on an active crop listing."""

    __tablename__ = "bids"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    listing_id: Mapped[int] = mapped_column(ForeignKey("crop_listings.id", ondelete="CASCADE"), nullable=False)
    buyer_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    amount_per_unit: Mapped[float] = mapped_column(Float, nullable=False)
    quantity: Mapped[float] = mapped_column(Float, nullable=False)
    total_amount: Mapped[float] = mapped_column(Float, nullable=False)
    is_bulk_bid: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    status: Mapped[BidStatus] = mapped_column(
        Enum(BidStatus, name="bid_status_enum"), nullable=False, default=BidStatus.ACTIVE
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    listing: Mapped[CropListing] = relationship(back_populates="bids")

    __table_args__ = (
        CheckConstraint("amount_per_unit > 0", name="ck_bid_amount_pos"),
        CheckConstraint("quantity > 0", name="ck_bid_qty_pos"),
        Index("ix_bids_listing_amount", "listing_id", "amount_per_unit"),
    )


class EarlyOrder(Base):
    """Perishable crop pre-booking with 20% wallet advance hold."""

    __tablename__ = "early_orders"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    listing_id: Mapped[int] = mapped_column(ForeignKey("crop_listings.id", ondelete="CASCADE"), nullable=False, index=True)
    buyer_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    farmer_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    quantity: Mapped[float] = mapped_column(Float, nullable=False)
    locked_price_per_unit: Mapped[float] = mapped_column(Float, nullable=False)
    total_amount: Mapped[float] = mapped_column(Float, nullable=False)
    advance_amount: Mapped[float] = mapped_column(Float, nullable=False)
    wallet_hold_tx_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    harvest_date: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[EarlyOrderStatus] = mapped_column(
        Enum(EarlyOrderStatus, name="early_order_status_enum"),
        nullable=False,
        default=EarlyOrderStatus.PENDING_FARMER,
        index=True,
    )
    notes: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Transaction(Base):
    """Settled or pending trade transaction created when a bid or early order closes."""

    __tablename__ = "transactions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    listing_id: Mapped[int] = mapped_column(ForeignKey("crop_listings.id", ondelete="CASCADE"), nullable=False, index=True)
    bid_id: Mapped[Optional[int]] = mapped_column(ForeignKey("bids.id", ondelete="SET NULL"), nullable=True)
    early_order_id: Mapped[Optional[int]] = mapped_column(ForeignKey("early_orders.id", ondelete="SET NULL"), nullable=True)
    farmer_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    buyer_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    quantity: Mapped[float] = mapped_column(Float, nullable=False)
    unit_price: Mapped[float] = mapped_column(Float, nullable=False)
    gross_amount: Mapped[float] = mapped_column(Float, nullable=False)
    platform_fee: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    net_farmer_payout: Mapped[float] = mapped_column(Float, nullable=False)
    payment_status: Mapped[str] = mapped_column(String(30), nullable=False, default="pending")
    payment_method: Mapped[str] = mapped_column(String(40), nullable=False, default="wallet")
    receipt_code: Mapped[str] = mapped_column(String(50), nullable=False, unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class MarketPrice(Base):
    """Historical and current mandi market price records (Agmarknet / eNAM / Simulated)."""

    __tablename__ = "market_prices"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    crop_name: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    market_name: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    district: Mapped[str] = mapped_column(String(120), nullable=False)
    state: Mapped[str] = mapped_column(String(80), nullable=False, default="Karnataka")
    min_price: Mapped[float] = mapped_column(Float, nullable=False)
    modal_price: Mapped[float] = mapped_column(Float, nullable=False)
    max_price: Mapped[float] = mapped_column(Float, nullable=False)
    unit: Mapped[str] = mapped_column(String(30), nullable=False, default="kg")
    recorded_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    source_label: Mapped[str] = mapped_column(String(60), nullable=False, default="Simulated")
    is_simulated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    dataset_source_id: Mapped[Optional[int]] = mapped_column(ForeignKey("dataset_sources.id", ondelete="SET NULL"), nullable=True, index=True)

    __table_args__ = (Index("ix_market_crop_date", "crop_name", "market_name", "recorded_date"),)
