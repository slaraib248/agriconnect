"""Perishable early-order pre-booking, 20% wallet advance hold, confirm (+30 pts), and refunds."""

from datetime import date
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.deps import get_current_user, get_db, require_roles
from app.models.market import CropListing, EarlyOrder, EarlyOrderStatus, ListingStatus, Transaction
from app.models.user import User, UserRole
from app.services.document_service import issue_early_order_advance_receipt, issue_early_order_credit_note
from app.services.notification_service import create_notification, serialize_notification
from app.services.reward_service import award_points
from app.services.wallet_service import hold_wallet_funds, refund_held_funds
from app.services.ws_manager import ws_manager

router = APIRouter(prefix="/api/v1", tags=["Early Orders (Perishable)"])


class EarlyOrderIn(BaseModel):
    quantity: float = Field(..., gt=0)
    notes: str = Field(default="Cold-chain perishable pre-booking", max_length=255)


def _serialize_early_order(eo: EarlyOrder, db: Session) -> dict:
    listing = db.get(CropListing, eo.listing_id)
    buyer = db.get(User, eo.buyer_id)
    farmer = db.get(User, eo.farmer_id)
    return {
        "id": eo.id,
        "listing_id": eo.listing_id,
        "crop_name": listing.crop_name if listing else "Crop",
        "unit": listing.unit if listing else "kg",
        "location_name": listing.location_name if listing else "Shivamogga",
        "buyer_id": eo.buyer_id,
        "buyer_name": buyer.full_name if buyer else "Buyer",
        "farmer_id": eo.farmer_id,
        "farmer_name": farmer.full_name if farmer else "Farmer",
        "quantity": eo.quantity,
        "locked_price_per_unit": eo.locked_price_per_unit,
        "total_amount": eo.total_amount,
        "advance_amount": eo.advance_amount,
        "harvest_date": eo.harvest_date.isoformat(),
        "days_to_harvest": (eo.harvest_date - date.today()).days,
        "status": eo.status.value,
        "notes": eo.notes,
        "created_at": eo.created_at.isoformat(),
    }


@router.post("/crops/{listing_id}/early-orders", status_code=status.HTTP_201_CREATED)
async def create_early_order(
    listing_id: int,
    payload: EarlyOrderIn,
    current_user: User = Depends(require_roles(UserRole.BUYER)),
    db: Session = Depends(get_db),
):
    listing = db.get(CropListing, listing_id)
    if not listing:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Listing not found")
    if not listing.is_perishable:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Early orders are only available for listings flagged as perishable.",
        )
    if listing.status not in {ListingStatus.ACTIVE, ListingStatus.SOLD}:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Listing unavailable")

    remaining = listing.quantity - listing.prebooked_quantity
    if payload.quantity > remaining:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Only {remaining} {listing.unit} remaining for early pre-booking.",
        )

    locked_price = max(listing.minimum_price, listing.current_highest_bid or listing.minimum_price)
    total_amount = round(locked_price * payload.quantity, 2)
    advance_amount = round(total_amount * 0.20, 2)

    hold_tx = hold_wallet_funds(
        db,
        current_user.id,
        advance_amount,
        "early_order",
        listing.id,
        f"20% early-order advance hold for {payload.quantity:g} {listing.unit} {listing.crop_name}",
    )

    eo = EarlyOrder(
        listing_id=listing.id,
        buyer_id=current_user.id,
        farmer_id=listing.farmer_id,
        quantity=payload.quantity,
        locked_price_per_unit=locked_price,
        total_amount=total_amount,
        advance_amount=advance_amount,
        wallet_hold_tx_id=hold_tx.id,
        harvest_date=listing.harvest_date,
        status=EarlyOrderStatus.PENDING_FARMER,
        notes=payload.notes,
    )
    listing.prebooked_quantity = round(listing.prebooked_quantity + payload.quantity, 2)
    db.add(eo)
    db.flush()

    notif = create_notification(
        db,
        listing.farmer_id,
        "early_order",
        f"New Early Order: {listing.crop_name}",
        f"{current_user.full_name} pre-booked {payload.quantity:g} {listing.unit} at ₹{locked_price}/{listing.unit} (20% advance ₹{advance_amount} held). Confirm to earn +30 pts.",
        link_path="/app/early-orders",
    )
    adv_doc = issue_early_order_advance_receipt(db, eo.id)
    db.commit()
    db.refresh(eo)

    await ws_manager.notify_user(listing.farmer_id, {"event": "notification", "data": serialize_notification(notif)})
    res_data = _serialize_early_order(eo, db)
    res_data["advance_document_id"] = adv_doc.id if adv_doc else None
    res_data["advance_document_number"] = adv_doc.number if adv_doc else None
    return res_data


@router.get("/early-orders")
def list_early_orders(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(EarlyOrder)
    if current_user.role == UserRole.FARMER:
        stmt = stmt.where(EarlyOrder.farmer_id == current_user.id)
    elif current_user.role == UserRole.BUYER:
        stmt = stmt.where(EarlyOrder.buyer_id == current_user.id)
    orders = db.scalars(stmt.order_by(desc(EarlyOrder.id))).all()
    return [_serialize_early_order(eo, db) for eo in orders]


@router.post("/early-orders/{early_order_id}/confirm")
async def confirm_early_order(
    early_order_id: int,
    current_user: User = Depends(require_roles(UserRole.FARMER)),
    db: Session = Depends(get_db),
):
    eo = db.get(EarlyOrder, early_order_id)
    if not eo or eo.farmer_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Early order not found")
    if eo.status != EarlyOrderStatus.PENDING_FARMER:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Early order already processed")

    eo.status = EarlyOrderStatus.CONFIRMED
    tx = Transaction(
        listing_id=eo.listing_id,
        early_order_id=eo.id,
        farmer_id=eo.farmer_id,
        buyer_id=eo.buyer_id,
        quantity=eo.quantity,
        unit_price=eo.locked_price_per_unit,
        gross_amount=eo.total_amount,
        platform_fee=0.0,
        net_farmer_payout=eo.total_amount,
        payment_status="partial_advance",
        payment_method="wallet",
        receipt_code=f"EO-{uuid.uuid4().hex[:8].upper()}",
    )
    db.add(tx)
    reward = award_points(
        db,
        current_user.id,
        30,
        "early_order_confirmed",
        f"Confirmed perishable early order #{eo.id}",
        reference_id=eo.id,
    )
    buyer_notif = create_notification(
        db,
        eo.buyer_id,
        "early_order",
        "Early Order Confirmed by Farmer",
        f"Early order #{eo.id} confirmed! Cold-chain load is now visible to Logistics & APMC.",
        link_path="/app/early-orders",
    )
    db.commit()
    await ws_manager.notify_user(eo.buyer_id, {"event": "notification", "data": serialize_notification(buyer_notif)})
    return {
        "status": "confirmed",
        "early_order_id": eo.id,
        "transaction_id": tx.id,
        "points_awarded": 30,
        "new_points_balance": reward.balance_after,
    }


async def _cancel_and_refund(
    eo: EarlyOrder,
    new_status: EarlyOrderStatus,
    reason: str,
    db: Session,
) -> dict:
    if eo.status not in {EarlyOrderStatus.PENDING_FARMER, EarlyOrderStatus.CONFIRMED}:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Early order cannot be cancelled")

    eo.status = new_status
    listing = db.get(CropListing, eo.listing_id)
    if listing:
        listing.prebooked_quantity = max(0.0, round(listing.prebooked_quantity - eo.quantity, 2))

    refund_tx = refund_held_funds(
        db,
        eo.buyer_id,
        eo.advance_amount,
        "early_order",
        eo.id,
        f"Full 20% advance refund ({reason}) for early order #{eo.id}",
    )
    notif = create_notification(
        db,
        eo.buyer_id,
        "payment",
        "Early Order Advance Refunded",
        f"₹{eo.advance_amount:.2f} refunded to your prepaid wallet ({reason}). Receipt: {refund_tx.receipt_no}.",
        link_path="/app/wallet",
    )
    cn_doc = issue_early_order_credit_note(db, eo.id, reason, wallet_tx_id=refund_tx.id)
    db.commit()
    await ws_manager.notify_user(eo.buyer_id, {"event": "notification", "data": serialize_notification(notif)})
    return {
        "status": new_status.value,
        "refunded_amount": eo.advance_amount,
        "receipt_no": refund_tx.receipt_no,
        "credit_note_id": cn_doc.id if cn_doc else None,
        "credit_note_number": cn_doc.number if cn_doc else None,
    }


@router.post("/early-orders/{early_order_id}/reject")
async def reject_early_order(
    early_order_id: int,
    current_user: User = Depends(require_roles(UserRole.FARMER)),
    db: Session = Depends(get_db),
):
    eo = db.get(EarlyOrder, early_order_id)
    if not eo or eo.farmer_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Early order not found")
    return await _cancel_and_refund(eo, EarlyOrderStatus.REJECTED, "Farmer declined", db)


@router.post("/early-orders/{early_order_id}/cancel")
async def cancel_early_order_by_buyer(
    early_order_id: int,
    current_user: User = Depends(require_roles(UserRole.BUYER)),
    db: Session = Depends(get_db),
):
    eo = db.get(EarlyOrder, early_order_id)
    if not eo or eo.buyer_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Early order not found")
    if eo.status != EarlyOrderStatus.PENDING_FARMER:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Only pending early orders can be cancelled by buyer")
    return await _cancel_and_refund(eo, EarlyOrderStatus.CANCELLED, "Buyer cancelled before confirmation", db)


@router.post("/early-orders/{early_order_id}/harvest-failed")
async def mark_harvest_failed(
    early_order_id: int,
    current_user: User = Depends(require_roles(UserRole.FARMER, UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    eo = db.get(EarlyOrder, early_order_id)
    if not eo:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Early order not found")
    if current_user.role == UserRole.FARMER and eo.farmer_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized")
    return await _cancel_and_refund(eo, EarlyOrderStatus.HARVEST_FAILED, "Harvest failure", db)
