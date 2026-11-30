"""Phase 2 tests: Dataset import pipeline, quarantine, approve/rollback, model retrain, and Test Lab."""

import asyncio
import io
import json
import zipfile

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
    otp_res = await client.post("/api/v1/auth/request-otp", json={"mobile": mobile, "role": role})
    assert otp_res.status_code == 200
    ver_res = await client.post(
        "/api/v1/auth/verify-otp",
        json={"mobile": mobile, "otp": otp_res.json()["demo_otp_hint"], "role": role},
    )
    assert ver_res.status_code == 200
    return {"Authorization": f"Bearer {ver_res.json()['access_token']}"}


def test_datasets_rbac_non_admin_blocked():
    _prepare_db()

    async def _run():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            farmer_h = await _login(client, "9876543210", "farmer")
            assert (await client.get("/api/v1/datasets", headers=farmer_h)).status_code == 403
            assert (await client.post("/api/v1/models/retrain", headers=farmer_h, json={})).status_code == 403
            assert (await client.post("/api/v1/testlab/run", headers=farmer_h, json={"category": "all"})).status_code == 403

    asyncio.run(_run())


def test_dataset_upload_quarantine_approve_rollback_and_formats():
    _prepare_db()

    async def _run():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            admin_h = await _login(client, "9900000001", "admin")

            # 1. Sample CSV with quintal -> kg normalization
            csv_bytes = (
                "Commodity,Market,District,State,Min_Price,Modal_Price,Max_Price,Unit,Arrival_Date\n"
                "Tomatoes,Shivamogga,Shivamogga,Karnataka,1800,2000,2200,Quintal,2026-10-01\n"
                "Paddy(Dhan)(Common),Davanagere,Davanagere,Karnataka,2100,2300,2500,Quintal,2026-10-02\n"
            ).encode("utf-8")
            up = await client.post(
                "/api/v1/datasets/upload",
                headers=admin_h,
                files={"file": ("agmarknet_oct.csv", csv_bytes, "text/csv")},
                data={"name": "Agmarknet Oct 2026", "licence": "OGDL India"},
            )
            assert up.status_code == 200
            ds = up.json()
            assert ds["rows_valid"] == 2
            assert ds["quality_score"] == 100.0
            ds_id = ds["id"]

            det = await client.get(f"/api/v1/datasets/{ds_id}", headers=admin_h)
            assert det.status_code == 200
            norm0 = det.json()["staging_preview"][0]["normalized"]
            assert norm0["crop_name"] == "Tomato"
            assert norm0["unit"] == "kg"
            assert norm0["modal_price"] == 20.0

            # Approve -> market_prices & intelligence attribution
            app_res = await client.post(f"/api/v1/datasets/{ds_id}/approve", headers=admin_h)
            assert app_res.status_code == 200
            assert app_res.json()["inserted_rows"] == 2

            intel = await client.get("/api/v1/intelligence/markets?crop=Tomato&origin=Shivamogga", headers=admin_h)
            assert intel.status_code == 200
            assert "Source: Agmarknet Oct 2026" in intel.json()["dataset_attribution"]

            # Rollback removes its rows cleanly
            rb = await client.post(f"/api/v1/datasets/{ds_id}/rollback", headers=admin_h)
            assert rb.status_code == 200
            assert rb.json()["status"] == "rolled_back"
            assert rb.json()["removed_rows"] == 2

            # 2. Bad fixture quarantine test
            bad_res = await client.post(
                "/api/v1/datasets/import-sample",
                headers=admin_h,
                json={"sample_name": "bad_agmarknet.csv"},
            )
            assert bad_res.status_code == 200
            bad_ds = bad_res.json()
            assert bad_ds["rows_quarantined"] >= 4
            bad_det = (await client.get(f"/api/v1/datasets/{bad_ds['id']}", headers=admin_h)).json()
            reasons = " | ".join(q["reason"] for q in bad_det["quarantine_rows"])
            assert "Prices must be > 0" in reasons
            assert "Future date not allowed" in reasons
            assert "Price ordering violated" in reasons
            assert "Duplicate entry" in reasons

            # 3. JSON & ZIP upload support
            json_bytes = json.dumps([
                {
                    "crop_name": "Onion",
                    "market_name": "Hubballi",
                    "min_price": 22,
                    "modal_price": 25,
                    "max_price": 28,
                    "unit": "kg",
                    "recorded_date": "2026-10-05",
                }
            ]).encode("utf-8")
            up_json = await client.post(
                "/api/v1/datasets/upload",
                headers=admin_h,
                files={"file": ("onion.json", json_bytes, "application/json")},
                data={"name": "JSON Onion"},
            )
            assert up_json.status_code == 200
            assert up_json.json()["rows_valid"] == 1

            zbuf = io.BytesIO()
            with zipfile.ZipFile(zbuf, "w") as zf:
                zf.writestr("inner.csv", csv_bytes)
            up_zip = await client.post(
                "/api/v1/datasets/upload",
                headers=admin_h,
                files={"file": ("bundle.zip", zbuf.getvalue(), "application/zip")},
                data={"name": "ZIP Bundle"},
            )
            assert up_zip.status_code == 200
            assert up_zip.json()["rows_valid"] == 2

            # 4. Kaggle missing keys & URL allowlist enforcement
            kag = await client.post(
                "/api/v1/datasets/import-kaggle",
                headers=admin_h,
                json={"slug": "demo/agmarknet-prices"},
            )
            assert kag.status_code == 400
            assert "KAGGLE_USERNAME" in kag.json()["detail"]

            bad_url = await client.post(
                "/api/v1/datasets/import-url",
                headers=admin_h,
                json={"url": "https://evil-untrusted-example.com/prices.csv"},
            )
            assert bad_url.status_code == 400
            assert "DATASET_URL_ALLOWLIST" in bad_url.json()["detail"]

    asyncio.run(_run())


def test_model_retrain_and_testlab_runner():
    _prepare_db()

    async def _run():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            admin_h = await _login(client, "9900000001", "admin")

            # Too little data message
            insuff = await client.post(
                "/api/v1/models/retrain",
                headers=admin_h,
                json={"min_rows": 99999},
            )
            assert insuff.status_code == 200
            assert insuff.json()["status"] == "insufficient_data"
            assert insuff.json()["promoted"] is False

            # Normal retrain on seeded market_prices
            ret = await client.post("/api/v1/models/retrain", headers=admin_h, json={"min_rows": 8})
            assert ret.status_code == 200
            body = ret.json()
            assert body["status"] in ("promoted", "rejected")
            assert "mae" in body["model"] and "rmse" in body["model"] and "mape" in body["model"]

            reg = await client.get("/api/v1/models/registry", headers=admin_h)
            assert reg.status_code == 200
            assert len(reg.json()) >= 1

            # Test Lab YAML cases + run all + history + CSV export
            cases = await client.get("/api/v1/testlab/cases", headers=admin_h)
            assert cases.status_code == 200
            assert len(cases.json()) >= 7

            run_res = await client.post("/api/v1/testlab/run", headers=admin_h, json={"category": "all"})
            assert run_res.status_code == 200
            rdata = run_res.json()
            assert rdata["total_cases"] >= 7
            assert rdata["failed_cases"] == 0, f"Test Lab failures: {rdata['results']}"

            hist = await client.get("/api/v1/testlab/history", headers=admin_h)
            assert hist.status_code == 200
            assert len(hist.json()) >= 1

            csv_res = await client.get("/api/v1/testlab/export.csv", headers=admin_h)
            assert csv_res.status_code == 200
            assert "case_id" in csv_res.text

    asyncio.run(_run())
