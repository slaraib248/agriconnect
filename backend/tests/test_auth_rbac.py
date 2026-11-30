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
