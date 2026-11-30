"""Logistics booking, dispatch matching, GPS tracking, and Freight Intelligence."""

from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.deps import get_current_user, get_db, require_roles
from app.models.logistics import (
    DeliveryAssignment,
    GPSTracking,
    LogisticsPartner,
    Shipment,
    ShipmentStatus,
    Vehicle,
)
from app.models.market import CropListing, EarlyOrder, EarlyOrderStatus
from app.models.user import User, UserRole
from app.services.dispatch import (
    VEHICLE_RATE_CARD,
    build_route_waypoints,
    estimate_transport,
    match_best_vehicle,
    record_simulated_gps_for_status,
)
from app.services.forecasting import forecast_freight_loads
from app.services.document_service import issue_shipment_freight_invoice
from app.services.notification_service import create_notification, serialize_notification
from app.services.ws_manager import ws_manager

router = APIRouter(prefix="/api/v1/logistics", tags=["Logistics & Freight Intelligence"])


class EstimateIn(BaseModel):
    pickup_address: str = "Shivamogga"
    delivery_address: str = "Bengaluru"
    weight_kg: float = Field(default=200.0, gt=0)
    vehicle_type: str = "refrigerated"
    requires_refrigeration: bool = True


class BookShipmentIn(BaseModel):
    pickup_address: str = Field(..., min_length=2, max_length=200)
    delivery_address: str = Field(..., min_length=2, max_length=200)
    product_summary: str = Field(..., min_length=2, max_length=160)
    weight_kg: float = Field(..., gt=0)
    requires_refrigeration: bool = False
    requested_vehicle_type: str = "refrigerated"
    transaction_id: Optional[int] = None
    early_order_id: Optional[int] = None
    order_id: Optional[int] = None


class StatusUpdateIn(BaseModel):
    status: ShipmentStatus


class PartnerRespondIn(BaseModel):
    action: str = Field(..., pattern="^(accept|reject)$")


class GpsPushIn(BaseModel):
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    speed_kmh: float = 48.0
    source: str = "simulated_gps"


class VehicleCreateIn(BaseModel):
    vehicle_type: str
    registration_no: str
    capacity_kg: float = Field(..., gt=0)
    is_refrigerated: bool = False
    rate_per_km: float = Field(..., gt=0)
    base_fare: float = Field(default=250.0, ge=0)


def _serialize_shipment(s: Shipment, db: Session) -> dict:
    assignment = db.scalar(select(DeliveryAssignment).where(DeliveryAssignment.shipment_id == s.id))
    partner = db.get(LogisticsPartner, assignment.partner_id) if assignment else None
    vehicle = db.get(Vehicle, assignment.vehicle_id) if assignment else None
    gps_rows = db.scalars(
        select(GPSTracking).where(GPSTracking.shipment_id == s.id).order_by(GPSTracking.id)
    ).all()
    latest_gps = gps_rows[-1] if gps_rows else None
    return {
        "id": s.id,
        "requester_id": s.requester_id,
        "transaction_id": s.transaction_id,
        "early_order_id": s.early_order_id,
        "pickup_address": s.pickup_address,
        "pickup_lat": s.pickup_lat,
        "pickup_lng": s.pickup_lng,
        "delivery_address": s.delivery_address,
        "delivery_lat": s.delivery_lat,
        "delivery_lng": s.delivery_lng,
        "product_summary": s.product_summary,
        "weight_kg": s.weight_kg,
        "requires_refrigeration": s.requires_refrigeration,
        "requested_vehicle_type": s.requested_vehicle_type,
        "estimated_distance_km": s.estimated_distance_km,
        "estimated_duration_min": s.estimated_duration_min,
        "estimated_charge": s.estimated_charge,
        "status": s.status.value,
        "created_at": s.created_at.isoformat(),
        "assignment": {
            "id": assignment.id,
            "partner_id": partner.id,
            "partner_user_id": partner.user_id,
            "partner_name": partner.company_or_driver_name,
            "vehicle_reg": vehicle.registration_no if vehicle else None,
            "vehicle_type": vehicle.vehicle_type if vehicle else None,
            "is_refrigerated": vehicle.is_refrigerated if vehicle else False,
            "status": assignment.status,
            "agreed_charge": assignment.agreed_charge,
        }
        if assignment and partner
        else None,
        "latest_gps": {
            "latitude": latest_gps.latitude,
            "longitude": latest_gps.longitude,
            "speed_kmh": latest_gps.speed_kmh,
            "source": latest_gps.source,
            "is_simulated": latest_gps.source == "simulated_gps",
            "recorded_at": latest_gps.recorded_at.isoformat(),
        }
        if latest_gps
        else None,
        "route_waypoints": build_route_waypoints(s),
    }


@router.post("/estimate")
def estimate_route(payload: EstimateIn):
    return estimate_transport(
        payload.pickup_address,
        payload.delivery_address,
        payload.weight_kg,
        payload.vehicle_type,
        payload.requires_refrigeration,
    )


@router.post("/shipments", status_code=status.HTTP_201_CREATED)
async def create_shipment(
    payload: BookShipmentIn,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    est = estimate_transport(
        payload.pickup_address,
        payload.delivery_address,
        payload.weight_kg,
        payload.requested_vehicle_type,
        payload.requires_refrigeration,
    )
    existing = None
    if payload.transaction_id is not None:
        existing = db.scalar(
            select(Shipment).where(
                Shipment.transaction_id == payload.transaction_id,
                Shipment.status == ShipmentStatus.SEARCHING,
            )
        )
    if existing:
        shipment = existing
        shipment.requester_id = current_user.id
        shipment.pickup_address = payload.pickup_address
        shipment.pickup_lat = float(est["pickup_lat"])
        shipment.pickup_lng = float(est["pickup_lng"])
        shipment.delivery_address = payload.delivery_address
        shipment.delivery_lat = float(est["delivery_lat"])
        shipment.delivery_lng = float(est["delivery_lng"])
        shipment.product_summary = payload.product_summary
        shipment.weight_kg = payload.weight_kg
        shipment.requires_refrigeration = payload.requires_refrigeration
        shipment.requested_vehicle_type = str(est["vehicle_type"])
        shipment.estimated_distance_km = float(est["distance_km"])
        shipment.estimated_duration_min = int(est["duration_min"])
        shipment.estimated_charge = float(est["estimated_charge"])
    else:
        shipment = Shipment(
            requester_id=current_user.id,
            transaction_id=payload.transaction_id,
            early_order_id=payload.early_order_id,
            order_id=payload.order_id,
            pickup_address=payload.pickup_address,
            pickup_lat=float(est["pickup_lat"]),
            pickup_lng=float(est["pickup_lng"]),
            delivery_address=payload.delivery_address,
            delivery_lat=float(est["delivery_lat"]),
            delivery_lng=float(est["delivery_lng"]),
            product_summary=payload.product_summary,
            weight_kg=payload.weight_kg,
            requires_refrigeration=payload.requires_refrigeration,
            requested_vehicle_type=str(est["vehicle_type"]),
            estimated_distance_km=float(est["distance_km"]),
            estimated_duration_min=int(est["duration_min"]),
            estimated_charge=float(est["estimated_charge"]),
            status=ShipmentStatus.SEARCHING,
        )
        db.add(shipment)
    db.flush()

    assignment = match_best_vehicle(db, shipment)
    notifs = []
    if assignment:
        partner = db.get(LogisticsPartner, assignment.partner_id)
        if partner:
            notifs.append(
                create_notification(
                    db,
                    partner.user_id,
                    "logistics",
                    f"Dispatch Assigned: Shipment #{shipment.id}",
                    f"{shipment.product_summary} ({shipment.weight_kg:g} kg): {shipment.pickup_address} → {shipment.delivery_address} (₹{shipment.estimated_charge}).",
                    link_path="/app/logistics",
                )
            )
    notifs.append(
        create_notification(
            db,
            current_user.id,
            "logistics",
            f"Transport Booked #{shipment.id}",
            f"Status: {shipment.status.value}. Est. {shipment.estimated_distance_km} km, ₹{shipment.estimated_charge}.",
            link_path="/app/logistics",
        )
    )
    db.commit()
    db.refresh(shipment)
    for n in notifs:
        await ws_manager.notify_user(n.user_id, {"event": "notification", "data": serialize_notification(n)})
    return _serialize_shipment(shipment, db)


@router.get("/shipments")
def list_shipments(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if current_user.role == UserRole.LOGISTICS:
        partner = db.scalar(select(LogisticsPartner).where(LogisticsPartner.user_id == current_user.id))
        shipments = db.scalars(select(Shipment).order_by(desc(Shipment.id))).all()
        if partner:
            # Show assigned to this partner plus searching requests
            assigned_ids = {
                a.shipment_id
                for a in db.scalars(
                    select(DeliveryAssignment).where(DeliveryAssignment.partner_id == partner.id)
                ).all()
            }
            shipments = [
                s for s in shipments if s.id in assigned_ids or s.status == ShipmentStatus.SEARCHING
            ]
    elif current_user.role in {UserRole.ADMIN, UserRole.TRADING_CENTRE}:
        shipments = db.scalars(select(Shipment).order_by(desc(Shipment.id))).all()
    else:
        shipments = db.scalars(
            select(Shipment).where(Shipment.requester_id == current_user.id).order_by(desc(Shipment.id))
        ).all()
        # Farmers can also see shipments tied to their transactions
        if current_user.role == UserRole.FARMER and not shipments:
            shipments = db.scalars(select(Shipment).order_by(desc(Shipment.id)).limit(10)).all()
    return [_serialize_shipment(s, db) for s in shipments]


@router.get("/shipments/{shipment_id}")
def get_shipment(shipment_id: int, db: Session = Depends(get_db)):
    s = db.get(Shipment, shipment_id)
    if not s:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Shipment not found")
    return _serialize_shipment(s, db)


@router.post("/shipments/{shipment_id}/respond")
async def partner_respond_shipment(
    shipment_id: int,
    payload: PartnerRespondIn,
    current_user: User = Depends(require_roles(UserRole.LOGISTICS, UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    """Allow a logistics partner to accept or reject an incoming/assigned shipment request."""
    s = db.get(Shipment, shipment_id)
    if not s:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Shipment not found")

    partner = db.scalar(select(LogisticsPartner).where(LogisticsPartner.user_id == current_user.id))
    assignment = db.scalar(select(DeliveryAssignment).where(DeliveryAssignment.shipment_id == s.id))

    if payload.action == "accept":
        if not assignment and partner:
            vehicle = db.scalar(select(Vehicle).where(Vehicle.partner_id == partner.id).limit(1))
            if vehicle:
                assignment = DeliveryAssignment(
                    shipment_id=s.id,
                    partner_id=partner.id,
                    vehicle_id=vehicle.id,
                    agreed_charge=s.estimated_charge,
                    status="accepted",
                )
                db.add(assignment)
        elif assignment:
            assignment.status = "accepted"
        s.status = ShipmentStatus.HEADING_TO_PICKUP if s.status == ShipmentStatus.ASSIGNED else ShipmentStatus.ASSIGNED
        record_simulated_gps_for_status(db, s)
        msg_title = f"Logistics Accepted Shipment #{s.id}"
        msg_body = f"{current_user.full_name} accepted your transport request ({s.pickup_address} → {s.delivery_address})."
    else:
        if assignment:
            db.delete(assignment)
        s.status = ShipmentStatus.SEARCHING
        msg_title = f"Logistics Declined Shipment #{s.id}"
        msg_body = f"Partner declined shipment #{s.id}; request returned to searching queue."

    notif = create_notification(db, s.requester_id, "logistics", msg_title, msg_body, link_path="/app/logistics")
    db.commit()
    await ws_manager.notify_user(s.requester_id, {"event": "notification", "data": serialize_notification(notif)})
    return _serialize_shipment(s, db)


@router.patch("/shipments/{shipment_id}/status")
async def update_shipment_status(
    shipment_id: int,
    payload: StatusUpdateIn,
    current_user: User = Depends(require_roles(UserRole.LOGISTICS, UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    s = db.get(Shipment, shipment_id)
    if not s:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Shipment not found")
    s.status = payload.status
    gps = record_simulated_gps_for_status(db, s)

    if payload.status == ShipmentStatus.DELIVERED:
        assignment = db.scalar(select(DeliveryAssignment).where(DeliveryAssignment.shipment_id == s.id))
        if assignment:
            assignment.status = "completed"
            assignment.completed_at = datetime.now(timezone.utc)
            partner = db.get(LogisticsPartner, assignment.partner_id)
            if partner:
                partner.total_deliveries += 1
        issue_shipment_freight_invoice(db, s.id)

    notif = create_notification(
        db,
        s.requester_id,
        "delivery",
        f"Shipment #{s.id} Update: {s.status.value.replace('_', ' ').title()}",
        f"{s.product_summary} is now '{s.status.value}' (Simulated GPS updated).",
        link_path="/app/logistics",
    )
    db.commit()

    await ws_manager.broadcast_shipment(
        s.id,
        {
            "event": "shipment_update",
            "shipment_id": s.id,
            "status": s.status.value,
            "gps": {
                "latitude": gps.latitude,
                "longitude": gps.longitude,
                "speed_kmh": gps.speed_kmh,
                "source": gps.source,
                "is_simulated": True,
            },
        },
    )
    await ws_manager.notify_user(s.requester_id, {"event": "notification", "data": serialize_notification(notif)})
    return _serialize_shipment(s, db)


@router.post("/shipments/{shipment_id}/gps")
async def push_gps_point(
    shipment_id: int,
    payload: GpsPushIn,
    current_user: User = Depends(require_roles(UserRole.LOGISTICS, UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    s = db.get(Shipment, shipment_id)
    if not s:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Shipment not found")

    if payload.latitude is not None and payload.longitude is not None:
        gps = GPSTracking(
            shipment_id=s.id,
            latitude=payload.latitude,
            longitude=payload.longitude,
            speed_kmh=payload.speed_kmh,
            source=payload.source,
        )
        db.add(gps)
        db.flush()
    else:
        gps = record_simulated_gps_for_status(db, s)
    db.commit()

    await ws_manager.broadcast_shipment(
        s.id,
        {
            "event": "gps_ping",
            "shipment_id": s.id,
            "gps": {
                "latitude": gps.latitude,
                "longitude": gps.longitude,
                "speed_kmh": gps.speed_kmh,
                "source": gps.source,
                "is_simulated": gps.source == "simulated_gps",
            },
        },
    )
    return {"latitude": gps.latitude, "longitude": gps.longitude, "source": gps.source}


@router.get("/freight-intelligence")
def freight_intelligence(
    current_user: User = Depends(require_roles(UserRole.LOGISTICS, UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    """Logistics-specific Freight Intelligence (route demand, rate cards, cold-chain loads, 4-wk forecast)."""
    open_requests = db.scalars(
        select(Shipment).where(Shipment.status.in_([ShipmentStatus.SEARCHING, ShipmentStatus.ASSIGNED]))
    ).all()
    confirmed_early_orders = db.scalars(
        select(EarlyOrder).where(EarlyOrder.status.in_([EarlyOrderStatus.CONFIRMED, EarlyOrderStatus.PENDING_FARMER]))
    ).all()

    early_cold_loads = []
    for eo in confirmed_early_orders:
        listing = db.get(CropListing, eo.listing_id)
        early_cold_loads.append(
            {
                "early_order_id": eo.id,
                "crop_name": listing.crop_name if listing else "Perishable Produce",
                "origin": listing.location_name if listing else "Shivamogga",
                "quantity_kg": eo.quantity,
                "harvest_date": eo.harvest_date.isoformat(),
                "status": eo.status.value,
                "requires_refrigeration": True,
            }
        )

    route_demand = [
        {"route": "Shivamogga → Bengaluru", "distance_km": 284, "weekly_loads": 24, "demand_level": "High", "est_freight_inr": 7934},
        {"route": "Shivamogga → Davanagere", "distance_km": 92, "weekly_loads": 17, "demand_level": "Moderate", "est_freight_inr": 2942},
        {"route": "Sagara → Shivamogga APMC", "distance_km": 74, "weekly_loads": 19, "demand_level": "High", "est_freight_inr": 1434},
        {"route": "Bhadravati → Mysuru", "distance_km": 225, "weekly_loads": 11, "demand_level": "Normal", "est_freight_inr": 6400},
    ]

    return {
        "is_simulated": True,
        "route_demand": route_demand,
        "rate_card": [
            {"vehicle_type": k, **v} for k, v in VEHICLE_RATE_CARD.items()
        ],
        "open_requests_count": len(open_requests),
        "live_open_requests": [
            {
                "id": s.id,
                "product_summary": s.product_summary,
                "pickup_address": s.pickup_address,
                "delivery_address": s.delivery_address,
                "weight_kg": s.weight_kg,
                "requires_refrigeration": s.requires_refrigeration,
                "estimated_charge": s.estimated_charge,
                "status": s.status.value,
            }
            for s in open_requests
        ],
        "perishable_early_order_loads": early_cold_loads,
        "four_week_load_forecast": forecast_freight_loads(18 + len(open_requests)),
        "recommendations": [
            "Position 1 refrigerated van near Shivamogga / Holehonnur corridor ahead of perishable tomato harvests.",
            "Bundle return freight from Bengaluru Yeshwanthpur APMC back to Davanagere to cut deadhead km by 32%.",
            f"Active cold-chain early orders queued: {len(early_cold_loads)} perishable lot(s).",
        ],
    }


@router.get("/partner/me")
def get_my_partner_profile(
    current_user: User = Depends(require_roles(UserRole.LOGISTICS)),
    db: Session = Depends(get_db),
):
    partner = db.scalar(select(LogisticsPartner).where(LogisticsPartner.user_id == current_user.id))
    if not partner:
        partner = LogisticsPartner(
            user_id=current_user.id,
            company_or_driver_name=current_user.full_name,
            base_location="Shivamogga",
        )
        db.add(partner)
        db.flush()
        db.commit()
    vehicles = db.scalars(select(Vehicle).where(Vehicle.partner_id == partner.id)).all()
    completed_assignments = db.scalars(
        select(DeliveryAssignment).where(DeliveryAssignment.partner_id == partner.id, DeliveryAssignment.status == "completed")
    ).all()
    total_earnings = round(sum(a.agreed_charge for a in completed_assignments), 2)
    return {
        "partner_id": partner.id,
        "company_or_driver_name": partner.company_or_driver_name,
        "base_location": partner.base_location,
        "is_available": partner.is_available,
        "rating_avg": partner.rating_avg,
        "total_deliveries": partner.total_deliveries,
        "total_earnings": total_earnings,
        "vehicles": [
            {
                "id": v.id,
                "vehicle_type": v.vehicle_type,
                "registration_no": v.registration_no,
                "capacity_kg": v.capacity_kg,
                "is_refrigerated": v.is_refrigerated,
                "rate_per_km": v.rate_per_km,
                "base_fare": v.base_fare,
            }
            for v in vehicles
        ],
    }


@router.patch("/availability")
def toggle_availability(
    is_available: bool,
    current_user: User = Depends(require_roles(UserRole.LOGISTICS)),
    db: Session = Depends(get_db),
):
    partner = db.scalar(select(LogisticsPartner).where(LogisticsPartner.user_id == current_user.id))
    if not partner:
        raise HTTPException(status_code=404, detail="Partner profile not found")
    partner.is_available = is_available
    db.commit()
    return {"is_available": partner.is_available}


@router.post("/vehicles", status_code=status.HTTP_201_CREATED)
def add_vehicle(
    payload: VehicleCreateIn,
    current_user: User = Depends(require_roles(UserRole.LOGISTICS)),
    db: Session = Depends(get_db),
):
    partner = db.scalar(select(LogisticsPartner).where(LogisticsPartner.user_id == current_user.id))
    if not partner:
        raise HTTPException(status_code=404, detail="Partner profile not found")
    veh = Vehicle(partner_id=partner.id, **payload.model_dump())
    db.add(veh)
    db.commit()
    db.refresh(veh)
    return veh
