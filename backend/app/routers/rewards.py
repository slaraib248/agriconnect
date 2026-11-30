"""Loyalty rewards ledger endpoint (strictly loyalty credits, not cash or loans)."""

from fastapi import APIRouter, Depends
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.deps import get_current_user, get_db
from app.models.commerce import Reward
from app.models.user import User
from app.services.reward_service import get_points_balance

router = APIRouter(prefix="/api/v1/rewards", tags=["Rewards"])


@router.get("/me")
def get_my_rewards(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    balance = get_points_balance(db, current_user.id)
    entries = db.scalars(
        select(Reward).where(Reward.user_id == current_user.id).order_by(desc(Reward.id)).limit(30)
    ).all()
    return {
        "points_balance": balance,
        "loyalty_policy": "Points are non-cash loyalty credits redeemable only for seeds, fertilizers, tools, and sponsored store discounts.",
        "history": [
            {
                "id": e.id,
                "points_delta": e.points_delta,
                "balance_after": e.balance_after,
                "reason_code": e.reason_code,
                "description": e.description,
                "created_at": e.created_at.isoformat(),
            }
            for e in entries
        ],
    }
