"""Prototype Drone Fleet simulation routes (clearly marked Prototype Simulation)."""

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.deps import get_current_user, get_db
from app.models.drone import Drone, DroneAssignment
from app.models.user import User
from app.services.drone_sim import advance_simulated_drone, dispatch_simulated_drone

router = APIRouter(prefix="/api/v1/drones", tags=["Drone Fleet (Prototype Simulation)"])


class DroneDispatchIn(BaseModel):
    cargo_label: str = Field(default="Certified Tomato Seed Package", max_length=160)
    payload_kg: float = Field(default=1.5, gt=0, le=5.0)
    order_id: Optional[int] = None


@router.get("/fleet")
def list_drone_fleet(db: Session = Depends(get_db)):
    drones = db.scalars(select(Drone).order_by(Drone.id)).all()
    return {
        "prototype_notice": "PROTOTYPE SIMULATION ONLY — No real autonomous drone flights are authorized or executed.",
        "is_simulated": True,
        "drones": [
            {
                "id": d.id,
                "drone_code": d.drone_code,
                "model_name": d.model_name,
                "base_hub": d.base_hub,
                "battery_percent": d.battery_percent,
                "max_payload_kg": d.max_payload_kg,
                "status": d.status,
                "geofence_zone": d.geofence_zone,
                "weather_ok": d.weather_ok,
                "dgca_sim_note": d.dgca_sim_note,
                "latitude": d.latitude,
                "longitude": d.longitude,
            }
            for d in drones
        ],
    }


@router.post("/dispatch")
def dispatch_drone(
    payload: DroneDispatchIn,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    assignment = dispatch_simulated_drone(
        db,
        requester_id=current_user.id,
        cargo_label=payload.cargo_label,
        payload_kg=payload.payload_kg,
        order_id=payload.order_id,
    )
    db.commit()
    db.refresh(assignment)
    return {
        "id": assignment.id,
        "drone_id": assignment.drone_id,
        "cargo_label": assignment.cargo_label,
        "payload_kg": assignment.payload_kg,
        "flight_status": assignment.flight_status,
        "permission_status": assignment.permission_status,
        "weather_check": assignment.weather_check,
        "geofence_ok": assignment.geofence_ok,
        "pickup_lat": assignment.pickup_lat,
        "pickup_lng": assignment.pickup_lng,
        "current_lat": assignment.current_lat,
        "current_lng": assignment.current_lng,
        "drop_lat": assignment.drop_lat,
        "drop_lng": assignment.drop_lng,
        "is_simulated": True,
    }


@router.get("/assignments")
def list_drone_assignments(db: Session = Depends(get_db)):
    rows = db.scalars(select(DroneAssignment).order_by(desc(DroneAssignment.id)).limit(20)).all()
    return [
        {
            "id": a.id,
            "drone_id": a.drone_id,
            "cargo_label": a.cargo_label,
            "payload_kg": a.payload_kg,
            "flight_status": a.flight_status,
            "permission_status": a.permission_status,
            "weather_check": a.weather_check,
            "geofence_ok": a.geofence_ok,
            "pickup_lat": a.pickup_lat,
            "pickup_lng": a.pickup_lng,
            "drop_lat": a.drop_lat,
            "drop_lng": a.drop_lng,
            "current_lat": a.current_lat,
            "current_lng": a.current_lng,
            "is_simulated": True,
            "created_at": a.created_at.isoformat(),
        }
        for a in rows
    ]


@router.post("/assignments/{assignment_id}/step")
def step_drone_flight(assignment_id: int, db: Session = Depends(get_db)):
    assignment = db.get(DroneAssignment, assignment_id)
    if not assignment:
        raise HTTPException(status_code=404, detail="Drone assignment not found")
    advance_simulated_drone(db, assignment)
    db.commit()
    db.refresh(assignment)
    return {
        "id": assignment.id,
        "flight_status": assignment.flight_status,
        "current_lat": assignment.current_lat,
        "current_lng": assignment.current_lng,
        "is_simulated": True,
    }


@router.post("/reset-sim")
def reset_simulated_drones(db: Session = Depends(get_db)):
    """Reset prototype simulated drones back to idle/charged state for repeatable demos."""
    drones = db.scalars(select(Drone)).all()
    for d in drones:
        if d.weather_ok:
            d.status = "idle"
            d.battery_percent = max(d.battery_percent, 85)
    active_assignments = db.scalars(
        select(DroneAssignment).where(DroneAssignment.flight_status != "completed")
    ).all()
    for a in active_assignments:
        a.flight_status = "completed"
    db.commit()
    return {"status": "reset", "is_simulated": True}
