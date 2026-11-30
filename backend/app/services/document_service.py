"""Event-driven, idempotent automated invoice, receipt, credit note, and voucher service."""

from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
import hashlib
import hmac
import json
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import quote

from fastapi import HTTPException, status
from sqlalchemy import desc, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.commerce import Order, Reward, WalletTransaction
from app.models.documents import (
    Document,
    DocumentAccessLog,
    DocumentItem,
    DocumentSequence,
    TaxSetting,
)
from app.models.logistics import DeliveryAssignment, LogisticsPartner, Shipment, Vehicle
from app.models.market import Bid, CropListing, EarlyOrder, Transaction
from app.models.user import BuyerProfile, FarmerProfile, TradingCentreProfile, User, UserRole
from app.services.email_service import send_document_email
from app.services.notification_service import create_notification
from app.services.pdf_service import render_document_pdf

TWO_PLACES = Decimal("0.01")
THREE_PLACES = Decimal("0.001")

DOC_TYPE_NAMES: Dict[str, str] = {
    "INV": "Sales Invoice",
    "PINV": "Purchase Invoice",
    "RCP": "Payment Receipt",
    "ADV": "Early-Order Advance Receipt",
    "CN": "Credit Note",
    "TOP": "Wallet Top-up Receipt",
    "FRT": "Freight Invoice",
    "TAX": "Equipment Store Tax Invoice",
    "VCH": "Loyalty Redemption Voucher",
}


def q2(value: Any) -> Decimal:
    return Decimal(str(value or 0)).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


def q3(value: Any) -> Decimal:
    return Decimal(str(value or 0)).quantize(THREE_PLACES, rounding=ROUND_HALF_UP)


def current_financial_year(dt: Optional[datetime] = None) -> str:
    now = dt or datetime.now(timezone.utc)
    year = now.year
    if now.month < 4:
        start = year - 1
        end = year % 100
    else:
        start = year
        end = (year + 1) % 100
    return f"{start}-{end:02d}"


def _num_to_words_int(n: int) -> str:
    ones = [
        "", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine",
        "Ten", "Eleven", "Twelve", "Thirteen", "Fourteen", "Fifteen", "Sixteen",
        "Seventeen", "Eighteen", "Nineteen",
    ]
    tens = ["", "", "Twenty", "Thirty", "Forty", "Fifty", "Sixty", "Seventy", "Eighty", "Ninety"]
    if n == 0:
        return "Zero"

    def two_digits(x: int) -> str:
        if x < 20:
            return ones[x]
        return f"{tens[x // 10]} {ones[x % 10]}".strip()

    def three_digits(x: int) -> str:
        if x < 100:
            return two_digits(x)
        rem = x % 100
        return f"{ones[x // 100]} Hundred" + (f" {two_digits(rem)}" if rem else "")

    parts = []
    crores = n // 10000000
    n %= 10000000
    lakhs = n // 100000
    n %= 100000
    thousands = n // 1000
    n %= 1000
    if crores:
        parts.append(f"{three_digits(crores)} Crore")
    if lakhs:
        parts.append(f"{two_digits(lakhs)} Lakh")
    if thousands:
        parts.append(f"{two_digits(thousands)} Thousand")
    if n:
        parts.append(three_digits(n))
    return " ".join(parts).strip()


def amount_in_words_inr(amount: Decimal) -> str:
    amt = q2(abs(amount))
    rupees = int(amt)
    paise = int((amt - Decimal(rupees)) * 100)
    words = f"Indian Rupees {_num_to_words_int(rupees)}"
    if paise > 0:
        words += f" and {_num_to_words_int(paise)} Paise"
    return f"{words} Only"


def mask_name(name: str) -> str:
    parts = name.strip().split()
    masked = []
    for p in parts:
        if len(p) <= 2:
            masked.append(p[0] + "*")
        else:
            masked.append(p[0] + ("*" * min(3, len(p) - 2)) + p[-1])
    return " ".join(masked) or "User"


def create_signed_doc_token(doc_id: int, user_id: int) -> str:
    settings = get_settings()
    exp = int(datetime.now(timezone.utc).timestamp()) + settings.DOCUMENT_SIGNING_TTL_SECONDS
    msg = f"{doc_id}:{user_id}:{exp}".encode("utf-8")
    sig = hmac.new(settings.JWT_SECRET.encode("utf-8"), msg, hashlib.sha256).hexdigest()
    return f"{user_id}.{exp}.{sig}"


def verify_signed_doc_token(token: str, doc_id: int) -> Optional[int]:
    settings = get_settings()
    try:
        user_s, exp_s, sig = token.split(".")
        user_id = int(user_s)
        exp = int(exp_s)
    except Exception:
        return None
    if int(datetime.now(timezone.utc).timestamp()) > exp:
        return None
    msg = f"{doc_id}:{user_id}:{exp}".encode("utf-8")
    expected = hmac.new(settings.JWT_SECRET.encode("utf-8"), msg, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, sig):
        return None
    return user_id


def _next_sequence_number(db: Session, doc_type: str, fy: str) -> str:
    stmt = select(DocumentSequence).where(
        DocumentSequence.doc_type == doc_type,
        DocumentSequence.financial_year == fy,
    )
    if db.bind and db.bind.dialect.name != "sqlite":
        stmt = stmt.with_for_update()
    seq = db.scalar(stmt)
    if not seq:
        seq = DocumentSequence(doc_type=doc_type, financial_year=fy, last_number=0)
        db.add(seq)
        db.flush()
    seq.last_number += 1
    db.flush()
    return f"AGC/{doc_type}/{fy}/{seq.last_number:06d}"


def _party_details(db: Session, user_id: int) -> Dict[str, Any]:
    user = db.get(User, user_id)
    if not user:
        return {"id": user_id, "name": "AgriConnect User", "role": "user", "mobile": "N/A", "address": "Karnataka", "gstin": None}

    address = "Shivamogga, Karnataka"
    gstin = None
    if user.role == UserRole.FARMER:
        fp = db.scalar(select(FarmerProfile).where(FarmerProfile.user_id == user.id))
        if fp:
            address = f"{fp.village}, {fp.taluk}, {fp.district}, {fp.state}"
    elif user.role == UserRole.BUYER:
        bp = db.scalar(select(BuyerProfile).where(BuyerProfile.user_id == user.id))
        if bp:
            address = f"{bp.city}, {bp.district}, Karnataka"
            gstin = bp.gst_number
    elif user.role == UserRole.TRADING_CENTRE:
        tc = db.scalar(select(TradingCentreProfile).where(TradingCentreProfile.user_id == user.id))
        if tc:
            address = f"{tc.centre_name} ({tc.apmc_code}), {tc.district}"
    elif user.role == UserRole.LOGISTICS:
        lp = db.scalar(select(LogisticsPartner).where(LogisticsPartner.user_id == user.id))
        if lp:
            address = f"{lp.base_location}, Karnataka"

    return {
        "id": user.id,
        "name": user.full_name,
        "role": user.role.value,
        "mobile": user.mobile,
        "address": address,
        "gstin": gstin,
        "language": user.preferred_language,
    }


def _tax_for_category(db: Session, category: str) -> Tuple[str, Decimal]:
    ts = db.scalar(select(TaxSetting).where(TaxSetting.category.ilike(category.strip())))
    if not ts:
        return "0702", Decimal("0.00")
    if ts.exempt:
        return ts.hsn_code, Decimal("0.00")
    return ts.hsn_code, q2(ts.rate)


def serialize_document(doc: Document, db: Session, include_signed_for_user_id: Optional[int] = None) -> Dict[str, Any]:
    parent_num = None
    if doc.parent_document_id:
        parent = db.get(Document, doc.parent_document_id)
        parent_num = parent.number if parent else None

    issuer = _party_details(db, doc.issuer_id)
    recipient = _party_details(db, doc.recipient_id)

    data: Dict[str, Any] = {
        "id": doc.id,
        "doc_type": doc.doc_type,
        "doc_type_label": DOC_TYPE_NAMES.get(doc.doc_type, doc.doc_type),
        "number": doc.number,
        "financial_year": doc.financial_year,
        "event_type": doc.event_type,
        "event_id": doc.event_id,
        "issuer_id": doc.issuer_id,
        "recipient_id": doc.recipient_id,
        "issuer": issuer,
        "recipient": recipient,
        "transaction_id": doc.transaction_id,
        "shipment_id": doc.shipment_id,
        "order_id": doc.order_id,
        "early_order_id": doc.early_order_id,
        "wallet_transaction_id": doc.wallet_transaction_id,
        "reward_id": doc.reward_id,
        "subtotal": str(q2(doc.subtotal)),
        "tax_total": str(q2(doc.tax_total)),
        "discount": str(q2(doc.discount)),
        "fee": str(q2(doc.fee)),
        "advance_adjusted": str(q2(doc.advance_adjusted)),
        "round_off": str(q2(doc.round_off)),
        "grand_total": str(q2(doc.grand_total)),
        "currency": doc.currency,
        "status": doc.status,
        "language": doc.language,
        "is_simulated": doc.is_simulated,
        "sandbox_stamp": get_settings().DOCUMENT_SANDBOX_STAMP,
        "pdf_path": doc.pdf_path,
        "sha256": doc.sha256,
        "qr_payload": doc.qr_payload,
        "parent_document_id": doc.parent_document_id,
        "parent_number": parent_num,
        "issued_at": doc.issued_at.isoformat(),
        "metadata_json": doc.metadata_json or {},
        "items": [
            {
                "id": it.id,
                "description": it.description,
                "hsn_code": it.hsn_code,
                "qty": str(q3(it.qty)),
                "unit": it.unit,
                "rate": str(q2(it.rate)),
                "tax_rate": str(q2(it.tax_rate)),
                "tax_amount": str(q2(it.tax_amount)),
                "amount": str(q2(it.amount)),
            }
            for it in doc.items
        ],
    }
    if include_signed_for_user_id is not None:
        sig = create_signed_doc_token(doc.id, include_signed_for_user_id)
        data["signed_pdf_url"] = f"/api/v1/documents/{doc.id}/pdf?sig={sig}"
    return data


def _create_document_core(
    db: Session,
    *,
    doc_type: str,
    event_type: str,
    event_id: int,
    issuer_id: int,
    recipient_id: int,
    items_spec: List[Dict[str, Any]],
    discount: Decimal = Decimal("0.00"),
    fee: Decimal = Decimal("0.00"),
    advance_adjusted: Decimal = Decimal("0.00"),
    language: str = "en",
    transaction_id: Optional[int] = None,
    shipment_id: Optional[int] = None,
    order_id: Optional[int] = None,
    early_order_id: Optional[int] = None,
    wallet_transaction_id: Optional[int] = None,
    reward_id: Optional[int] = None,
    parent_document_id: Optional[int] = None,
    metadata: Optional[Dict[str, Any]] = None,
    status_val: str = "issued",
    notify_users: bool = True,
) -> Document:
    """Create an immutable document idempotently with sequential number, SHA-256, QR, and PDF."""
    existing = db.scalar(
        select(Document).where(
            Document.event_type == event_type,
            Document.event_id == event_id,
            Document.doc_type == doc_type,
        )
    )
    if existing:
        return existing

    settings = get_settings()
    fy = current_financial_year()
    number = _next_sequence_number(db, doc_type, fy)

    subtotal = Decimal("0.00")
    tax_total = Decimal("0.00")
    built_items: List[DocumentItem] = []

    for spec in items_spec:
        qty = q3(spec.get("qty", 1))
        rate = q2(spec.get("rate", 0))
        tax_rate = q2(spec.get("tax_rate", 0))
        line_base = q2(qty * rate)
        line_tax = q2(line_base * tax_rate / Decimal("100"))
        line_total = q2(line_base + line_tax)
        subtotal += line_base
        tax_total += line_tax
        built_items.append(
            DocumentItem(
                description=str(spec["description"])[:255],
                hsn_code=str(spec.get("hsn_code", "0702"))[:30],
                qty=qty,
                unit=str(spec.get("unit", "unit"))[:30],
                rate=rate,
                tax_rate=tax_rate,
                tax_amount=line_tax,
                amount=line_total,
            )
        )

    raw_total = subtotal + tax_total - q2(discount) + q2(fee) - q2(advance_adjusted)
    if raw_total < Decimal("0.00"):
        raw_total = Decimal("0.00")
    rounded_total = raw_total.quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    round_off = q2(rounded_total - raw_total)
    grand_total = q2(raw_total + round_off)

    meta = dict(metadata or {})
    meta["amount_in_words"] = amount_in_words_inr(grand_total)
    meta["is_simulated"] = True

    qr_url = f"{settings.PUBLIC_APP_URL}/verify/{quote(number, safe='')}"
    hash_payload = json.dumps(
        {
            "number": number,
            "doc_type": doc_type,
            "issuer_id": issuer_id,
            "recipient_id": recipient_id,
            "subtotal": str(subtotal),
            "tax_total": str(tax_total),
            "grand_total": str(grand_total),
            "event_type": event_type,
            "event_id": event_id,
        },
        sort_keys=True,
    )
    sha256 = hashlib.sha256(hash_payload.encode("utf-8")).hexdigest()

    lang = language if language in {"en", "kn", "hi"} else "en"
    doc = Document(
        doc_type=doc_type,
        number=number,
        financial_year=fy,
        event_type=event_type,
        event_id=event_id,
        issuer_id=issuer_id,
        recipient_id=recipient_id,
        transaction_id=transaction_id,
        shipment_id=shipment_id,
        order_id=order_id,
        early_order_id=early_order_id,
        wallet_transaction_id=wallet_transaction_id,
        reward_id=reward_id,
        subtotal=q2(subtotal),
        tax_total=q2(tax_total),
        discount=q2(discount),
        fee=q2(fee),
        advance_adjusted=q2(advance_adjusted),
        round_off=round_off,
        grand_total=grand_total,
        currency="INR",
        status=status_val,
        language=lang,
        is_simulated=True,
        sha256=sha256,
        qr_payload=qr_url,
        parent_document_id=parent_document_id,
        metadata_json=meta,
        items=built_items,
    )
    try:
        db.add(doc)
        db.flush()
    except IntegrityError:
        db.rollback()
        existing_retry = db.scalar(
            select(Document).where(
                Document.event_type == event_type,
                Document.event_id == event_id,
                Document.doc_type == doc_type,
            )
        )
        if existing_retry:
            return existing_retry
        raise

    doc_dict = serialize_document(doc, db)
    rel_pdf = render_document_pdf(doc_dict, lang=lang)
    doc.pdf_path = str(rel_pdf).replace("\\", "/")
    db.flush()

    if notify_users:
        label = DOC_TYPE_NAMES.get(doc_type, doc_type)
        for uid in {issuer_id, recipient_id}:
            create_notification(
                db,
                uid,
                "document",
                f"{label} Issued: {doc.number}",
                f"Document {doc.number} (INR {grand_total}) is ready to view & download.",
                link_path=f"/app/invoices/{doc.id}",
            )
        recip = db.get(User, recipient_id)
        if recip:
            send_document_email(
                getattr(recip, "email", "") or "",
                f"AgriConnect AI {label}: {doc.number}",
                f"Your {label} {doc.number} for INR {grand_total} has been generated.\nVerify: {qr_url}",
                attachment_path=settings.resolved_storage_dir / rel_pdf,
            )
    return doc


def _get_admin_id(db: Session) -> int:
    admin = db.scalar(select(User).where(User.role == UserRole.ADMIN).limit(1))
    return admin.id if admin else 1


# ---------------------------------------------------------------------------
# Event Trigger Entrypoints
# ---------------------------------------------------------------------------
def issue_bid_accepted_invoice(db: Session, transaction_id: int) -> Optional[Document]:
    """Issue Sales/Purchase Invoice when a farmer accepts a bid (idempotent per transaction)."""
    tx = db.get(Transaction, transaction_id)
    if not tx:
        return None
    listing = db.get(CropListing, tx.listing_id)
    buyer = db.get(User, tx.buyer_id)
    farmer = db.get(User, tx.farmer_id)
    bid = db.get(Bid, tx.bid_id) if tx.bid_id else None

    is_bulk = bool((bid and bid.is_bulk_bid) or (buyer and buyer.role == UserRole.TRADING_CENTRE))
    doc_type = "PINV" if is_bulk else "INV"
    hsn, tax_rate = _tax_for_category(db, listing.category if listing else "Vegetables")
    lang = (buyer.preferred_language if buyer else None) or (farmer.preferred_language if farmer else "en")

    return _create_document_core(
        db,
        doc_type=doc_type,
        event_type="trade_invoice",
        event_id=tx.id,
        issuer_id=tx.farmer_id,
        recipient_id=tx.buyer_id,
        transaction_id=tx.id,
        early_order_id=tx.early_order_id,
        language=lang,
        fee=q2(tx.platform_fee),
        items_spec=[
            {
                "description": f"{listing.crop_name if listing else 'Produce'} (Grade {listing.grade if listing else 'A'})",
                "hsn_code": hsn,
                "qty": tx.quantity,
                "unit": listing.unit if listing else "kg",
                "rate": tx.unit_price,
                "tax_rate": tax_rate,
            }
        ],
        metadata={
            "payment_method": tx.payment_method,
            "payment_status": tx.payment_status,
            "bid_id": tx.bid_id,
            "listing_id": tx.listing_id,
            "receipt_code": tx.receipt_code,
            "crop_name": listing.crop_name if listing else "Produce",
        },
    )


def issue_trade_settled_documents(db: Session, transaction_id: int) -> List[Document]:
    """Issue Final/Sales Invoice (adjusting early-order advance if applicable) + Payment Receipt."""
    tx = db.get(Transaction, transaction_id)
    if not tx:
        return []
    listing = db.get(CropListing, tx.listing_id)
    buyer = db.get(User, tx.buyer_id)
    farmer = db.get(User, tx.farmer_id)
    bid = db.get(Bid, tx.bid_id) if tx.bid_id else None

    docs: List[Document] = []
    advance_adj = Decimal("0.00")
    parent_adv_id = None
    if tx.early_order_id:
        eo = db.get(EarlyOrder, tx.early_order_id)
        if eo:
            advance_adj = q2(eo.advance_amount)
            adv_doc = db.scalar(
                select(Document).where(Document.early_order_id == eo.id, Document.doc_type == "ADV").limit(1)
            )
            parent_adv_id = adv_doc.id if adv_doc else None

    is_bulk = bool((bid and bid.is_bulk_bid) or (buyer and buyer.role == UserRole.TRADING_CENTRE))
    inv_type = "PINV" if is_bulk else "INV"
    hsn, tax_rate = _tax_for_category(db, listing.category if listing else "Vegetables")
    lang = (buyer.preferred_language if buyer else None) or (farmer.preferred_language if farmer else "en")

    inv = _create_document_core(
        db,
        doc_type=inv_type,
        event_type="trade_invoice",
        event_id=tx.id,
        issuer_id=tx.farmer_id,
        recipient_id=tx.buyer_id,
        transaction_id=tx.id,
        early_order_id=tx.early_order_id,
        parent_document_id=parent_adv_id,
        advance_adjusted=advance_adj,
        fee=q2(tx.platform_fee),
        language=lang,
        items_spec=[
            {
                "description": (
                    f"{listing.crop_name if listing else 'Produce'} "
                    f"(Grade {listing.grade if listing else 'A'}"
                    + (", Final Settlement" if advance_adj > 0 else "")
                    + ")"
                ),
                "hsn_code": hsn,
                "qty": tx.quantity,
                "unit": listing.unit if listing else "kg",
                "rate": tx.unit_price,
                "tax_rate": tax_rate,
            }
        ],
        metadata={
            "payment_method": tx.payment_method,
            "payment_status": "paid",
            "bid_id": tx.bid_id,
            "listing_id": tx.listing_id,
            "receipt_code": tx.receipt_code,
            "crop_name": listing.crop_name if listing else "Produce",
            "is_final_early_order_invoice": advance_adj > 0,
        },
    )
    docs.append(inv)

    net_paid_now = max(Decimal("0.00"), q2(tx.gross_amount) - advance_adj)
    rcp = _create_document_core(
        db,
        doc_type="RCP",
        event_type="trade_payment_receipt",
        event_id=tx.id,
        issuer_id=tx.farmer_id,
        recipient_id=tx.buyer_id,
        transaction_id=tx.id,
        early_order_id=tx.early_order_id,
        parent_document_id=inv.id,
        language=lang,
        items_spec=[
            {
                "description": f"Payment Receipt for {inv.number} ({listing.crop_name if listing else 'Produce'})",
                "hsn_code": hsn,
                "qty": Decimal("1.000"),
                "unit": "receipt",
                "rate": net_paid_now,
                "tax_rate": Decimal("0.00"),
            }
        ],
        metadata={
            "payment_method": tx.payment_method,
            "payment_status": "paid",
            "invoice_number": inv.number,
            "receipt_code": tx.receipt_code,
        },
    )
    docs.append(rcp)
    return docs


def issue_early_order_advance_receipt(db: Session, early_order_id: int) -> Optional[Document]:
    eo = db.get(EarlyOrder, early_order_id)
    if not eo:
        return None
    listing = db.get(CropListing, eo.listing_id)
    buyer = db.get(User, eo.buyer_id)
    return _create_document_core(
        db,
        doc_type="ADV",
        event_type="early_order_created",
        event_id=eo.id,
        issuer_id=eo.farmer_id,
        recipient_id=eo.buyer_id,
        early_order_id=eo.id,
        wallet_transaction_id=eo.wallet_hold_tx_id,
        language=buyer.preferred_language if buyer else "en",
        items_spec=[
            {
                "description": f"20% Early-Order Advance for {listing.crop_name if listing else 'Produce'} ({eo.quantity:g} {listing.unit if listing else 'kg'})",
                "hsn_code": "0702",
                "qty": Decimal("1.000"),
                "unit": "advance",
                "rate": eo.advance_amount,
                "tax_rate": Decimal("0.00"),
            }
        ],
        metadata={
            "payment_method": "wallet_escrow_hold",
            "payment_status": "held",
            "harvest_date": eo.harvest_date.isoformat(),
            "locked_price_per_unit": str(q2(eo.locked_price_per_unit)),
            "listing_id": eo.listing_id,
        },
    )


def issue_early_order_credit_note(
    db: Session, early_order_id: int, reason: str, wallet_tx_id: Optional[int] = None
) -> Optional[Document]:
    eo = db.get(EarlyOrder, early_order_id)
    if not eo:
        return None
    adv = db.scalar(
        select(Document).where(Document.early_order_id == eo.id, Document.doc_type == "ADV").limit(1)
    )
    buyer = db.get(User, eo.buyer_id)
    return _create_document_core(
        db,
        doc_type="CN",
        event_type="early_order_cancelled",
        event_id=eo.id,
        issuer_id=eo.farmer_id,
        recipient_id=eo.buyer_id,
        early_order_id=eo.id,
        wallet_transaction_id=wallet_tx_id,
        parent_document_id=adv.id if adv else None,
        language=buyer.preferred_language if buyer else "en",
        items_spec=[
            {
                "description": f"Credit Note & 20% Advance Refund ({reason}) — Early Order #{eo.id}",
                "hsn_code": "0702",
                "qty": Decimal("1.000"),
                "unit": "credit",
                "rate": eo.advance_amount,
                "tax_rate": Decimal("0.00"),
            }
        ],
        metadata={
            "payment_method": "wallet_refund",
            "payment_status": "refunded",
            "reason": reason,
        },
    )


def issue_wallet_topup_receipt(db: Session, wallet_tx_id: int, user_id: int) -> Optional[Document]:
    wtx = db.get(WalletTransaction, wallet_tx_id)
    if not wtx:
        return None
    user = db.get(User, user_id)
    return _create_document_core(
        db,
        doc_type="TOP",
        event_type="wallet_topup",
        event_id=wtx.id,
        issuer_id=_get_admin_id(db),
        recipient_id=user_id,
        wallet_transaction_id=wtx.id,
        language=user.preferred_language if user else "en",
        items_spec=[
            {
                "description": f"Prepaid Wallet Top-Up ({wtx.gateway_label})",
                "hsn_code": "9971",
                "qty": Decimal("1.000"),
                "unit": "topup",
                "rate": wtx.amount,
                "tax_rate": Decimal("0.00"),
            }
        ],
        metadata={
            "payment_method": wtx.gateway_label,
            "payment_status": wtx.status,
            "receipt_no": wtx.receipt_no,
            "balance_after": str(q2(wtx.balance_after)),
        },
    )


def issue_shipment_freight_invoice(db: Session, shipment_id: int) -> Optional[Document]:
    s = db.get(Shipment, shipment_id)
    if not s:
        return None
    assign = db.scalar(select(DeliveryAssignment).where(DeliveryAssignment.shipment_id == s.id))
    partner = db.get(LogisticsPartner, assign.partner_id) if assign else None
    vehicle = db.get(Vehicle, assign.vehicle_id) if assign else None
    issuer_id = partner.user_id if partner else _get_admin_id(db)
    req_user = db.get(User, s.requester_id)

    base_fare = q2(vehicle.base_fare if vehicle else 250)
    rate_per_km = q2(vehicle.rate_per_km if vehicle else 18)
    dist = q2(s.estimated_distance_km)
    dist_charge = q2(dist * rate_per_km)
    total_est = q2(s.estimated_charge)
    handling = max(Decimal("0.00"), q2(total_est - base_fare - dist_charge))

    hsn, tax_rate = _tax_for_category(db, "Logistics")
    items = [
        {"description": f"Base Dispatch Charge ({s.requested_vehicle_type})", "hsn_code": hsn, "qty": 1, "unit": "trip", "rate": base_fare, "tax_rate": tax_rate},
        {"description": f"Distance Charge ({s.pickup_address} -> {s.delivery_address})", "hsn_code": hsn, "qty": dist, "unit": "km", "rate": rate_per_km, "tax_rate": tax_rate},
    ]
    if handling > Decimal("0.00"):
        items.append({"description": "Cold-Chain / Special Handling Charge", "hsn_code": hsn, "qty": 1, "unit": "service", "rate": handling, "tax_rate": tax_rate})

    return _create_document_core(
        db,
        doc_type="FRT",
        event_type="shipment_delivered",
        event_id=s.id,
        issuer_id=issuer_id,
        recipient_id=s.requester_id,
        shipment_id=s.id,
        transaction_id=s.transaction_id,
        language=req_user.preferred_language if req_user else "en",
        items_spec=items,
        metadata={
            "payment_method": "wallet_or_settled",
            "payment_status": "delivered",
            "vehicle_type": s.requested_vehicle_type,
            "vehicle_reg": vehicle.registration_no if vehicle else "Fleet Unit",
            "distance_km": str(dist),
        },
    )


def issue_store_order_documents(db: Session, order_id: int, reward_id: Optional[int] = None) -> List[Document]:
    order = db.get(Order, order_id)
    if not order:
        return []
    user = db.get(User, order.user_id)
    admin_id = _get_admin_id(db)
    hsn, tax_rate = _tax_for_category(db, "Equipment")

    items_spec = []
    for item in order.items_json or []:
        items_spec.append(
            {
                "description": item.get("name", "Equipment Item"),
                "hsn_code": hsn,
                "qty": item.get("quantity", 1),
                "unit": "unit",
                "rate": item.get("unit_price", 0),
                "tax_rate": tax_rate,
            }
        )
    if order.points_used > 0:
        items_spec.append(
            {
                "description": f"Loyalty Points Redeemed ({order.points_used} non-cash credits = -INR {order.points_discount:.2f})",
                "hsn_code": "9999",
                "qty": 1,
                "unit": "credit",
                "rate": Decimal("0.00"),
                "tax_rate": Decimal("0.00"),
            }
        )

    total_discount = q2(order.discount_amount) + q2(order.points_discount)
    docs: List[Document] = []
    tax_inv = _create_document_core(
        db,
        doc_type="TAX",
        event_type="store_order_placed",
        event_id=order.id,
        issuer_id=admin_id,
        recipient_id=order.user_id,
        order_id=order.id,
        discount=total_discount,
        language=user.preferred_language if user else "en",
        items_spec=items_spec,
        metadata={
            "payment_method": order.payment_method,
            "payment_status": "paid",
            "tracking_code": order.tracking_code,
            "sponsor_discount": str(q2(order.discount_amount)),
            "points_redeemed": order.points_used,
            "points_discount_non_cash": str(q2(order.points_discount)),
        },
    )
    docs.append(tax_inv)

    if order.points_used > 0 and reward_id:
        vch = _create_document_core(
            db,
            doc_type="VCH",
            event_type="reward_redemption",
            event_id=reward_id,
            issuer_id=admin_id,
            recipient_id=order.user_id,
            order_id=order.id,
            reward_id=reward_id,
            parent_document_id=tax_inv.id,
            language=user.preferred_language if user else "en",
            items_spec=[
                {
                    "description": f"Non-Cash Loyalty Redemption ({order.points_used} pts applied to {order.tracking_code})",
                    "hsn_code": "9999",
                    "qty": order.points_used,
                    "unit": "pts",
                    "rate": Decimal("0.00"),
                    "tax_rate": Decimal("0.00"),
                }
            ],
            metadata={
                "payment_method": "loyalty_credits_non_cash",
                "payment_status": "redeemed",
                "points_used": order.points_used,
                "note": "Loyalty credits only, not cash or loans.",
            },
        )
        docs.append(vch)
    return docs


def issue_admin_credit_note(
    db: Session,
    parent_doc_id: int,
    reason: str,
    amount: Decimal,
    admin_id: int,
) -> Document:
    parent = db.get(Document, parent_doc_id)
    if not parent:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Parent document not found")
    if amount <= Decimal("0.00") or amount > parent.grand_total:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Credit note amount must be > 0 and <= {parent.grand_total}.",
        )
    recipient = db.get(User, parent.recipient_id)
    cn = _create_document_core(
        db,
        doc_type="CN",
        event_type="admin_credit_note",
        event_id=parent.id,
        issuer_id=parent.issuer_id,
        recipient_id=parent.recipient_id,
        transaction_id=parent.transaction_id,
        order_id=parent.order_id,
        shipment_id=parent.shipment_id,
        early_order_id=parent.early_order_id,
        parent_document_id=parent.id,
        language=recipient.preferred_language if recipient else "en",
        items_spec=[
            {
                "description": f"Credit Note against {parent.number}: {reason}",
                "hsn_code": parent.items[0].hsn_code if parent.items else "0702",
                "qty": Decimal("1.000"),
                "unit": "credit",
                "rate": amount,
                "tax_rate": Decimal("0.00"),
            }
        ],
        metadata={
            "payment_method": "credit_adjustment",
            "payment_status": "credited",
            "reason": reason,
            "issued_by_admin_id": admin_id,
        },
    )
    return cn


def log_document_access(
    db: Session,
    document_id: int,
    user_id: Optional[int],
    action: str,
    ip_address: Optional[str] = None,
) -> None:
    db.add(
        DocumentAccessLog(
            document_id=document_id,
            user_id=user_id,
            action=action,
            ip_address=ip_address,
        )
    )
    db.flush()
