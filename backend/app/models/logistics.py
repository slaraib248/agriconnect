"""Logistics partners, vehicles, shipments, dispatch assignments, and GPS tracking models."""

from datetime import datetime, timezone
import enum
from typing import Optional

from sqlalchemy import Boolean, DateTime, Enum, Float, ForeignKey, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class ShipmentStatus(str, enum.Enum):
    SEARCHING = "searching"
    ASSIGNED = "assigned"
    HEADING_TO_PICKUP = "heading_to_pickup"
    PICKED_UP = "picked_up"
    IN_TRANSIT = "in_transit"
    NEAR_DESTINATION = "near_destination"
    DELIVERED = "delivered"
    CANCELLED = "cancelled"


class LogisticsPartner(Base):
    """Registered transport operator with base location and service radius."""

    __tablename__ = "logistics_partners"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    company_or_driver_name: Mapped[str] = mapped_column(String(150), nullable=False)
    base_location: Mapped[str] = mapped_column(String(140), nullable=False, default="Shivamogga")
    latitude: Mapped[float] = mapped_column(Float, nullable=False, default=13.9299)
    longitude: Mapped[float] = mapped_column(Float, nullable=False, default=75.5681)
    service_radius_km: Mapped[float] = mapped_column(Float, nullable=False, default=280.0)
    is_available: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    rating_avg: Mapped[float] = mapped_column(Float, nullable=False, default=4.8)
    total_deliveries: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class Vehicle(Base):
    """Vehicle fleet unit with capacity, refrigeration flag, and per-km rate card."""

    __tablename__ = "vehicles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    partner_id: Mapped[int] = mapped_column(ForeignKey("logistics_partners.id", ondelete="CASCADE"), nullable=False, index=True)
    vehicle_type: Mapped[str] = mapped_column(String(50), nullable=False)
    registration_no: Mapped[str] = mapped_column(String(40), nullable=False, unique=True)
    capacity_kg: Mapped[float] = mapped_column(Float, nullable=False)
    is_refrigerated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    rate_per_km: Mapped[float] = mapped_column(Float, nullable=False)
    base_fare: Mapped[float] = mapped_column(Float, nullable=False, default=250.0)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class Shipment(Base):
    """Transport booking with pickup/delivery coordinates and live dispatch state."""

    __tablename__ = "shipments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    requester_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    transaction_id: Mapped[Optional[int]] = mapped_column(ForeignKey("transactions.id", ondelete="SET NULL"), nullable=True)
    early_order_id: Mapped[Optional[int]] = mapped_column(ForeignKey("early_orders.id", ondelete="SET NULL"), nullable=True)
    order_id: Mapped[Optional[int]] = mapped_column(ForeignKey("orders.id", ondelete="SET NULL"), nullable=True)
    pickup_address: Mapped[str] = mapped_column(String(200), nullable=False)
    pickup_lat: Mapped[float] = mapped_column(Float, nullable=False, default=13.9299)
    pickup_lng: Mapped[float] = mapped_column(Float, nullable=False, default=75.5681)
    delivery_address: Mapped[str] = mapped_column(String(200), nullable=False)
    delivery_lat: Mapped[float] = mapped_column(Float, nullable=False, default=12.9716)
    delivery_lng: Mapped[float] = mapped_column(Float, nullable=False, default=77.5946)
    product_summary: Mapped[str] = mapped_column(String(160), nullable=False)
    weight_kg: Mapped[float] = mapped_column(Float, nullable=False)
    requires_refrigeration: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    requested_vehicle_type: Mapped[str] = mapped_column(String(50), nullable=False, default="refrigerated")
    scheduled_pickup_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    estimated_distance_km: Mapped[float] = mapped_column(Float, nullable=False)
    estimated_duration_min: Mapped[int] = mapped_column(Integer, nullable=False)
    estimated_charge: Mapped[float] = mapped_column(Float, nullable=False)
    status: Mapped[ShipmentStatus] = mapped_column(
        Enum(ShipmentStatus, name="shipment_status_enum"),
        nullable=False,
        default=ShipmentStatus.SEARCHING,
        index=True,
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class DeliveryAssignment(Base):
    """Assignment linking a shipment to a matched logistics partner and vehicle."""

    __tablename__ = "delivery_assignments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    shipment_id: Mapped[int] = mapped_column(ForeignKey("shipments.id", ondelete="CASCADE"), unique=True, nullable=False)
    partner_id: Mapped[int] = mapped_column(ForeignKey("logistics_partners.id", ondelete="CASCADE"), nullable=False, index=True)
    vehicle_id: Mapped[int] = mapped_column(ForeignKey("vehicles.id", ondelete="CASCADE"), nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="offered")
    agreed_charge: Mapped[float] = mapped_column(Float, nullable=False)
    assigned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class GPSTracking(Base):
    """GPS breadcrumbs (explicitly tagged simulated_gps vs device_gps)."""

    __tablename__ = "gps_tracking"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    shipment_id: Mapped[int] = mapped_column(ForeignKey("shipments.id", ondelete="CASCADE"), nullable=False)
    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)
    speed_kmh: Mapped[float] = mapped_column(Float, nullable=False, default=42.0)
    heading_deg: Mapped[float] = mapped_column(Float, nullable=False, default=135.0)
    source: Mapped[str] = mapped_column(String(30), nullable=False, default="simulated_gps")
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    __table_args__ = (Index("ix_gps_shipment_time", "shipment_id", "recorded_at"),)
