"""Admin governance: analytics, KYC verification, moderation, disputes, and fraud indicators."""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.deps import get_db, require_roles
from app.models.commerce import Wallet, WalletTransaction
from app.models.logistics import Shipment
from app.models.market import Bid, CropListing, ListingStatus, Transaction
from app.models.platform import AdminRecord, Review
from app.models.user import BuyerProfile, User, UserRole

router = APIRouter(prefix="/api/v1/admin", tags=["Admin Governance"])


class DisputeIn(BaseModel):
    target_type: str = Field(default="transaction")
    target_id: int = Field(default=1)
    severity: str = Field(default="warning")
    notes: str = Field(..., min_length=5, max_length=500)


@router.get("/overview")
def admin_overview(
    _admin: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    users = db.scalars(select(User)).all()
    listings = db.scalars(select(CropListing)).all()
    bids = db.scalars(select(Bid)).all()
    txs = db.scalars(select(Transaction)).all()
    shipments = db.scalars(select(Shipment).order_by(desc(Shipment.id))).all()
    wallets = db.scalars(select(Wallet)).all()
    wallet_txs = db.scalars(select(WalletTransaction).order_by(desc(WalletTransaction.id)).limit(20)).all()
    reviews = db.scalars(select(Review).order_by(desc(Review.id)).limit(20)).all()
    records = db.scalars(select(AdminRecord).order_by(desc(AdminRecord.id)).limit(25)).all()

    fraud_flags = []
    for lst in listings:
        if lst.expected_price > lst.minimum_price * 4:
            fraud_flags.append(
                {
                    "type": "price_anomaly",
                    "target": f"Listing #{lst.id} ({lst.crop_name})",
                    "detail": f"Expected price ₹{lst.expected_price} is >4x minimum ₹{lst.minimum_price}",
                }
            )
    for u in users:
        if u.fraud_score >= 0.5:
            fraud_flags.append(
                {"type": "user_risk", "target": f"User #{u.id} ({u.full_name})", "detail": f"Fraud score {u.fraud_score}"}
            )

    return {
        "metrics": {
            "total_users": len(users),
            "pending_verifications": sum(1 for u in users if not u.is_verified),
            "active_listings": sum(1 for l in listings if l.status == ListingStatus.ACTIVE),
            "total_bids": len(bids),
            "total_transactions": len(txs),
            "gross_trade_volume": round(sum(t.gross_amount for t in txs), 2),
            "total_shipments": len(shipments),
            "total_wallet_liquidity": round(sum(w.available_balance + w.held_balance for w in wallets), 2),
        },
        "users": [
            {
                "id": u.id,
                "full_name": u.full_name,
                "mobile": u.mobile,
                "role": u.role.value,
                "is_verified": u.is_verified,
                "is_active": u.is_active,
                "preferred_language": u.preferred_language,
            }
            for u in users
        ],
        "fraud_indicators": fraud_flags,
        "recent_bids": [
            {
                "id": b.id,
                "listing_id": b.listing_id,
                "buyer_id": b.buyer_id,
                "amount_per_unit": b.amount_per_unit,
                "quantity": b.quantity,
                "status": b.status.value,
                "created_at": b.created_at.isoformat(),
            }
            for b in sorted(bids, key=lambda x: x.id, reverse=True)[:15]
        ],
        "recent_transactions": [
            {
                "id": t.id,
                "receipt_code": t.receipt_code,
                "gross_amount": t.gross_amount,
                "platform_fee": t.platform_fee,
                "payment_status": t.payment_status,
                "created_at": t.created_at.isoformat(),
            }
            for t in sorted(txs, key=lambda x: x.id, reverse=True)[:15]
        ],
        "recent_wallet_activity": [
            {
                "id": wt.id,
                "tx_type": wt.tx_type,
                "amount": wt.amount,
                "receipt_no": wt.receipt_no,
                "notes": wt.notes,
                "created_at": wt.created_at.isoformat(),
            }
            for wt in wallet_txs
        ],
        "recent_shipments": [
            {
                "id": s.id,
                "product_summary": s.product_summary,
                "route": f"{s.pickup_address} → {s.delivery_address}",
                "status": s.status.value,
                "estimated_charge": s.estimated_charge,
            }
            for s in shipments[:15]
        ],
        "reviews": [
            {
                "id": rv.id,
                "reviewer_id": rv.reviewer_id,
                "reviewee_role": rv.reviewee_role,
                "rating": rv.rating,
                "comment": rv.comment,
                "is_hidden": rv.is_hidden,
                "is_moderated": rv.is_moderated,
            }
            for rv in reviews
        ],
        "admin_records": [
            {
                "id": r.id,
                "action_type": r.action_type,
                "target_type": r.target_type,
                "target_id": r.target_id,
                "severity": r.severity,
                "notes": r.notes,
                "status": r.status,
                "created_at": r.created_at.isoformat(),
            }
            for r in records
        ],
    }


@router.patch("/users/{user_id}/verify")
def verify_user(
    user_id: int,
    admin: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    u = db.get(User, user_id)
    if not u:
        raise HTTPException(status_code=404, detail="User not found")
    u.is_verified = True
    bp = db.scalar(select(BuyerProfile).where(BuyerProfile.user_id == u.id))
    if bp:
        bp.kyc_status = "verified"
    db.add(
        AdminRecord(
            admin_id=admin.id,
            action_type="verify_user",
            target_type="user",
            target_id=u.id,
            severity="info",
            notes=f"Verified {u.role.value} account {u.full_name}",
            status="resolved",
        )
    )
    db.commit()
    return {"status": "verified", "user_id": u.id}


@router.delete("/listings/{listing_id}")
def remove_listing(
    listing_id: int,
    admin: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    lst = db.get(CropListing, listing_id)
    if not lst:
        raise HTTPException(status_code=404, detail="Listing not found")
    lst.status = ListingStatus.REMOVED
    db.add(
        AdminRecord(
            admin_id=admin.id,
            action_type="remove_listing",
            target_type="crop_listing",
            target_id=lst.id,
            severity="warning",
            notes=f"Removed listing #{lst.id} ({lst.crop_name}) during moderation.",
            status="resolved",
        )
    )
    db.commit()
    return {"status": "removed", "listing_id": lst.id}


@router.post("/disputes")
def log_dispute(
    payload: DisputeIn,
    admin: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    rec = AdminRecord(
        admin_id=admin.id,
        action_type="resolve_dispute",
        target_type=payload.target_type,
        target_id=payload.target_id,
        severity=payload.severity,
        notes=payload.notes,
        status="open",
    )
    db.add(rec)
    db.commit()
    db.refresh(rec)
    return {"id": rec.id, "status": rec.status}


@router.patch("/disputes/{record_id}/resolve")
def resolve_dispute(
    record_id: int,
    _admin: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    rec = db.get(AdminRecord, record_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Record not found")
    rec.status = "resolved"
    db.commit()
    return {"id": rec.id, "status": "resolved"}


@router.patch("/reviews/{review_id}/moderate")
def toggle_review_visibility(
    review_id: int,
    hide: bool = True,
    admin: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    rev = db.get(Review, review_id)
    if not rev:
        raise HTTPException(status_code=404, detail="Review not found")
    rev.is_moderated = True
    rev.is_hidden = hide
    db.add(
        AdminRecord(
            admin_id=admin.id,
            action_type="moderate_review",
            target_type="review",
            target_id=rev.id,
            severity="info",
            notes=f"Set review #{rev.id} hidden={hide}",
            status="resolved",
        )
    )
    db.commit()
    return {"id": rev.id, "is_hidden": rev.is_hidden}
