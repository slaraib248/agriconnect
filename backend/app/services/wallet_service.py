"""Prepaid sandbox wallet operations: top-ups, atomic holds, refunds, and payouts."""

import uuid

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.commerce import Wallet, WalletTransaction


def _receipt(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:8].upper()}"


def get_or_create_wallet(db: Session, user_id: int, initial_balance: float = 0.0) -> Wallet:
    wallet = db.scalar(select(Wallet).where(Wallet.user_id == user_id))
    if not wallet:
        wallet = Wallet(user_id=user_id, available_balance=initial_balance, held_balance=0.0)
        db.add(wallet)
        db.flush()
    return wallet


def credit_wallet(
    db: Session,
    user_id: int,
    amount: float,
    tx_type: str = "topup",
    reference_type: str | None = None,
    reference_id: int | None = None,
    notes: str = "Sandbox gateway top-up",
) -> WalletTransaction:
    if amount <= 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Amount must be positive")
    wallet = get_or_create_wallet(db, user_id)
    wallet.available_balance = round(wallet.available_balance + amount, 2)
    tx = WalletTransaction(
        wallet_id=wallet.id,
        tx_type=tx_type,
        amount=round(amount, 2),
        balance_after=wallet.available_balance,
        reference_type=reference_type,
        reference_id=reference_id,
        gateway_label="Sandbox Gateway (Simulated)",
        receipt_no=_receipt("RCPT"),
        status="completed",
        notes=notes,
    )
    db.add(tx)
    db.flush()
    return tx


def hold_wallet_funds(
    db: Session,
    user_id: int,
    amount: float,
    reference_type: str,
    reference_id: int,
    notes: str,
) -> WalletTransaction:
    wallet = get_or_create_wallet(db, user_id)
    if wallet.available_balance < amount:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Insufficient prepaid wallet balance. Required ₹{amount:.2f}, available ₹{wallet.available_balance:.2f}.",
        )
    wallet.available_balance = round(wallet.available_balance - amount, 2)
    wallet.held_balance = round(wallet.held_balance + amount, 2)
    tx = WalletTransaction(
        wallet_id=wallet.id,
        tx_type="hold",
        amount=round(amount, 2),
        balance_after=wallet.available_balance,
        reference_type=reference_type,
        reference_id=reference_id,
        gateway_label="Wallet Escrow Hold (Simulated)",
        receipt_no=_receipt("HOLD"),
        status="completed",
        notes=notes,
    )
    db.add(tx)
    db.flush()
    return tx


def refund_held_funds(
    db: Session,
    user_id: int,
    amount: float,
    reference_type: str,
    reference_id: int,
    notes: str,
) -> WalletTransaction:
    wallet = get_or_create_wallet(db, user_id)
    release_amt = min(wallet.held_balance, round(amount, 2))
    wallet.held_balance = round(wallet.held_balance - release_amt, 2)
    wallet.available_balance = round(wallet.available_balance + release_amt, 2)
    tx = WalletTransaction(
        wallet_id=wallet.id,
        tx_type="refund",
        amount=release_amt,
        balance_after=wallet.available_balance,
        reference_type=reference_type,
        reference_id=reference_id,
        gateway_label="Sandbox Refund (Simulated)",
        receipt_no=_receipt("RFND"),
        status="completed",
        notes=notes,
    )
    db.add(tx)
    db.flush()
    return tx


def debit_wallet(
    db: Session,
    user_id: int,
    amount: float,
    reference_type: str,
    reference_id: int,
    notes: str,
    consume_held_first: float = 0.0,
) -> WalletTransaction:
    wallet = get_or_create_wallet(db, user_id)
    held_used = min(wallet.held_balance, round(consume_held_first, 2))
    remaining = round(amount - held_used, 2)
    if wallet.available_balance < remaining:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Insufficient wallet balance. Need ₹{remaining:.2f} more in available balance.",
        )
    wallet.held_balance = round(wallet.held_balance - held_used, 2)
    wallet.available_balance = round(wallet.available_balance - remaining, 2)
    tx = WalletTransaction(
        wallet_id=wallet.id,
        tx_type="debit",
        amount=round(amount, 2),
        balance_after=wallet.available_balance,
        reference_type=reference_type,
        reference_id=reference_id,
        gateway_label="Sandbox Wallet Settlement (Simulated)",
        receipt_no=_receipt("PAY"),
        status="completed",
        notes=notes,
    )
    db.add(tx)
    db.flush()
    return tx
