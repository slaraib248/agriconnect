"""Unit and integration tests for Automated Invoices, Credit Notes, QR Verification, and Reports."""

import asyncio
from datetime import date, timedelta
from decimal import Decimal

import httpx

from app.db.base import Base
from app.db.seed import seed_demo_users
from app.db.session import SessionLocal, engine
from app.main import app
from app.services.document_service import issue_wallet_topup_receipt, q2


def _reset_and_seed() -> None:
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_demo_users(db)
    finally:
        db.close()


async def _login(client: httpx.AsyncClient, mobile: str, role: str, lang: str = "en") -> dict:
    r = await client.post(
        "/api/v1/auth/verify-otp",
        json={"mobile": mobile, "role": role, "otp": "123456", "preferred_language": lang},
    )
    assert r.status_code == 200, r.text
    return r.json()


def test_sequential_numbering_and_idempotency():
    _reset_and_seed()
    db = SessionLocal()
    try:
        from app.models.commerce import WalletTransaction
        from app.models.user import User

        buyer = db.query(User).filter(User.mobile == "9845000002").first()
        wtx = db.query(WalletTransaction).filter(WalletTransaction.tx_type == "topup").first()
        assert buyer and wtx

        doc1 = issue_wallet_topup_receipt(db, wtx.id, buyer.id)
        doc2 = issue_wallet_topup_receipt(db, wtx.id, buyer.id)
        db.commit()
        assert doc1 is not None and doc2 is not None
        assert doc1.id == doc2.id
        assert doc1.number == doc2.number
        assert doc1.number.startswith("AGC/TOP/")
        assert len(doc1.sha256) == 64
    finally:
        db.close()


def test_invoices_credit_notes_idor_and_reports_e2e():
    _reset_and_seed()

    async def _run():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            farmer = await _login(client, "9845000001", "farmer", "kn")
            f_hdr = {"Authorization": f"Bearer {farmer['access_token']}"}
            buyer1 = await _login(client, "9845000002", "buyer", "en")
            b1_hdr = {"Authorization": f"Bearer {buyer1['access_token']}"}
            buyer2 = await _login(client, "9845000012", "buyer", "en")
            b2_hdr = {"Authorization": f"Bearer {buyer2['access_token']}"}
            logi = await _login(client, "9845000003", "logistics", "en")
            l_hdr = {"Authorization": f"Bearer {logi['access_token']}"}
            admin = await _login(client, "9845000005", "admin", "en")
            a_hdr = {"Authorization": f"Bearer {admin['access_token']}"}

            # 1. Admin configures tax setting (Decimal precision check)
            tax_put = await client.put(
                "/api/admin/tax-settings",
                headers=a_hdr,
                json=[{"category": "Vegetables", "hsn_code": "0702", "rate": "0.00", "exempt": True, "notes": "Fresh produce"}],
            )
            assert tax_put.status_code == 200
            assert "Tax treatment configurable" in tax_put.json()["advisory_note"]

            # Non-admin blocked from tax settings
            assert (await client.get("/api/admin/tax-settings", headers=b1_hdr)).status_code == 403

            # 2. Wallet top-up -> Top-up Receipt
            top = await client.post("/api/v1/wallets/topup", headers=b1_hdr, json={"amount": 1500})
            assert top.status_code == 200
            top_doc_id = top.json()["document_id"]
            top_doc_no = top.json()["document_number"]
            assert top_doc_no.startswith("AGC/TOP/")

            # IDOR check: Buyer 2 cannot view Buyer 1's wallet top-up receipt
            assert (await client.get(f"/api/documents/{top_doc_id}", headers=b2_hdr)).status_code == 403

            # Signed PDF download + Kannada PDF render check
            doc_detail = await client.get(f"/api/documents/{top_doc_id}", headers=b1_hdr)
            assert doc_detail.status_code == 200
            signed_url = doc_detail.json()["signed_pdf_url"]
            pdf_res = await client.get(f"{signed_url}&lang=kn")
            assert pdf_res.status_code == 200
            assert pdf_res.headers["content-type"] == "application/pdf"
            assert pdf_res.content.startswith(b"%PDF")

            # Public QR verification check (non-sensitive masked data)
            ver = await client.get(f"/api/verify/{top_doc_no}")
            assert ver.status_code == 200
            assert ver.json()["authentic"] is True
            assert "9845" not in str(ver.json())

            # 3. Bid accepted + paid -> Sales Invoice + Payment Receipt
            crop_res = await client.post(
                "/api/v1/crops",
                headers=f_hdr,
                json={
                    "crop_name": "Tomato",
                    "category": "Vegetables",
                    "quantity": 200,
                    "unit": "kg",
                    "grade": "A",
                    "harvest_date": (date.today() + timedelta(days=3)).isoformat(),
                    "expected_price": 23,
                    "minimum_price": 18,
                    "location_name": "Shivamogga",
                    "is_perishable": True,
                },
            )
            lid = crop_res.json()["id"]
            b_res = await client.post(f"/api/v1/crops/{lid}/bids", headers=b1_hdr, json={"amount_per_unit": 22, "quantity": 200})
            acc = await client.post(f"/api/v1/bids/{b_res.json()['id']}/accept", headers=f_hdr)
            assert acc.status_code == 200
            tx_id = acc.json()["transaction_id"]
            assert acc.json()["invoice_number"].startswith("AGC/INV/")

            pay = await client.post(f"/api/v1/wallets/pay-transaction/{tx_id}", headers=b1_hdr)
            assert pay.status_code == 200
            assert any(n.startswith("AGC/RCP/") for n in pay.json()["document_numbers"])

            # 4. Early order advance -> cancel -> Credit Note
            eo = await client.post("/api/v1/crops/1/early-orders", headers=b1_hdr, json={"quantity": 40})
            assert eo.status_code == 201
            assert eo.json()["advance_document_number"].startswith("AGC/ADV/")
            eo_rej = await client.post(f"/api/v1/early-orders/{eo.json()['id']}/reject", headers=f_hdr)
            assert eo_rej.status_code == 200
            assert eo_rej.json()["credit_note_number"].startswith("AGC/CN/")

            # 5. Shipment delivered -> Freight Invoice
            ship = await client.post(
                "/api/v1/logistics/shipments",
                headers=b1_hdr,
                json={
                    "pickup_address": "Shivamogga",
                    "delivery_address": "Bengaluru",
                    "product_summary": "200 kg Tomatoes",
                    "weight_kg": 200,
                    "requires_refrigeration": True,
                    "requested_vehicle_type": "refrigerated",
                },
            )
            sid = ship.json()["id"]
            deliv = await client.patch(f"/api/v1/logistics/shipments/{sid}/status", headers=l_hdr, json={"status": "delivered"})
            assert deliv.status_code == 200
            frt_docs = await client.get(f"/api/documents?shipment_id={sid}", headers=l_hdr)
            assert len(frt_docs.json()) == 1
            assert frt_docs.json()[0]["doc_type"] == "FRT"

            # 6. Admin Credit Note + Reconciliation + Reports (PDF, CSV, XLSX)
            cn_admin = await client.post(
                f"/api/admin/documents/{frt_docs.json()[0]['id']}/credit-note",
                headers=a_hdr,
                json={"reason": "Detention charge adjustment", "amount": "150.00"},
            )
            assert cn_admin.status_code == 200
            assert q2(cn_admin.json()["grand_total"]) == Decimal("150.00")

            for fmt in ("pdf", "csv", "xlsx"):
                rep = await client.post(
                    "/api/reports/generate",
                    headers=a_hdr,
                    json={"report_type": "admin_reconciliation", "format": fmt, "filters": {}},
                )
                assert rep.status_code == 200
                dl = await client.get(rep.json()["download_url"], headers=a_hdr)
                assert dl.status_code == 200

            # 7. Schedule preference
            sched = await client.post(
                "/api/report-schedules",
                headers=f_hdr,
                json={"report_type": "farmer_sales", "frequency": "monthly", "delivery": "in_app", "is_active": True},
            )
            assert sched.status_code == 200

    asyncio.run(_run())
