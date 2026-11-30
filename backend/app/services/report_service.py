"""Role-scoped transaction reporting, Admin reconciliation, and PDF/CSV/XLSX export."""

from collections import defaultdict
import csv
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any, Dict, List, Optional
import uuid

from openpyxl import Workbook
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.pdfgen import canvas
from sqlalchemy import desc, or_, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.commerce import Reward, Wallet, WalletTransaction
from app.models.documents import Document, ReportRun
from app.models.logistics import DeliveryAssignment, LogisticsPartner, Shipment, ShipmentStatus
from app.models.market import Bid, BidStatus, CropListing, EarlyOrder, MarketPrice, Transaction
from app.models.platform import AdminRecord
from app.models.user import User, UserRole
from app.services.document_service import q2
from app.services.pdf_service import FOREST_GREEN, MARIGOLD_GOLD, ensure_fonts_registered


def _parse_dt(val: Optional[str]) -> Optional[datetime]:
    if not val:
        return None
    try:
        dt = datetime.fromisoformat(val)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except ValueError:
        return None


def _in_filters(
    *,
    created_at: datetime,
    amount: Decimal,
    crop_name: str = "",
    counterparty: str = "",
    status_val: str = "",
    tx_type: str = "",
    filters: Dict[str, Any],
) -> bool:
    dt_from = _parse_dt(filters.get("date_from"))
    dt_to = _parse_dt(filters.get("date_to"))
    c_dt = created_at if created_at.tzinfo else created_at.replace(tzinfo=timezone.utc)
    if dt_from and c_dt < dt_from:
        return False
    if dt_to and c_dt > dt_to:
        return False
    if filters.get("crop") and filters["crop"].lower() not in crop_name.lower():
        return False
    if filters.get("counterparty") and filters["counterparty"].lower() not in counterparty.lower():
        return False
    if filters.get("status") and filters["status"] != "all" and filters["status"].lower() != status_val.lower():
        return False
    if filters.get("tx_type") and filters["tx_type"] != "all" and filters["tx_type"].lower() != tx_type.lower():
        return False
    if filters.get("min_amount") is not None and amount < q2(filters["min_amount"]):
        return False
    if filters.get("max_amount") is not None and amount > q2(filters["max_amount"]):
        return False
    return True


def build_reconciliation(db: Session) -> Dict[str, Any]:
    """Compare wallet settlements, closed transactions, and issued invoices for mismatches."""
    txs = db.scalars(select(Transaction).order_by(desc(Transaction.id))).all()
    docs = db.scalars(select(Document)).all()
    wallets = db.scalars(select(Wallet)).all()
    w_txs = db.scalars(select(WalletTransaction)).all()

    inv_by_tx: Dict[int, List[Document]] = defaultdict(list)
    for d in docs:
        if d.transaction_id:
            inv_by_tx[d.transaction_id].append(d)

    wtx_by_tx: Dict[int, List[WalletTransaction]] = defaultdict(list)
    for wt in w_txs:
        if wt.reference_type == "transaction" and wt.reference_id:
            wtx_by_tx[wt.reference_id].append(wt)

    mismatches: List[Dict[str, Any]] = []
    matched_count = 0
    for t in txs:
        t_docs = inv_by_tx.get(t.id, [])
        has_inv = any(d.doc_type in {"INV", "PINV"} for d in t_docs)
        has_rcp = any(d.doc_type == "RCP" for d in t_docs)
        t_wtx = wtx_by_tx.get(t.id, [])
        debit_sum = sum((q2(w.amount) for w in t_wtx if w.tx_type == "debit"), Decimal("0.00"))
        gross = q2(t.gross_amount)

        issues = []
        if not has_inv:
            issues.append("Missing Sales/Purchase Invoice")
        if t.payment_status == "paid":
            if not has_rcp:
                issues.append("Missing Payment Receipt")
            if debit_sum != gross:
                issues.append(f"Wallet debit ({debit_sum}) != Transaction gross ({gross})")

        if issues:
            mismatches.append(
                {
                    "transaction_id": t.id,
                    "receipt_code": t.receipt_code,
                    "gross_amount": str(gross),
                    "wallet_debit": str(debit_sum),
                    "payment_status": t.payment_status,
                    "issues": issues,
                }
            )
        else:
            matched_count += 1

    total_wallet_avail = sum((q2(w.available_balance) for w in wallets), Decimal("0.00"))
    total_wallet_held = sum((q2(w.held_balance) for w in wallets), Decimal("0.00"))
    return {
        "transactions_checked": len(txs),
        "matched_count": matched_count,
        "mismatch_count": len(mismatches),
        "mismatches": mismatches,
        "total_wallet_available": str(total_wallet_avail),
        "total_wallet_held": str(total_wallet_held),
        "total_wallet_liability": str(total_wallet_avail + total_wallet_held),
        "is_simulated": True,
    }


def compute_role_report(
    db: Session,
    user: User,
    report_type: str,
    filters: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Build role-scoped filtered report summary, chart series, and tabular rows."""
    flt = filters or {}
    rows: List[Dict[str, Any]] = []
    chart_buckets: Dict[str, Decimal] = defaultdict(lambda: Decimal("0.00"))
    summary: Dict[str, Any] = {}
    extra: Dict[str, Any] = {}

    if user.role == UserRole.FARMER:
        txs = db.scalars(select(Transaction).where(Transaction.farmer_id == user.id).order_by(desc(Transaction.id))).all()
        total_earnings = Decimal("0.00")
        pending_amt = Decimal("0.00")
        for t in txs:
            lst = db.get(CropListing, t.listing_id)
            buyer = db.get(User, t.buyer_id)
            crop = lst.crop_name if lst else "Produce"
            b_name = buyer.full_name if buyer else f"Buyer #{t.buyer_id}"
            amt = q2(t.net_farmer_payout)
            if not _in_filters(
                created_at=t.created_at,
                amount=amt,
                crop_name=crop,
                counterparty=b_name,
                status_val=t.payment_status,
                tx_type="sale",
                filters=flt,
            ):
                continue
            if t.payment_status == "paid":
                total_earnings += amt
            else:
                pending_amt += amt
            chart_buckets[crop] += amt
            rows.append(
                {
                    "date": t.created_at.strftime("%Y-%m-%d"),
                    "ref": t.receipt_code,
                    "type": "sale",
                    "crop": crop,
                    "counterparty": b_name,
                    "qty": t.quantity,
                    "amount_inr": str(amt),
                    "fee_inr": str(q2(t.platform_fee)),
                    "status": t.payment_status,
                }
            )
        eos = db.scalars(select(EarlyOrder).where(EarlyOrder.farmer_id == user.id)).all()
        pts = db.scalars(select(Reward).where(Reward.user_id == user.id)).all()
        summary = {
            "total_sales_count": len(rows),
            "settled_earnings_inr": str(total_earnings),
            "pending_payments_inr": str(pending_amt),
            "early_orders_count": len(eos),
            "reward_points_balance": pts[-1].balance_after if pts else 0,
        }
        extra["early_orders"] = [
            {"id": e.id, "qty": e.quantity, "advance": str(q2(e.advance_amount)), "status": e.status.value}
            for e in eos
        ]
        extra["rewards_ledger"] = [
            {"date": r.created_at.strftime("%Y-%m-%d"), "delta": r.points_delta, "balance": r.balance_after, "desc": r.description}
            for r in pts[-15:]
        ]

    elif user.role == UserRole.BUYER:
        txs = db.scalars(select(Transaction).where(Transaction.buyer_id == user.id).order_by(desc(Transaction.id))).all()
        wallet = db.scalar(select(Wallet).where(Wallet.user_id == user.id))
        wtxs = db.scalars(select(WalletTransaction).where(WalletTransaction.wallet_id == wallet.id)).all() if wallet else []
        bids = db.scalars(select(Bid).where(Bid.buyer_id == user.id)).all()

        total_spend = Decimal("0.00")
        for t in txs:
            lst = db.get(CropListing, t.listing_id)
            farmer = db.get(User, t.farmer_id)
            crop = lst.crop_name if lst else "Produce"
            f_name = farmer.full_name if farmer else f"Farmer #{t.farmer_id}"
            amt = q2(t.gross_amount)
            if not _in_filters(
                created_at=t.created_at,
                amount=amt,
                crop_name=crop,
                counterparty=f_name,
                status_val=t.payment_status,
                tx_type="purchase",
                filters=flt,
            ):
                continue
            total_spend += amt
            chart_buckets[crop] += amt
            rows.append(
                {
                    "date": t.created_at.strftime("%Y-%m-%d"),
                    "ref": t.receipt_code,
                    "type": "purchase",
                    "crop": crop,
                    "counterparty": f_name,
                    "qty": t.quantity,
                    "amount_inr": str(amt),
                    "fee_inr": str(q2(t.platform_fee)),
                    "status": t.payment_status,
                }
            )
        credits = sum((q2(w.amount) for w in wtxs if w.tx_type in {"topup", "refund", "payout"}), Decimal("0.00"))
        debits = sum((q2(w.amount) for w in wtxs if w.tx_type in {"debit", "hold"}), Decimal("0.00"))
        closing = q2(wallet.available_balance) if wallet else Decimal("0.00")
        opening = max(Decimal("0.00"), closing - credits + debits)
        won = sum(1 for b in bids if b.status == BidStatus.ACCEPTED)
        lost = sum(1 for b in bids if b.status in {BidStatus.OUTBID, BidStatus.REJECTED})
        summary = {
            "purchases_count": len(rows),
            "total_spend_inr": str(total_spend),
            "wallet_opening_inr": str(opening),
            "wallet_credits_inr": str(credits),
            "wallet_debits_inr": str(debits),
            "wallet_closing_inr": str(closing),
            "bids_won": won,
            "bids_lost": lost,
        }

    elif user.role == UserRole.LOGISTICS:
        partner = db.scalar(select(LogisticsPartner).where(LogisticsPartner.user_id == user.id))
        assigns = (
            db.scalars(select(DeliveryAssignment).where(DeliveryAssignment.partner_id == partner.id).order_by(desc(DeliveryAssignment.id))).all()
            if partner
            else []
        )
        earned = Decimal("0.00")
        outstanding = Decimal("0.00")
        total_km = Decimal("0.00")
        for a in assigns:
            s = db.get(Shipment, a.shipment_id)
            if not s:
                continue
            req = db.get(User, s.requester_id)
            c_name = req.full_name if req else f"User #{s.requester_id}"
            amt = q2(a.agreed_charge)
            if not _in_filters(
                created_at=s.created_at,
                amount=amt,
                crop_name=s.product_summary,
                counterparty=c_name,
                status_val=s.status.value,
                tx_type="freight",
                filters=flt,
            ):
                continue
            total_km += q2(s.estimated_distance_km)
            if s.status == ShipmentStatus.DELIVERED:
                earned += amt
            else:
                outstanding += amt
            route_lbl = f"{s.pickup_address}->{s.delivery_address}"
            chart_buckets[route_lbl] += amt
            rows.append(
                {
                    "date": s.created_at.strftime("%Y-%m-%d"),
                    "ref": f"SHIP-{s.id}",
                    "type": "freight",
                    "crop": s.product_summary,
                    "counterparty": c_name,
                    "qty": s.estimated_distance_km,
                    "amount_inr": str(amt),
                    "fee_inr": "0.00",
                    "status": s.status.value,
                }
            )
        avg_per_km = q2(earned / total_km) if total_km > 0 else Decimal("0.00")
        summary = {
            "trips_count": len(rows),
            "completed_earnings_inr": str(earned),
            "outstanding_payouts_inr": str(outstanding),
            "total_distance_km": str(total_km),
            "avg_cost_per_km_inr": str(avg_per_km),
        }

    elif user.role == UserRole.TRADING_CENTRE:
        txs = db.scalars(select(Transaction).order_by(desc(Transaction.id))).all()
        eos = db.scalars(select(EarlyOrder)).all()
        bulk_total = Decimal("0.00")
        for t in txs:
            lst = db.get(CropListing, t.listing_id)
            farmer = db.get(User, t.farmer_id)
            crop = lst.crop_name if lst else "Produce"
            f_name = farmer.full_name if farmer else f"Farmer #{t.farmer_id}"
            amt = q2(t.gross_amount)
            if not _in_filters(
                created_at=t.created_at,
                amount=amt,
                crop_name=crop,
                counterparty=f_name,
                status_val=t.payment_status,
                tx_type="bulk_purchase",
                filters=flt,
            ):
                continue
            bulk_total += amt
            chart_buckets[f_name] += amt
            rows.append(
                {
                    "date": t.created_at.strftime("%Y-%m-%d"),
                    "ref": t.receipt_code,
                    "type": "bulk_purchase",
                    "crop": crop,
                    "counterparty": f_name,
                    "qty": t.quantity,
                    "amount_inr": str(amt),
                    "fee_inr": str(q2(t.platform_fee)),
                    "status": t.payment_status,
                }
            )
        fulfilled_eo = sum(1 for e in eos if e.status.value in {"confirmed", "fulfilled"})
        summary = {
            "bulk_trades_count": len(rows),
            "total_volume_inr": str(bulk_total),
            "early_demand_total": len(eos),
            "early_demand_fulfilled": fulfilled_eo,
        }

    else:  # ADMIN
        txs = db.scalars(select(Transaction).order_by(desc(Transaction.id))).all()
        users = db.scalars(select(User)).all()
        wtxs = db.scalars(select(WalletTransaction)).all()
        disputes = db.scalars(select(AdminRecord).where(AdminRecord.action_type == "resolve_dispute")).all()
        gmv = Decimal("0.00")
        fees = Decimal("0.00")
        for t in txs:
            lst = db.get(CropListing, t.listing_id)
            buyer = db.get(User, t.buyer_id)
            crop = lst.crop_name if lst else "Produce"
            b_name = buyer.full_name if buyer else f"Buyer #{t.buyer_id}"
            amt = q2(t.gross_amount)
            if not _in_filters(
                created_at=t.created_at,
                amount=amt,
                crop_name=crop,
                counterparty=b_name,
                status_val=t.payment_status,
                tx_type="trade",
                filters=flt,
            ):
                continue
            gmv += amt
            fees += q2(t.platform_fee)
            chart_buckets[crop] += amt
            rows.append(
                {
                    "date": t.created_at.strftime("%Y-%m-%d"),
                    "ref": t.receipt_code,
                    "type": "trade",
                    "crop": crop,
                    "counterparty": b_name,
                    "qty": t.quantity,
                    "amount_inr": str(amt),
                    "fee_inr": str(q2(t.platform_fee)),
                    "status": t.payment_status,
                }
            )
        refunds_total = sum((q2(w.amount) for w in wtxs if w.tx_type == "refund"), Decimal("0.00"))
        fraud_count = sum(1 for u in users if u.fraud_score >= 0.5)
        recon = build_reconciliation(db)
        extra["reconciliation"] = recon
        top_markets = db.scalars(select(MarketPrice).limit(6)).all()
        summary = {
            "platform_gmv_inr": str(gmv),
            "platform_fees_inr": str(fees),
            "active_users": sum(1 for u in users if u.is_active),
            "refunds_total_inr": str(refunds_total),
            "disputes_count": len(disputes),
            "fraud_flags": fraud_count,
            "wallet_liability_inr": recon["total_wallet_liability"],
            "reconciliation_mismatches": recon["mismatch_count"],
            "top_markets": list({m.market_name for m in top_markets}),
        }

    chart_series = [
        {"name": k, "value": float(v)}
        for k, v in sorted(chart_buckets.items(), key=lambda x: x[1], reverse=True)[:8]
    ]
    return {
        "report_type": report_type,
        "role": user.role.value,
        "is_simulated": True,
        "data_label": "Simulated Demo Ledger & Market Dataset",
        "filters": flt,
        "summary": summary,
        "chart_series": chart_series,
        "rows": rows,
        **extra,
    }


def export_report_file(
    db: Session,
    user: User,
    report_data: Dict[str, Any],
    fmt: str,
) -> ReportRun:
    """Persist report file (PDF, CSV, or XLSX) under STORAGE_DIR/reports and record ReportRun."""
    settings = get_settings()
    rel_dir = Path("reports") / str(user.id)
    abs_dir = settings.resolved_storage_dir / rel_dir
    abs_dir.mkdir(parents=True, exist_ok=True)
    stem = f"{report_data['report_type']}_{uuid.uuid4().hex[:8]}"
    ext = fmt.lower()
    if ext not in {"pdf", "csv", "xlsx"}:
        ext = "pdf"
    rel_path = rel_dir / f"{stem}.{ext}"
    abs_path = settings.resolved_storage_dir / rel_path

    rows = report_data.get("rows", [])
    headers = ["date", "ref", "type", "crop", "counterparty", "qty", "amount_inr", "fee_inr", "status"]

    if ext == "csv":
        with abs_path.open("w", newline="", encoding="utf-8") as fp:
            writer = csv.DictWriter(fp, fieldnames=headers)
            writer.writeheader()
            for r in rows:
                writer.writerow({k: r.get(k, "") for k in headers})

    elif ext == "xlsx":
        wb = Workbook()
        ws = wb.active
        ws.title = "Transaction Report"
        ws.append(["AgriConnect AI Report", report_data["report_type"], "Label", "Simulated"])
        for k, v in report_data.get("summary", {}).items():
            ws.append([str(k), str(v)])
        ws.append([])
        ws.append(headers)
        for r in rows:
            ws.append([r.get(k, "") for k in headers])
        if "reconciliation" in report_data:
            ws_rec = wb.create_sheet("Reconciliation")
            rec = report_data["reconciliation"]
            ws_rec.append(["Transactions Checked", rec["transactions_checked"]])
            ws_rec.append(["Matched", rec["matched_count"]])
            ws_rec.append(["Mismatches", rec["mismatch_count"]])
            ws_rec.append(["Wallet Liability", rec["total_wallet_liability"]])
            ws_rec.append([])
            ws_rec.append(["tx_id", "receipt_code", "gross_amount", "wallet_debit", "status", "issues"])
            for m in rec.get("mismatches", []):
                ws_rec.append([m["transaction_id"], m["receipt_code"], m["gross_amount"], m["wallet_debit"], m["payment_status"], "; ".join(m["issues"])])
        wb.save(str(abs_path))

    else:
        fonts = ensure_fonts_registered()
        c = canvas.Canvas(str(abs_path), pagesize=landscape(A4))
        w, h = landscape(A4)
        c.setFillColor(FOREST_GREEN)
        c.rect(0, h - 64, w, 64, fill=1, stroke=0)
        c.setFillColor(MARIGOLD_GOLD)
        c.rect(0, h - 68, w, 4, fill=1, stroke=0)
        c.setFillColor(colors.white)
        c.setFont(fonts["en"], 16)
        c.drawString(32, h - 36, f"AgriConnect AI — {report_data['report_type'].replace('_', ' ').title()}")
        c.setFont(fonts["en"], 9)
        c.drawRightString(w - 32, h - 36, f"Role: {report_data['role']} | Simulated Demo Data")

        y = h - 92
        c.setFillColor(colors.HexColor("#1c2b1f"))
        c.setFont(fonts["en"], 9)
        summary_line = "  |  ".join(f"{k}: {v}" for k, v in list(report_data.get("summary", {}).items())[:5])
        c.drawString(32, y, summary_line[:130])
        y -= 24

        c.setFillColor(FOREST_GREEN)
        c.rect(32, y - 16, w - 64, 18, fill=1, stroke=0)
        c.setFillColor(colors.white)
        c.setFont(fonts["en"], 8)
        col_x = [38, 108, 195, 275, 395, 540, 600, 675, 740]
        for idx, col_name in enumerate(headers):
            c.drawString(col_x[idx], y - 11, col_name.upper())
        y -= 20

        c.setFillColor(colors.HexColor("#1c2b1f"))
        for r in rows[:22]:
            if y < 50:
                c.showPage()
                y = h - 50
            for idx, col_name in enumerate(headers):
                c.drawString(col_x[idx], y - 10, str(r.get(col_name, ""))[:20])
            y -= 16
        c.showPage()
        c.save()

    run = ReportRun(
        user_id=user.id,
        role=user.role.value,
        report_type=report_data["report_type"],
        filters_json=report_data.get("filters", {}),
        format=ext,
        file_path=str(rel_path).replace("\\", "/"),
        row_count=len(rows),
        is_simulated=True,
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    return run
