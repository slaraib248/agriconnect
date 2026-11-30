"""Phase 1 tests: health check, demo OTP auth, free farmer tier, and language registry."""

import asyncio

import httpx

from app.db.base import Base
from app.db.seed import seed_demo_users
from app.db.session import SessionLocal, engine
from app.main import app


def _prepare_db() -> None:
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_demo_users(db)
    finally:
        db.close()


def test_health_and_languages():
    _prepare_db()

    async def _run():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            res = await client.get("/api/v1/health")
            assert res.status_code == 200
            assert res.json()["farmer_tier"] == "always_free"

            langs = await client.get("/api/v1/auth/languages")
            assert langs.status_code == 200
            data = langs.json()
            assert set(data["active_codes"]) == {"en", "kn", "hi"}
            assert len(data["languages"]) >= 22

    asyncio.run(_run())


def test_otp_login_and_rbac_farmer():
    _prepare_db()

    async def _run():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            otp_res = await client.post(
                "/api/v1/auth/request-otp",
                json={"mobile": "9845000001", "role": "farmer"},
            )
            assert otp_res.status_code == 200
            assert otp_res.json()["is_simulated"] is True

            verify_res = await client.post(
                "/api/v1/auth/verify-otp",
                json={
                    "mobile": "9845000001",
                    "role": "farmer",
                    "otp": "123456",
                    "preferred_language": "kn",
                },
            )
            assert verify_res.status_code == 200
            body = verify_res.json()
            assert body["user"]["is_free_tier"] is True
            assert body["user"]["preferred_language"] == "kn"

            me_res = await client.get(
                "/api/v1/auth/me",
                headers={"Authorization": f"Bearer {body['access_token']}"},
            )
            assert me_res.status_code == 200
            assert me_res.json()["role"] == "farmer"

    asyncio.run(_run())


def test_wallet_topup_buyer_only_rbac():
    _prepare_db()

    async def _login(client: httpx.AsyncClient, mobile: str, role: str) -> dict[str, str]:
        otp = await client.post("/api/v1/auth/request-otp", json={"mobile": mobile, "role": role})
        ver = await client.post(
            "/api/v1/auth/verify-otp",
            json={"mobile": mobile, "role": role, "otp": otp.json()["demo_otp_hint"]},
        )
        return {"Authorization": f"Bearer {ver.json()['access_token']}"}

    async def _run():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            for mobile, role in [
                ("9845000001", "farmer"),
                ("9845000005", "logistics"),
                ("9900000001", "admin"),
            ]:
                headers = await _login(client, mobile, role)
                topup = await client.post("/api/v1/wallets/topup", headers=headers, json={"amount": 1000})
                assert topup.status_code == 403, f"Expected 403 for {role}, got {topup.status_code}"
                pay = await client.post("/api/v1/wallets/pay-transaction/1", headers=headers)
                assert pay.status_code == 403, f"Expected 403 on pay-transaction for {role}, got {pay.status_code}"

            buyer_headers = await _login(client, "9845000002", "buyer")
            buyer_topup = await client.post("/api/v1/wallets/topup", headers=buyer_headers, json={"amount": 1000})
            assert buyer_topup.status_code == 200
            assert buyer_topup.json()["amount"] == 1000.0

    asyncio.run(_run())
