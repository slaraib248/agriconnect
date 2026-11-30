"""Logistics route estimation, dispatch matching, rate cards, and GPS interpolation."""

from datetime import datetime, timezone
import math
from typing import Dict, List, Optional, Tuple

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.logistics import DeliveryAssignment, GPSTracking, LogisticsPartner, Shipment, ShipmentStatus, Vehicle

CITY_COORDINATES: Dict[str, Tuple[float, float]] = {
    "shivamogga": (13.9299, 75.5681),
    "bhadravati": (13.8485, 75.7050),
    "sagara": (14.1670, 75.0290),
    "davanagere": (14.4644, 75.9218),
    "chitradurga": (14.2251, 76.3980),
    "tumakuru": (13.3379, 77.1173),
    "bengaluru": (12.9716, 77.5946),
    "mysuru": (12.2958, 76.6394),
    "hubballi": (15.3647, 75.1240),
    "mangaluru": (12.9141, 74.8560),
    "hassan": (13.0072, 76.0962),
    "chikkamagaluru": (13.3161, 75.7720),
}

VEHICLE_RATE_CARD: Dict[str, Dict[str, float | bool | str]] = {
    "two_wheeler": {"label": "Two-Wheeler Express", "base_fare": 60.0, "rate_per_km": 7.5, "capacity_kg": 40.0, "refrigerated": False},
    "mini_truck": {"label": "Mini Truck (Tata Ace)", "base_fare": 250.0, "rate_per_km": 16.0, "capacity_kg": 1000.0, "refrigerated": False},
    "pickup_van": {"label": "Pickup Van", "base_fare": 350.0, "rate_per_km": 19.0, "capacity_kg": 1800.0, "refrigerated": False},
    "refrigerated": {"label": "Refrigerated Cold-Chain Van", "base_fare": 550.0, "rate_per_km": 26.0, "capacity_kg": 2500.0, "refrigerated": True},
    "heavy_truck": {"label": "Heavy Agri Truck", "base_fare": 900.0, "rate_per_km": 34.0, "capacity_kg": 8000.0, "refrigerated": False},
    "drone": {"label": "Agri Drone (Prototype Light Cargo)", "base_fare": 120.0, "rate_per_km": 12.0, "capacity_kg": 5.0, "refrigerated": False},
}


def resolve_coords(place_name: str, fallback: Tuple[float, float] = (13.9299, 75.5681)) -> Tuple[float, float]:
    lowered = place_name.lower()
    for city, coords in CITY_COORDINATES.items():
        if city in lowered:
            return coords
    return fallback


def haversine_road_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Compute approximate road distance (Haversine * 1.24 Karnataka highway factor)."""
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    straight_km = 2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return round(max(4.0, straight_km * 1.24), 1)


def estimate_transport(
    pickup_place: str,
    delivery_place: str,
    weight_kg: float,
    vehicle_type: str = "refrigerated",
    requires_refrigeration: bool = False,
) -> Dict[str, float | int | str | bool]:
    if requires_refrigeration and vehicle_type not in {"refrigerated", "drone"}:
        vehicle_type = "refrigerated"
    rate = VEHICLE_RATE_CARD.get(vehicle_type, VEHICLE_RATE_CARD["mini_truck"])
    p_lat, p_lng = resolve_coords(pickup_place, (13.9299, 75.5681))
    d_lat, d_lng = resolve_coords(delivery_place, (12.9716, 77.5946))
    dist_km = haversine_road_km(p_lat, p_lng, d_lat, d_lng)
    avg_speed = 46.0 if vehicle_type != "drone" else 52.0
    duration_min = max(15, int((dist_km / avg_speed) * 60))
    trips = max(1, math.ceil(weight_kg / float(rate["capacity_kg"])))
    charge = round((float(rate["base_fare"]) + dist_km * float(rate["rate_per_km"])) * trips, 2)
    return {
        "pickup_lat": p_lat,
        "pickup_lng": p_lng,
        "delivery_lat": d_lat,
        "delivery_lng": d_lng,
        "distance_km": dist_km,
        "duration_min": duration_min,
        "vehicle_type": vehicle_type,
        "estimated_charge": charge,
        "per_kg_cost": round(charge / max(weight_kg, 1.0), 2),
        "trips_required": trips,
    }


def match_best_vehicle(db: Session, shipment: Shipment) -> Optional[DeliveryAssignment]:
    """Match an available partner + vehicle satisfying capacity and refrigeration."""
    partners = db.scalars(select(LogisticsPartner).where(LogisticsPartner.is_available.is_(True))).all()
    best_score = float("inf")
    best_pair: Optional[Tuple[LogisticsPartner, Vehicle]] = None

    for partner in partners:
        vehicles = db.scalars(
            select(Vehicle).where(Vehicle.partner_id == partner.id, Vehicle.is_active.is_(True))
        ).all()
        dist_to_pickup = haversine_road_km(partner.latitude, partner.longitude, shipment.pickup_lat, shipment.pickup_lng)
        if dist_to_pickup > partner.service_radius_km:
            continue

        for veh in vehicles:
            if shipment.requires_refrigeration and not veh.is_refrigerated:
                continue
            if veh.capacity_kg < shipment.weight_kg:
                continue
            type_penalty = 0.0 if veh.vehicle_type == shipment.requested_vehicle_type else 25.0
            score = dist_to_pickup + type_penalty
            if score < best_score:
                best_score = score
                best_pair = (partner, veh)

    if not best_pair:
        return None

    partner, veh = best_pair
    assignment = DeliveryAssignment(
        shipment_id=shipment.id,
        partner_id=partner.id,
        vehicle_id=veh.id,
        status="accepted",
        agreed_charge=shipment.estimated_charge,
    )
    shipment.status = ShipmentStatus.ASSIGNED
    db.add(assignment)
    db.flush()

    db.add(
        GPSTracking(
            shipment_id=shipment.id,
            latitude=partner.latitude,
            longitude=partner.longitude,
            speed_kmh=0.0,
            heading_deg=90.0,
            source="simulated_gps",
        )
    )
    db.flush()
    return assignment


STATUS_PROGRESS_FRACTION: Dict[ShipmentStatus, float] = {
    ShipmentStatus.SEARCHING: 0.0,
    ShipmentStatus.ASSIGNED: 0.05,
    ShipmentStatus.HEADING_TO_PICKUP: 0.15,
    ShipmentStatus.PICKED_UP: 0.25,
    ShipmentStatus.IN_TRANSIT: 0.62,
    ShipmentStatus.NEAR_DESTINATION: 0.90,
    ShipmentStatus.DELIVERED: 1.0,
}


def record_simulated_gps_for_status(db: Session, shipment: Shipment) -> GPSTracking:
    frac = STATUS_PROGRESS_FRACTION.get(shipment.status, 0.5)
    lat = round(shipment.pickup_lat + (shipment.delivery_lat - shipment.pickup_lat) * frac, 5)
    lng = round(shipment.pickup_lng + (shipment.delivery_lng - shipment.pickup_lng) * frac, 5)
    speed = 0.0 if shipment.status in {ShipmentStatus.ASSIGNED, ShipmentStatus.DELIVERED} else 48.0
    point = GPSTracking(
        shipment_id=shipment.id,
        latitude=lat,
        longitude=lng,
        speed_kmh=speed,
        heading_deg=128.0,
        source="simulated_gps",
        recorded_at=datetime.now(timezone.utc),
    )
    db.add(point)
    db.flush()
    return point


def build_route_waypoints(shipment: Shipment, steps: int = 8) -> List[List[float]]:
    return [
        [
            round(shipment.pickup_lat + (shipment.delivery_lat - shipment.pickup_lat) * (i / steps), 5),
            round(shipment.pickup_lng + (shipment.delivery_lng - shipment.pickup_lng) * (i / steps), 5),
        ]
        for i in range(steps + 1)
    ]
