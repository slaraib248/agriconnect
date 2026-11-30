"""Time-split price forecasting model retraining, baseline comparison, and ModelRegistry promotion."""

from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.dataset_voice import ModelRegistry
from app.models.market import MarketPrice
from app.services.forecasting import _pure_ridge_fit_predict


def _calc_metrics(actuals: List[float], preds: List[float]) -> Dict[str, float]:
    n = max(len(actuals), 1)
    abs_errs = [abs(a - p) for a, p in zip(actuals, preds)]
    sq_errs = [(a - p) ** 2 for a, p in zip(actuals, preds)]
    pct_errs = [abs(a - p) / max(abs(a), 1e-6) * 100.0 for a, p in zip(actuals, preds)]
    mae = round(sum(abs_errs) / n, 4)
    rmse = round(math.sqrt(sum(sq_errs) / n), 4)
    mape = round(sum(pct_errs) / n, 2)
    return {"mae": mae, "rmse": rmse, "mape": mape}


def retrain_price_model(
    db: Session,
    *,
    dataset_id: Optional[int] = None,
    min_rows: int = 16,
) -> Dict[str, Any]:
    """Evaluate baseline vs Ridge on a time-based split; promote only if better."""
    stmt = select(MarketPrice).order_by(MarketPrice.recorded_date.asc(), MarketPrice.id.asc())
    if dataset_id is not None:
        ds_rows = db.execute(stmt.where(MarketPrice.dataset_source_id == dataset_id)).scalars().all()
        # Combine with existing market_prices if dataset is small, or evaluate on all market_prices
        rows = ds_rows if len(ds_rows) >= min_rows else db.execute(stmt).scalars().all()
    else:
        rows = db.execute(stmt).scalars().all()

    if len(rows) < min_rows:
        return {
            "status": "insufficient_data",
            "promoted": False,
            "rows_evaluated": len(rows),
            "min_required": min_rows,
            "message": f"Too little data to retrain safely: found {len(rows)} price rows, need at least {min_rows}.",
        }

    # Group by (crop_name, market_name) and do 80/20 time-ordered split across series with >= 4 points
    series_map: Dict[tuple[str, str], List[float]] = {}
    for r in rows:
        series_map.setdefault((r.crop_name, r.market_name), []).append(float(r.modal_price))

    actuals: List[float] = []
    baseline_preds: List[float] = []
    model_preds: List[float] = []

    for _key, prices in series_map.items():
        if len(prices) < 4:
            continue
        split_idx = max(2, int(len(prices) * 0.8))
        train = prices[:split_idx]
        test = prices[split_idx:]
        if not test:
            continue

        # Baseline: naive persistence (last training price)
        last_val = train[-1]
        # Ridge forecast for len(test) steps ahead
        x_train = [[float(i)] for i in range(len(train))]
        x_pred = [[float(len(train) + j)] for j in range(len(test))]
        preds = _pure_ridge_fit_predict(x_train, train, x_pred, alpha=1.0)
        for a, mp in zip(test, preds):
            actuals.append(a)
            baseline_preds.append(last_val)
            model_preds.append(float(mp))

    if len(actuals) < 3:
        return {
            "status": "insufficient_data",
            "promoted": False,
            "rows_evaluated": len(rows),
            "min_required": min_rows,
            "message": "Too little sequential history per crop-market series to perform a time-based train/test split.",
        }

    base_m = _calc_metrics(actuals, baseline_preds)
    mod_m = _calc_metrics(actuals, model_preds)

    # Promote only if Ridge beats or ties baseline on MAE and RMSE (strictly better on at least one)
    better = (mod_m["mae"] <= base_m["mae"] and mod_m["rmse"] <= base_m["rmse"]) and (
        mod_m["mae"] < base_m["mae"] or mod_m["rmse"] < base_m["rmse"]
    )

    existing_count = db.execute(select(func.count(ModelRegistry.id))).scalar_one()
    version = f"v1.{existing_count + 1}.0"

    if better:
        # Demote previous promoted models
        prev = db.execute(select(ModelRegistry).where(ModelRegistry.is_promoted == True)).scalars().all()  # noqa: E712
        for p in prev:
            p.is_promoted = False
            if p.status == "promoted":
                p.status = "archived"

    notes = (
        f"Time-split eval on {len(actuals)} test points from {len(rows)} rows. "
        f"Baseline MAE={base_m['mae']} RMSE={base_m['rmse']} | "
        f"Ridge MAE={mod_m['mae']} RMSE={mod_m['rmse']} MAPE={mod_m['mape']}%. "
        + ("Promoted (outperformed baseline)." if better else "Not promoted (did not outperform baseline).")
    )

    entry = ModelRegistry(
        model_name="AgriConnect Ridge Forecaster",
        version=version,
        dataset_id=dataset_id,
        baseline_mae=base_m["mae"],
        model_mae=mod_m["mae"],
        model_rmse=mod_m["rmse"],
        model_mape=mod_m["mape"],
        is_promoted=better,
        status="promoted" if better else "rejected",
        notes=notes,
        created_at=datetime.now(timezone.utc),
    )
    db.add(entry)
    db.commit()
    db.refresh(entry)

    return {
        "status": entry.status,
        "promoted": entry.is_promoted,
        "model_id": entry.id,
        "version": entry.version,
        "test_points": len(actuals),
        "baseline": base_m,
        "model": mod_m,
        "message": notes,
    }
