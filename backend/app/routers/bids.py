"""Real-time bidding, auction acceptance/rejection, and trade transactions."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import desc, or_, select
from sqlalchemy.orm import Session

from app.core.deps import get_current_user, get_db, require_roles
from app.models.logistics import Shipment, ShipmentStatus
from app.models.market import Bid, BidStatus, CropListing, ListingStatus, Transaction
from app.models.user import User, UserRole
from app.services.dispatch import estimate_transport
from app.services.document_service import issue_bid_accepted_invoice
from app.services.notification_service import create_notification, serialize_notification
from app.services.reward_service import award_points
from app.services.ws_manager import ws_manager

router = APIRouter(prefix="/api/v1", tags=["Bidding & Transactions"])


class PlaceBidIn(BaseModel):
    amount_per_unit: float = Field(..., gt=0)
    quantity: float = Field(..., gt=0)


@router.post("/crops/{listing_id}/bids", status_code=status.HTTP_201_CREATED)
async def place_bid(
    listing_id: int,
    payload: PlaceBidIn,
    current_user: User = Depends(require_roles(UserRole.BUYER, UserRole.TRADING_CENTRE)),
    db: Session = Depends(get_db),
):
    listing = db.get(CropListing, listing_id)
    if not listing:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Listing not found")
    if listing.status != ListingStatus.ACTIVE:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Auction is already closed")
    if payload.quantity > listing.quantity:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Requested quantity exceeds available {listing.quantity} {listing.unit}.",
        )
    if payload.amount_per_unit < listing.minimum_price:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Bid must meet or beat minimum price ₹{listing.minimum_price}/{listing.unit}.",
        )
    if listing.current_highest_bid is not None and payload.amount_per_unit <= listing.current_highest_bid:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Bid must strictly beat current highest bid ₹{listing.current_highest_bid}/{listing.unit}.",
        )

    previous_active_bids = db.scalars(
        select(Bid).where(Bid.listing_id == listing_id, Bid.status == BidStatus.ACTIVE)
    ).all()
    outbid_buyer_ids = {b.buyer_id for b in previous_active_bids if b.buyer_id != current_user.id}
    for prev in previous_active_bids:
        prev.status = BidStatus.OUTBID

    bid = Bid(
        listing_id=listing_id,
        buyer_id=current_user.id,
        amount_per_unit=round(payload.amount_per_unit, 2),
        quantity=payload.quantity,
        total_amount=round(payload.amount_per_unit * payload.quantity, 2),
        is_bulk_bid=current_user.role == UserRole.TRADING_CENTRE,
        status=BidStatus.ACTIVE,
    )
    listing.current_highest_bid = bid.amount_per_unit
    db.add(bid)
    db.flush()

    farmer_notif = create_notification(
        db,
        listing.farmer_id,
        "bid",
        f"New Bid on {listing.crop_name}",
        f"{current_user.full_name} bid ₹{bid.amount_per_unit}/{listing.unit} for {bid.quantity:g} {listing.unit}.",
        link_path="/app/bids",
    )
    outbid_notifs = [
        create_notification(
            db,
            uid,
            "bid",
            f"Outbid on {listing.crop_name}",
            f"New highest bid is ₹{bid.amount_per_unit}/{listing.unit}. Raise your bid to stay ahead.",
            link_path="/app/marketplace",
        )
        for uid in outbid_buyer_ids
    ]

    db.commit()
    db.refresh(bid)

    bid_payload = {
        "event": "new_bid",
        "listing_id": listing_id,
        "highest_bid": listing.current_highest_bid,
        "bid": {
            "id": bid.id,
            "buyer_id": current_user.id,
            "buyer_name": current_user.full_name,
            "amount_per_unit": bid.amount_per_unit,
            "quantity": bid.quantity,
            "total_amount": bid.total_amount,
            "status": bid.status.value,
            "created_at": bid.created_at.isoformat(),
        },
    }
    await ws_manager.broadcast_listing(listing_id, bid_payload)
    await ws_manager.notify_user(listing.farmer_id, {"event": "notification", "data": serialize_notification(farmer_notif)})
    for n in outbid_notifs:
        await ws_manager.notify_user(n.user_id, {"event": "notification", "data": serialize_notification(n)})

    return bid_payload["bid"]


@router.post("/bids/{bid_id}/accept")
async def accept_bid(
    bid_id: int,
    current_user: User = Depends(require_roles(UserRole.FARMER)),
    db: Session = Depends(get_db),
):
    bid = db.get(Bid, bid_id)
    if not bid:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Bid not found")
    listing = db.get(CropListing, bid.listing_id)
    if not listing or listing.farmer_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized for this listing")
    if listing.status != ListingStatus.ACTIVE:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Listing already closed")

    bid.status = BidStatus.ACCEPTED
    other_bids = db.scalars(select(Bid).where(Bid.listing_id == listing.id, Bid.id != bid.id)).all()
    for ob in other_bids:
        if ob.status == BidStatus.ACTIVE:
            ob.status = BidStatus.REJECTED

    listing.status = ListingStatus.SOLD
    tx = Transaction(
        listing_id=listing.id,
        bid_id=bid.id,
        farmer_id=listing.farmer_id,
        buyer_id=bid.buyer_id,
        quantity=bid.quantity,
        unit_price=bid.amount_per_unit,
        gross_amount=bid.total_amount,
        platform_fee=0.0,
        net_farmer_payout=bid.total_amount,
        payment_status="pending",
        payment_method="wallet",
        receipt_code=f"TX-{uuid.uuid4().hex[:8].upper()}",
    )
    db.add(tx)
    db.flush()

    req_vehicle = "refrigerated" if listing.is_perishable else "mini_truck"
    est = estimate_transport(listing.location_name, "Bengaluru", bid.quantity, req_vehicle, listing.is_perishable)
    shipment_req = Shipment(
        requester_id=bid.buyer_id,
        transaction_id=tx.id,
        pickup_address=listing.location_name,
        pickup_lat=float(est["pickup_lat"]),
        pickup_lng=float(est["pickup_lng"]),
        delivery_address="Bengaluru",
        delivery_lat=float(est["delivery_lat"]),
        delivery_lng=float(est["delivery_lng"]),
        product_summary=f"{bid.quantity:g} {listing.unit} {listing.crop_name}",
        weight_kg=bid.quantity,
        requires_refrigeration=listing.is_perishable,
        requested_vehicle_type=str(est["vehicle_type"]),
        estimated_distance_km=float(est["distance_km"]),
        estimated_duration_min=int(est["duration_min"]),
        estimated_charge=float(est["estimated_charge"]),
        status=ShipmentStatus.SEARCHING,
    )
    db.add(shipment_req)
    db.flush()

    reward = award_points(
        db,
        current_user.id,
        40,
        "sale_completed",
        f"Accepted bid ₹{bid.amount_per_unit}/{listing.unit} on {listing.crop_name}",
        reference_id=tx.id,
    )
    buyer_notif = create_notification(
        db,
        bid.buyer_id,
        "accept",
        f"Bid Accepted: {listing.crop_name}",
        f"Farmer {current_user.full_name} accepted your bid of ₹{bid.amount_per_unit}/{listing.unit}. Settle via Wallet & book transport.",
        link_path="/app/wallet",
    )
    reward_notif = create_notification(
        db,
        current_user.id,
        "reward",
        "Reward Points Awarded (+40 pts)",
        f"Earned 40 loyalty credits for closing sale of {listing.crop_name}. Balance: {reward.balance_after} pts.",
        link_path="/app/rewards",
    )
    inv_doc = issue_bid_accepted_invoice(db, tx.id)
    db.commit()
    db.refresh(tx)

    await ws_manager.broadcast_listing(
        listing.id,
        {"event": "listing_closed", "listing_id": listing.id, "accepted_bid_id": bid.id, "status": listing.status.value},
    )
    await ws_manager.notify_user(bid.buyer_id, {"event": "notification", "data": serialize_notification(buyer_notif)})
    await ws_manager.notify_user(current_user.id, {"event": "notification", "data": serialize_notification(reward_notif)})

    return {
        "transaction_id": tx.id,
        "shipment_request_id": shipment_req.id,
        "receipt_code": tx.receipt_code,
        "invoice_id": inv_doc.id if inv_doc else None,
        "invoice_number": inv_doc.number if inv_doc else None,
        "gross_amount": tx.gross_amount,
        "platform_fee": tx.platform_fee,
        "points_awarded": 40,
        "new_points_balance": reward.balance_after,
    }


@router.post("/bids/{bid_id}/reject")
async def reject_bid(
    bid_id: int,
    current_user: User = Depends(require_roles(UserRole.FARMER)),
    db: Session = Depends(get_db),
):
    bid = db.get(Bid, bid_id)
    if not bid:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Bid not found")
    listing = db.get(CropListing, bid.listing_id)
    if not listing or listing.farmer_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized")

    bid.status = BidStatus.REJECTED
    notif = create_notification(
        db,
        bid.buyer_id,
        "bid",
        f"Bid Declined on {listing.crop_name}",
        f"Farmer declined bid ₹{bid.amount_per_unit}/{listing.unit}. You may place a higher offer.",
        link_path="/app/marketplace",
    )
    db.commit()
    await ws_manager.notify_user(bid.buyer_id, {"event": "notification", "data": serialize_notification(notif)})
    return {"status": "rejected", "bid_id": bid.id}


@router.get("/transactions")
def list_my_transactions(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(Transaction)
    if current_user.role != UserRole.ADMIN:
        stmt = stmt.where(
            or_(Transaction.farmer_id == current_user.id, Transaction.buyer_id == current_user.id)
        )
    txs = db.scalars(stmt.order_by(desc(Transaction.id))).all()
    out = []
    for t in txs:
        listing = db.get(CropListing, t.listing_id)
        farmer = db.get(User, t.farmer_id)
        buyer = db.get(User, t.buyer_id)
        out.append(
            {
                "id": t.id,
                "listing_id": t.listing_id,
                "crop_name": listing.crop_name if listing else "Crop",
                "unit": listing.unit if listing else "kg",
                "farmer_id": t.farmer_id,
                "farmer_name": farmer.full_name if farmer else "Farmer",
                "buyer_id": t.buyer_id,
                "buyer_name": buyer.full_name if buyer else "Buyer",
                "quantity": t.quantity,
                "unit_price": t.unit_price,
                "gross_amount": t.gross_amount,
                "platform_fee": t.platform_fee,
                "net_farmer_payout": t.net_farmer_payout,
                "payment_status": t.payment_status,
                "payment_method": t.payment_method,
                "receipt_code": t.receipt_code,
                "created_at": t.created_at.isoformat(),
            }
        )
    return out
