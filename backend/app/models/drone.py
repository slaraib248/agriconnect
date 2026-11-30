"""Prototype drone fleet and simulated light-cargo flight assignment models."""

from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, JSON, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Drone(Base):
    """Simulated autonomous agri-drone unit (prototype simulation only)."""

    __tablename__ = "drones"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    drone_code: Mapped[str] = mapped_column(String(40), nullable=False, unique=True)
    model_name: Mapped[str] = mapped_column(String(120), nullable=False)
    base_hub: Mapped[str] = mapped_column(String(120), nullable=False, default="Shivamogga AgriHub")
    battery_percent: Mapped[int] = mapped_column(Integer, nullable=False, default=96)
    max_payload_kg: Mapped[float] = mapped_column(Float, nullable=False, default=5.0)
    status: Mapped[str] = mapped_column(String(40), nullable=False, default="idle")
    geofence_zone: Mapped[str] = mapped_column(String(80), nullable=False, default="SHV-GREEN-ZONE-A")
    weather_ok: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    dgca_sim_note: Mapped[str] = mapped_column(
        String(160), nullable=False, default="Prototype Simulation — Not an authorized real flight"
    )
    latitude: Mapped[float] = mapped_column(Float, nullable=False, default=13.9299)
    longitude: Mapped[float] = mapped_column(Float, nullable=False, default=75.5681)


class DroneAssignment(Base):
    """Simulated drone mission record for light cargo (e.g., seed packets)."""

    __tablename__ = "drone_assignments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    drone_id: Mapped[int] = mapped_column(ForeignKey("drones.id", ondelete="CASCADE"), nullable=False, index=True)
    requester_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    order_id: Mapped[Optional[int]] = mapped_column(ForeignKey("orders.id", ondelete="SET NULL"), nullable=True)
    shipment_id: Mapped[Optional[int]] = mapped_column(ForeignKey("shipments.id", ondelete="SET NULL"), nullable=True)
    cargo_label: Mapped[str] = mapped_column(String(160), nullable=False, default="Certified Tomato Seed Package")
    payload_kg: Mapped[float] = mapped_column(Float, nullable=False)
    pickup_lat: Mapped[float] = mapped_column(Float, nullable=False, default=13.9299)
    pickup_lng: Mapped[float] = mapped_column(Float, nullable=False, default=75.5681)
    drop_lat: Mapped[float] = mapped_column(Float, nullable=False, default=13.9520)
    drop_lng: Mapped[float] = mapped_column(Float, nullable=False, default=75.5890)
    current_lat: Mapped[float] = mapped_column(Float, nullable=False, default=13.9299)
    current_lng: Mapped[float] = mapped_column(Float, nullable=False, default=75.5681)
    weather_check: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    geofence_ok: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    permission_status: Mapped[str] = mapped_column(String(40), nullable=False, default="simulated_cleared")
    flight_status: Mapped[str] = mapped_column(String(40), nullable=False, default="queued")
    is_simulated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
