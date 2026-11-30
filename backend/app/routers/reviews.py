"""Role-scoped, completed-transaction/shipment-verified reviews."""

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import desc, or_, select
from sqlalchemy.orm import Session

from app.core.deps import get_current_user, get_db
from app.models.logistics import DeliveryAssignment, LogisticsPartner, Shipment, ShipmentStatus
from app.models.market import Transaction
from app.models.platform import Review
from app.models.user import User, UserRole

router = APIRouter(prefix="/api/v1/reviews", tags=["Verified Reviews"])


class ReviewCreateIn(BaseModel):
    reviewee_id: int
    rating: int = Field(..., ge=1, le=5)
    comment: str = Field(..., min_length=3, max_length=600)
    transaction_id: Optional[int] = None
    shipment_id: Optional[int] = None


@router.get("")
def list_reviews(
    scope: Optional[str] = Query(default=None, description="logistics | trading_centre | all"),
    db: Session = Depends(get_db),
):
    stmt = select(Review).where(Review.is_hidden.is_(False))
    if scope == "logistics":
        stmt = stmt.where(Review.reviewee_role == UserRole.LOGISTICS.value)
    elif scope == "trading_centre":
        stmt = stmt.where(Review.reviewee_role == UserRole.TRADING_CENTRE.value)

    rows = db.scalars(stmt.order_by(desc(Review.id))).all()
    out = []
    for r in rows:
        reviewer = db.get(User, r.reviewer_id)
        reviewee = db.get(User, r.reviewee_id)
        out.append(
            {
                "id": r.id,
                "reviewer_id": r.reviewer_id,
                "reviewer_name": reviewer.full_name if reviewer else "User",
                "reviewer_role": r.reviewer_role,
                "reviewee_id": r.reviewee_id,
                "reviewee_name": reviewee.full_name if reviewee else "Partner",
                "reviewee_role": r.reviewee_role,
                "transaction_id": r.transaction_id,
                "shipment_id": r.shipment_id,
                "rating": r.rating,
                "comment": r.comment,
                "created_at": r.created_at.isoformat(),
            }
        )
    return out


@router.get("/eligible-counterparties")
def eligible_counterparties(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """List counterparties with whom the current user completed a transaction or delivered shipment."""
    candidates = []
    txs = db.scalars(
        select(Transaction).where(
            or_(Transaction.farmer_id == current_user.id, Transaction.buyer_id == current_user.id),
            Transaction.payment_status == "paid",
        )
    ).all()
    for tx in txs:
        other_id = tx.buyer_id if tx.farmer_id == current_user.id else tx.farmer_id
        other = db.get(User, other_id)
        if other:
            candidates.append(
                {
                    "user_id": other.id,
                    "name": other.full_name,
                    "role": other.role.value,
                    "transaction_id": tx.id,
                    "shipment_id": None,
                    "label": f"{other.full_name} ({other.role.value}) — Trade {tx.receipt_code}",
                }
            )

    delivered = db.scalars(
        select(Shipment).where(Shipment.status == ShipmentStatus.DELIVERED)
    ).all()
    for s in delivered:
        assign = db.scalar(select(DeliveryAssignment).where(DeliveryAssignment.shipment_id == s.id))
        if not assign:
            continue
        partner = db.get(LogisticsPartner, assign.partner_id)
        if not partner:
            continue
        if s.requester_id == current_user.id:
            p_user = db.get(User, partner.user_id)
            if p_user:
                candidates.append(
                    {
                        "user_id": p_user.id,
                        "name": p_user.full_name,
                        "role": p_user.role.value,
                        "transaction_id": None,
                        "shipment_id": s.id,
                        "label": f"{p_user.full_name} (Logistics) — Shipment #{s.id}",
                    }
                )
        elif partner.user_id == current_user.id:
            req_user = db.get(User, s.requester_id)
            if req_user:
                candidates.append(
                    {
                        "user_id": req_user.id,
                        "name": req_user.full_name,
                        "role": req_user.role.value,
                        "transaction_id": None,
                        "shipment_id": s.id,
                        "label": f"{req_user.full_name} ({req_user.role.value}) — Shipment #{s.id}",
                    }
                )
    return candidates


@router.post("", status_code=status.HTTP_201_CREATED)
def create_review(
    payload: ReviewCreateIn,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if payload.reviewee_id == current_user.id:
        raise HTTPException(status_code=400, detail="Cannot review yourself")

    reviewee = db.get(User, payload.reviewee_id)
    if not reviewee:
        raise HTTPException(status_code=404, detail="Target user not found")

    verified = False
    if payload.transaction_id:
        tx = db.get(Transaction, payload.transaction_id)
        if tx and tx.payment_status == "paid" and {tx.farmer_id, tx.buyer_id} == {current_user.id, reviewee.id}:
            verified = True
    if payload.shipment_id:
        s = db.get(Shipment, payload.shipment_id)
        assign = db.scalar(select(DeliveryAssignment).where(DeliveryAssignment.shipment_id == payload.shipment_id)) if s else None
        partner = db.get(LogisticsPartner, assign.partner_id) if assign else None
        if s and s.status == ShipmentStatus.DELIVERED and partner and {s.requester_id, partner.user_id} == {current_user.id, reviewee.id}:
            verified = True

    if not verified:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only users who completed a paid transaction or delivered shipment together can review each other.",
        )

    review = Review(
        reviewer_id=current_user.id,
        reviewee_id=reviewee.id,
        reviewer_role=current_user.role.value,
        reviewee_role=reviewee.role.value,
        transaction_id=payload.transaction_id,
        shipment_id=payload.shipment_id,
        rating=payload.rating,
        comment=payload.comment.strip(),
    )
    db.add(review)
    db.commit()
    db.refresh(review)
    return {"id": review.id, "rating": review.rating, "reviewee_role": review.reviewee_role}
