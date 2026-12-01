"""Phase 4 tests: 22-language voice pipeline, STT/TTS fallback, glossary, audio cache, and opt-in privacy."""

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


async def _login(client: httpx.AsyncClient, mobile: str, role: str) -> dict[str, str]:
    otp = await client.post("/api/v1/auth/request-otp", json={"mobile": mobile, "role": role})
    ver = await client.post(
        "/api/v1/auth/verify-otp",
        json={"mobile": mobile, "role": role, "otp": otp.json()["demo_otp_hint"]},
    )
    return {"Authorization": f"Bearer {ver.json()['access_token']}"}


def test_voice_23_languages_glossary_and_ask_pipeline():
    _prepare_db()

    async def _run():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            farmer_h = await _login(client, "9845000001", "farmer")
            admin_h = await _login(client, "9900000001", "admin")

            # 1. All 23 languages in registry
            langs = await client.get("/api/voice/languages")
            assert langs.status_code == 200
            items = langs.json()["languages"]
            assert len(items) == 23
            codes = {x["code"] for x in items}
            for req in ("en", "hi", "kn", "ta", "te", "ml", "bn", "mr", "gu", "pa", "or", "ur", "sat"):
                assert req in codes

            # 2. Glossary endpoint
            gloss = await client.get("/api/v1/voice/glossary?language=kn")
            assert gloss.status_code == 200
            assert len(gloss.json()["terms"]) >= 1

            # 3. English & Kannada voice ask -> grounded DB sources + playable cached audio
            ask_en = await client.post(
                "/api/voice/ask",
                headers=farmer_h,
                json={"text": "What is tomato price in Shivamogga?", "language": "en"},
            )
            assert ask_en.status_code == 200
            d_en = ask_en.json()
            assert "rupees" in d_en["spoken_text"]
            assert len(d_en["sources"].get("market_prices", [])) > 0
            assert d_en["audio_url"]
            assert d_en["is_demo_voice"] is True
            assert d_en["recording_saved"] is False

            wav = await client.get(d_en["audio_url"])
            assert wav.status_code == 200
            assert wav.content[:4] == b"RIFF"

            ask_kn = await client.post(
                "/api/voice/ask",
                headers=farmer_h,
                json={"text": "ಶಿವಮೊಗ್ಗದಲ್ಲಿ ಟೊಮೆಟೊ ಬೆಲೆ ಎಷ್ಟು?", "language": "kn"},
            )
            assert ask_kn.status_code == 200
            assert ask_kn.json()["language"] == "kn"
            assert ask_kn.json()["audio_url"]

            # 4. text_only language falls back gracefully with notice
            ask_sat = await client.post(
                "/api/voice/ask",
                headers=farmer_h,
                json={"text": "Tomato price?", "language": "sat"},
            )
            assert ask_sat.status_code == 200
            assert ask_sat.json()["tier"] == "text_only"
            assert ask_sat.json()["fallback_notice"]

            # 5. Audio upload privacy: default save_recording=False vs explicit True
            no_save = await client.post(
                "/api/voice/ask",
                headers=farmer_h,
                files={"audio_file": ("sample.webm", b"FAKEAUDIOBYTES", "audio/webm")},
                data={"language": "en", "save_recording": "false"},
            )
            assert no_save.status_code == 200
            assert no_save.json()["recording_saved"] is False
            assert no_save.json()["stt_provider"] == "demo_voice"

            with_save = await client.post(
                "/api/voice/ask",
                headers=farmer_h,
                files={"audio_file": ("sample.webm", b"FAKEAUDIOBYTES", "audio/webm")},
                data={"language": "en", "save_recording": "true"},
            )
            assert with_save.status_code == 200
            assert with_save.json()["recording_saved"] is True

            # 6. Admin-only capability update
            assert (
                await client.post(
                    "/api/v1/voice/capabilities/test",
                    headers=farmer_h,
                    json={"code": "ta", "tier": "beta"},
                )
            ).status_code == 403
            assert (
                await client.post(
                    "/api/v1/voice/capabilities/test",
                    headers=admin_h,
                    json={"code": "ta", "tier": "beta"},
                )
            ).status_code == 200

            # 7. Run 23-language golden & negative Voice Matrix
            mat = await client.post("/api/v1/voice/run-matrix", headers=admin_h)
            assert mat.status_code == 200
            mdata = mat.json()
            assert mdata["total_languages"] == 23
            assert mdata["negative_total"] == 5
            assert mdata["negative_passed"] == 5

    asyncio.run(_run())
