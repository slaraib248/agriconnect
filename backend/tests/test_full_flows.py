"""End-to-end API tests covering the 12-step Shivamogga demo scenario and RBAC."""

import asyncio
from datetime import date, timedelta

import httpx

from app.db.base import Base
from app.db.seed import seed_demo_users
from app.db.session import SessionLocal, engine
from app.main import app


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


def test_end_to_end_demo_scenario():
    _reset_and_seed()

    async def _run():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            # 1. Farmer login in Kannada
            farmer = await _login(client, "9845000001", "farmer", "kn")
            f_hdr = {"Authorization": f"Bearer {farmer['access_token']}"}
            assert farmer["user"]["is_free_tier"] is True

            # 2. Farmer lists 200 kg perishable tomatoes
            crop_res = await client.post(
                "/api/v1/crops",
                headers=f_hdr,
                json={
                    "crop_name": "Tomato",
                    "category": "Vegetables",
                    "quantity": 200,
                    "unit": "kg",
                    "grade": "A",
                    "harvest_date": (date.today() + timedelta(days=4)).isoformat(),
                    "expected_price": 23,
                    "minimum_price": 18,
                    "location_name": "Shivamogga",
                    "is_perishable": True,
                    "early_order_enabled": True,
                },
            )
            assert crop_res.status_code == 201, crop_res.text
            listing_id = crop_res.json()["id"]

            # RBAC guard: buyer cannot create crop listing
            buyer1 = await _login(client, "9845000002", "buyer", "en")
            b1_hdr = {"Authorization": f"Bearer {buyer1['access_token']}"}
            forbidden = await client.post(
                "/api/v1/crops",
                headers=b1_hdr,
                json={
                    "crop_name": "Onion",
                    "quantity": 50,
                    "harvest_date": date.today().isoformat(),
                    "expected_price": 25,
                    "minimum_price": 20,
                },
            )
            assert forbidden.status_code == 403

            # 3. Three buyers bid live
            buyer2 = await _login(client, "9845000012", "buyer", "en")
            b2_hdr = {"Authorization": f"Bearer {buyer2['access_token']}"}
            buyer3 = await _login(client, "9845000022", "buyer", "kn")
            b3_hdr = {"Authorization": f"Bearer {buyer3['access_token']}"}

            r1 = await client.post(f"/api/v1/crops/{listing_id}/bids", headers=b1_hdr, json={"amount_per_unit": 19, "quantity": 200})
            r2 = await client.post(f"/api/v1/crops/{listing_id}/bids", headers=b2_hdr, json={"amount_per_unit": 21, "quantity": 200})
            r3 = await client.post(f"/api/v1/crops/{listing_id}/bids", headers=b3_hdr, json={"amount_per_unit": 22.5, "quantity": 200})
            assert r1.status_code == 201
            assert r2.status_code == 201
            assert r3.status_code == 201
            best_bid_id = r3.json()["id"]

            # 4. Farmer accepts best bid -> transaction + points
            acc = await client.post(f"/api/v1/bids/{best_bid_id}/accept", headers=f_hdr)
            assert acc.status_code == 200, acc.text
            tx_id = acc.json()["transaction_id"]
            assert acc.json()["platform_fee"] == 0.0
            assert acc.json()["points_awarded"] == 40

            # 5. Perishable early order on seeded listing #1 -> farmer confirms (+30 pts)
            eo = await client.post("/api/v1/crops/1/early-orders", headers=b1_hdr, json={"quantity": 50})
            assert eo.status_code == 201, eo.text
            eo_id = eo.json()["id"]
            eo_conf = await client.post(f"/api/v1/early-orders/{eo_id}/confirm", headers=f_hdr)
            assert eo_conf.status_code == 200
            assert eo_conf.json()["points_awarded"] == 30

            # 6 & 7. Buyer books refrigerated transport -> Logistics steps status to delivered
            ship = await client.post(
                "/api/v1/logistics/shipments",
                headers=b3_hdr,
                json={
                    "pickup_address": "Shivamogga",
                    "delivery_address": "Bengaluru",
                    "product_summary": "200 kg Tomatoes",
                    "weight_kg": 200,
                    "requires_refrigeration": True,
                    "requested_vehicle_type": "refrigerated",
                    "transaction_id": tx_id,
                },
            )
            assert ship.status_code == 201, ship.text
            ship_id = ship.json()["id"]
            assert ship.json()["status"] == "assigned"

            logi = await _login(client, "9845000003", "logistics", "kn")
            l_hdr = {"Authorization": f"Bearer {logi['access_token']}"}
            deliv = await client.patch(
                f"/api/v1/logistics/shipments/{ship_id}/status",
                headers=l_hdr,
                json={"status": "delivered"},
            )
            assert deliv.status_code == 200
            assert deliv.json()["latest_gps"]["is_simulated"] is True

            # 8. Drone simulation for seed package
            drn = await client.post(
                "/api/v1/drones/dispatch",
                headers=f_hdr,
                json={"cargo_label": "Certified Tomato Seed Package", "payload_kg": 1.5},
            )
            assert drn.status_code == 200
            assert drn.json()["is_simulated"] is True

            # 9. Buyer pays from sandbox wallet
            pay = await client.post(f"/api/v1/wallets/pay-transaction/{tx_id}", headers=b3_hdr)
            assert pay.status_code == 200, pay.text
            assert pay.json()["status"] == "paid"

            # 11. Verified review between counterparties
            rev = await client.post(
                "/api/v1/reviews",
                headers=b3_hdr,
                json={
                    "reviewee_id": logi["user"]["id"],
                    "rating": 5,
                    "comment": "Cold-chain maintained from Shivamogga to Bengaluru.",
                    "shipment_id": ship_id,
                },
            )
            assert rev.status_code == 201, rev.text

            # 12. AI assistant Kannada query + Market Intelligence
            ai_res = await client.post(
                "/api/v1/ai/chat",
                headers=f_hdr,
                json={"message": "ನನ್ನ ಟೊಮೇಟೊಗೆ ಉತ್ತಮ ಬೆಲೆ ಎಲ್ಲಿ ಸಿಗುತ್ತದೆ?", "language": "kn"},
            )
            assert ai_res.status_code == 200
            assert ai_res.json()["language"] == "kn"
            assert ai_res.json()["detected_crop"] == "Tomato"

            intel = await client.get("/api/v1/intelligence/markets?crop=Tomato&origin=Shivamogga&quantity_kg=200")
            assert intel.status_code == 200
            assert len(intel.json()["market_comparison"]) >= 3
            assert len(intel.json()["forecast"]["forecast"]) == 4

            # 13. Early-order harvest-failure 20% advance refund + Trading Centre + Freight Intel
            eo2 = await client.post("/api/v1/crops/1/early-orders", headers=b1_hdr, json={"quantity": 20})
            assert eo2.status_code == 201
            eo2_id = eo2.json()["id"]
            ref = await client.post(f"/api/v1/early-orders/{eo2_id}/reject", headers=f_hdr)
            assert ref.status_code == 200
            assert ref.json()["refunded_amount"] == eo2.json()["advance_amount"]

            tc_user = await _login(client, "9845000004", "trading_centre", "en")
            tc_hdr = {"Authorization": f"Bearer {tc_user['access_token']}"}
            tc_ov = await client.get("/api/v1/trading-centre/overview", headers=tc_hdr)
            assert tc_ov.status_code == 200
            assert len(tc_ov.json()["aggregated_early_order_demand"]) >= 1

            fr = await client.get("/api/v1/logistics/freight-intelligence", headers=l_hdr)
            assert fr.status_code == 200
            assert len(fr.json()["four_week_load_forecast"]) == 4

            # 14. Admin verification, dispute & review moderation
            adm = await _login(client, "9845000005", "admin", "en")
            a_hdr = {"Authorization": f"Bearer {adm['access_token']}"}
            adm_ov = await client.get("/api/v1/admin/overview", headers=a_hdr)
            assert adm_ov.status_code == 200
            assert adm_ov.json()["metrics"]["total_transactions"] >= 1

    asyncio.run(_run())
