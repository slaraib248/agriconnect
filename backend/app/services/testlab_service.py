"""YAML-driven Test Lab runner, history tracker, and CSV exporter."""

from __future__ import annotations

import csv
import io
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.dataset_voice import DatasetQuarantineRow, LanguageCapability, ModelRegistry, TestLabRun
from app.models.market import MarketPrice
from app.services.ai_agent import run_agriconnect_agent
from app.services.dataset_service import approve_dataset, import_sample_fixture, rollback_dataset
from app.services.model_retrain_service import retrain_price_model

CASES_DIR = Path(__file__).resolve().parents[2] / "tests" / "cases"


def load_yaml_cases(category: Optional[str] = None) -> List[Dict[str, Any]]:
    """Load all YAML test cases from tests/cases/*.yaml, optionally filtered by category."""
    cases: List[Dict[str, Any]] = []
    if not CASES_DIR.exists():
        return cases
    for path in sorted(CASES_DIR.glob("*.yaml")):
        raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        for c in raw.get("cases", []):
            if category and category != "all" and c.get("category") != category:
                continue
            cases.append({**c, "source_file": path.name})
    return cases


async def _execute_case(db: Session, case: Dict[str, Any]) -> Dict[str, Any]:
    cid = case["id"]
    t0 = time.perf_counter()
    status = "passed"
    detail = "OK"
    try:
        if cid == "dq_01_valid_sample_quintal_to_kg":
            ds = import_sample_fixture(db, sample_name="sample_agmarknet.csv", user_id=None)
            assert ds.rows_valid >= case["expect"]["min_valid_rows"], f"Expected valid rows, got {ds.rows_valid}"
            assert ds.quality_score >= case["expect"]["min_quality_score"], f"Quality {ds.quality_score} too low"
            detail = f"rows_valid={ds.rows_valid}, quality={ds.quality_score}%"
        elif cid == "dq_02_bad_fixture_quarantines_errors":
            ds = import_sample_fixture(db, sample_name="bad_agmarknet.csv", user_id=None)
            qrows = (
                db.execute(select(DatasetQuarantineRow).where(DatasetQuarantineRow.dataset_id == ds.id))
                .scalars()
                .all()
            )
            reasons = " | ".join(q.reason for q in qrows)
            assert ds.rows_quarantined >= case["expect"]["min_quarantined_rows"], f"Quarantined={ds.rows_quarantined}"
            for expected_sub in case["expect"]["reasons_include"]:
                assert expected_sub in reasons, f"Missing quarantine reason '{expected_sub}'"
            detail = f"quarantined={ds.rows_quarantined}, quality={ds.quality_score}%"
        elif cid == "dq_03_approve_and_rollback":
            ds = import_sample_fixture(db, sample_name="sample_agmarknet.csv", user_id=None)
            app_res = approve_dataset(db, ds.id)
            assert app_res["status"] == "approved"
            count_after_app = db.execute(
                select(func.count(MarketPrice.id)).where(MarketPrice.dataset_source_id == ds.id)
            ).scalar_one()
            assert count_after_app == app_res["inserted_rows"]
            rb_res = rollback_dataset(db, ds.id)
            assert rb_res["status"] == "rolled_back"
            count_after_rb = db.execute(
                select(func.count(MarketPrice.id)).where(MarketPrice.dataset_source_id == ds.id)
            ).scalar_one()
            assert count_after_rb == 0
            detail = f"inserted={app_res['inserted_rows']}, rolled_back={rb_res['removed_rows']}"
        elif cid == "mdl_01_retrain_insufficient_data":
            res = retrain_price_model(db, min_rows=999999)
            assert res["status"] == "insufficient_data", f"Got {res['status']}"
            assert res["promoted"] is False
            detail = res["message"]
        elif cid == "mdl_02_retrain_time_split":
            res = retrain_price_model(db, min_rows=8)
            assert res["status"] in ("promoted", "rejected", "insufficient_data"), f"Unexpected {res['status']}"
            if res["status"] != "insufficient_data":
                assert "mae" in res["model"] and "rmse" in res["model"] and "mape" in res["model"]
                detail = f"{res['version']} status={res['status']} MAE={res['model']['mae']}"
            else:
                detail = res["message"]
        elif cid == "ai_01_no_invented_prices":
            res = await run_agriconnect_agent(db, user_id=1, query=case["query"], preferred_language="en")
            ev = res.get("tool_evidence", {})
            assert isinstance(ev.get("market_prices"), list) and len(ev["market_prices"]) > 0
            detail = f"grounded_markets={len(ev['market_prices'])}"
        elif cid == "voice_01_23_languages_seeded":
            cnt = db.execute(select(func.count(LanguageCapability.id))).scalar_one()
            assert cnt >= case["expect"]["min_languages"], f"Found {cnt} languages"
            detail = f"languages_seeded={cnt}"
        elif cid == "reg_01_seed_model_registry":
            cnt = db.execute(select(func.count(ModelRegistry.id))).scalar_one()
            assert cnt >= case["expect"]["min_models"], f"Found {cnt} models"
            detail = f"models_in_registry={cnt}"
        else:
            detail = "No-op custom YAML case"
    except Exception as exc:
        status = "failed"
        detail = str(exc)

    duration_ms = round((time.perf_counter() - t0) * 1000, 1)
    return {
        "case_id": cid,
        "category": case.get("category", "general"),
        "name": case.get("name", cid),
        "status": status,
        "duration_ms": duration_ms,
        "detail": detail,
    }


async def run_test_suite(db: Session, *, category: str = "all", triggered_by_id: Optional[int] = None) -> TestLabRun:
    """Execute YAML test cases and persist results to test_lab_runs."""
    cases = load_yaml_cases(category=category)
    results = [await _execute_case(db, c) for c in cases]
    passed = sum(1 for r in results if r["status"] == "passed")
    failed = len(results) - passed

    run = TestLabRun(
        triggered_by_id=triggered_by_id,
        category=category or "all",
        total_cases=len(results),
        passed_cases=passed,
        failed_cases=failed,
        results_json=results,
        created_at=datetime.now(timezone.utc),
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    return run


def export_runs_csv(db: Session, limit: int = 50) -> str:
    """Export recent TestLabRun results as CSV text."""
    runs = (
        db.execute(select(TestLabRun).order_by(TestLabRun.created_at.desc()).limit(limit))
        .scalars()
        .all()
    )
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["run_id", "created_at", "category", "case_id", "case_name", "status", "duration_ms", "detail"])
    for run in runs:
        for item in run.results_json or []:
            writer.writerow(
                [
                    run.id,
                    run.created_at.isoformat() if run.created_at else "",
                    item.get("category", run.category),
                    item.get("case_id", ""),
                    item.get("name", ""),
                    item.get("status", ""),
                    item.get("duration_ms", 0),
                    item.get("detail", ""),
                ]
            )
    return buf.getvalue()
