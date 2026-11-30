"""Prototype drone delivery simulator (weather, battery, geofence & telemetry)."""

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.drone import Drone, DroneAssignment

FLIGHT_SEQUENCE = ["queued", "takeoff", "en_route", "landing", "completed"]


def dispatch_simulated_drone(
    db: Session,
    requester_id: int,
    cargo_label: str,
    payload_kg: float,
    pickup_lat: float = 13.9299,
    pickup_lng: float = 75.5681,
    drop_lat: float = 13.9540,
    drop_lng: float = 75.5920,
    order_id: int | None = None,
) -> DroneAssignment:
    if payload_kg <= 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Payload weight must be positive")

    drones = db.scalars(select(Drone)).all()
    selected: Drone | None = None
    for drone in drones:
        if (
            drone.status == "idle"
            and drone.weather_ok
            and drone.battery_percent >= 35
            and payload_kg <= drone.max_payload_kg
        ):
            selected = drone
            break

    if not selected:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No prototype drone available matching payload <= 5 kg, battery >= 35%, and green weather/geofence.",
        )

    selected.status = "in_flight"
    assignment = DroneAssignment(
        drone_id=selected.id,
        requester_id=requester_id,
        order_id=order_id,
        cargo_label=cargo_label,
        payload_kg=payload_kg,
        pickup_lat=pickup_lat,
        pickup_lng=pickup_lng,
        drop_lat=drop_lat,
        drop_lng=drop_lng,
        current_lat=pickup_lat,
        current_lng=pickup_lng,
        weather_check={
            "wind_kmh": 11.4,
            "rain_mm": 0.0,
            "visibility_km": 9.5,
            "safe_for_prototype_sim": True,
        },
        geofence_ok=True,
        permission_status="simulated_cleared",
        flight_status="takeoff",
        is_simulated=True,
    )
    db.add(assignment)
    db.flush()
    return assignment


def advance_simulated_drone(db: Session, assignment: DroneAssignment) -> DroneAssignment:
    drone = db.get(Drone, assignment.drone_id)
    idx = FLIGHT_SEQUENCE.index(assignment.flight_status) if assignment.flight_status in FLIGHT_SEQUENCE else 0
    next_idx = min(len(FLIGHT_SEQUENCE) - 1, idx + 1)
    assignment.flight_status = FLIGHT_SEQUENCE[next_idx]

    frac = next_idx / (len(FLIGHT_SEQUENCE) - 1)
    assignment.current_lat = round(
        assignment.pickup_lat + (assignment.drop_lat - assignment.pickup_lat) * frac, 5
    )
    assignment.current_lng = round(
        assignment.pickup_lng + (assignment.drop_lng - assignment.pickup_lng) * frac, 5
    )

    if drone:
        drone.latitude = assignment.current_lat
        drone.longitude = assignment.current_lng
        drone.battery_percent = max(20, drone.battery_percent - 6)
        if assignment.flight_status == "completed":
            drone.status = "idle"
    db.flush()
    return assignment
