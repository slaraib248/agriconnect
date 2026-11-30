"""Prepaid sandbox wallet: balance, simulated gateway top-up, receipts, and settlement."""

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.deps import get_current_user, get_db, require_roles
from app.models.commerce import WalletTransaction
from app.models.market import EarlyOrder, EarlyOrderStatus, Transaction
from app.models.user import User, UserRole
from app.services.document_service import issue_trade_settled_documents, issue_wallet_topup_receipt
from app.services.notification_service import create_notification, serialize_notification
from app.services.wallet_service import credit_wallet, debit_wallet, get_or_create_wallet
from app.services.ws_manager import ws_manager

router = APIRouter(prefix="/api/v1/wallets", tags=["Prepaid Sandbox Wallet"])


class TopupIn(BaseModel):
    amount: float = Field(..., gt=0, le=500000)
    gateway_method: str = Field(default="Sandbox UPI / NetBanking (Simulated)", max_length=60)


@router.get("/me")
def get_my_wallet(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    wallet = get_or_create_wallet(db, current_user.id)
    db.commit()
    txs = db.scalars(
        select(WalletTransaction)
        .where(WalletTransaction.wallet_id == wallet.id)
        .order_by(desc(WalletTransaction.id))
        .limit(30)
    ).all()
    return {
        "wallet_id": wallet.id,
        "available_balance": wallet.available_balance,
        "held_balance": wallet.held_balance,
        "low_balance_threshold": wallet.low_balance_threshold,
        "is_low_balance": wallet.available_balance < wallet.low_balance_threshold,
        "currency": wallet.currency,
        "is_simulated": True,
        "transactions": [
            {
                "id": t.id,
                "tx_type": t.tx_type,
                "amount": t.amount,
                "balance_after": t.balance_after,
                "gateway_label": t.gateway_label,
                "receipt_no": t.receipt_no,
                "status": t.status,
                "notes": t.notes,
                "created_at": t.created_at.isoformat(),
            }
            for t in txs
        ],
    }


@router.post("/topup")
def topup_wallet(
    payload: TopupIn,
    current_user: User = Depends(require_roles(UserRole.BUYER, UserRole.TRADING_CENTRE, UserRole.FARMER)),
    db: Session = Depends(get_db),
):
    tx = credit_wallet(
        db,
        current_user.id,
        payload.amount,
        tx_type="topup",
        notes=f"Added via {payload.gateway_method}",
    )
    topup_doc = issue_wallet_topup_receipt(db, tx.id, current_user.id)
    db.commit()
    return {
        "receipt_no": tx.receipt_no,
        "document_id": topup_doc.id if topup_doc else None,
        "document_number": topup_doc.number if topup_doc else None,
        "amount": tx.amount,
        "balance_after": tx.balance_after,
        "is_simulated": True,
    }


@router.post("/pay-transaction/{tx_id}")
async def pay_trade_transaction(
    tx_id: int,
    current_user: User = Depends(require_roles(UserRole.BUYER, UserRole.TRADING_CENTRE)),
    db: Session = Depends(get_db),
):
    trade = db.get(Transaction, tx_id)
    if not trade or trade.buyer_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Transaction not found")
    if trade.payment_status == "paid":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Transaction already paid")

    held_to_consume = 0.0
    if trade.early_order_id:
        eo = db.get(EarlyOrder, trade.early_order_id)
        if eo:
            held_to_consume = eo.advance_amount
            eo.status = EarlyOrderStatus.FULFILLED

    w_tx = debit_wallet(
        db,
        current_user.id,
        trade.gross_amount,
        "transaction",
        trade.id,
        f"Settlement for trade {trade.receipt_code}",
        consume_held_first=held_to_consume,
    )
    credit_wallet(
        db,
        trade.farmer_id,
        trade.net_farmer_payout,
        tx_type="payout",
        reference_type="transaction",
        reference_id=trade.id,
        notes=f"Zero-fee farmer payout for {trade.receipt_code}",
    )
    trade.payment_status = "paid"

    notif = create_notification(
        db,
        trade.farmer_id,
        "payment",
        "Payment Received (Zero Platform Fee)",
        f"₹{trade.net_farmer_payout:.2f} credited for trade {trade.receipt_code}.",
        link_path="/app/bids",
    )
    docs = issue_trade_settled_documents(db, trade.id)
    db.commit()
    await ws_manager.notify_user(trade.farmer_id, {"event": "notification", "data": serialize_notification(notif)})

    return {
        "status": "paid",
        "trade_receipt": trade.receipt_code,
        "wallet_receipt": w_tx.receipt_no,
        "document_numbers": [d.number for d in docs],
        "paid_amount": trade.gross_amount,
        "is_simulated": True,
    }
