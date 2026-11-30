"""Loyalty points ledger helpers (strictly non-cash loyalty credits)."""

from fastapi import HTTPException, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.models.commerce import Reward


def get_points_balance(db: Session, user_id: int) -> int:
    latest = db.scalar(
        select(Reward).where(Reward.user_id == user_id).order_by(desc(Reward.id)).limit(1)
    )
    return latest.balance_after if latest else 0


def award_points(
    db: Session,
    user_id: int,
    points: int,
    reason_code: str,
    description: str,
    reference_id: int | None = None,
) -> Reward:
    if points <= 0:
        raise ValueError("Points awarded must be positive")
    current = get_points_balance(db, user_id)
    entry = Reward(
        user_id=user_id,
        points_delta=points,
        balance_after=current + points,
        reason_code=reason_code,
        reference_id=reference_id,
        description=description,
        is_loyalty_credit_only=True,
    )
    db.add(entry)
    db.flush()
    return entry


def redeem_points(
    db: Session,
    user_id: int,
    points: int,
    description: str,
    reference_id: int | None = None,
) -> Reward:
    if points <= 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Points to redeem must be positive")
    current = get_points_balance(db, user_id)
    if current < points:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Insufficient reward points. Available: {current} pts, requested: {points} pts.",
        )
    entry = Reward(
        user_id=user_id,
        points_delta=-points,
        balance_after=current - points,
        reason_code="store_redemption",
        reference_id=reference_id,
        description=description,
        is_loyalty_credit_only=True,
    )
    db.add(entry)
    db.flush()
    return entry
