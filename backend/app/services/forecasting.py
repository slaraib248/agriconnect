"""4-week crop price and freight demand forecasting (scikit-learn Ridge with pure-Python fallback)."""

from datetime import timedelta
import math
from typing import Any, Dict, List, Sequence

from sqlalchemy import asc, select
from sqlalchemy.orm import Session

from app.models.market import MarketPrice


def _pure_ridge_fit_predict(
    x_train: List[List[float]],
    y_train: Sequence[float],
    x_pred: List[List[float]],
    alpha: float = 1.2,
) -> List[float]:
    """Closed-form Ridge regression: (X^T X + alpha I) w = X^T y (with bias column)."""
    n_samples = len(x_train)
    n_features = len(x_train[0]) + 1
    x_aug = [[1.0, *row] for row in x_train]

    # Build normal equations A * w = b
    a = [[0.0] * n_features for _ in range(n_features)]
    b = [0.0] * n_features
    for i in range(n_samples):
        xi = x_aug[i]
        yi = float(y_train[i])
        for r in range(n_features):
            b[r] += xi[r] * yi
            for c in range(n_features):
                a[r][c] += xi[r] * xi[c]
    for d in range(1, n_features):
        a[d][d] += alpha

    # Gaussian elimination with partial pivoting
    for col in range(n_features):
        pivot = max(range(col, n_features), key=lambda r: abs(a[r][col]))
        a[col], a[pivot] = a[pivot], a[col]
        b[col], b[pivot] = b[pivot], b[col]
        diag = a[col][col] or 1e-9
        for r in range(col + 1, n_features):
            factor = a[r][col] / diag
            for c in range(col, n_features):
                a[r][c] -= factor * a[col][c]
            b[r] -= factor * b[col]

    weights = [0.0] * n_features
    for r in range(n_features - 1, -1, -1):
        s = b[r] - sum(a[r][c] * weights[c] for c in range(r + 1, n_features))
        weights[r] = s / (a[r][r] or 1e-9)

    return [weights[0] + sum(weights[j + 1] * row[j] for j in range(len(row))) for row in x_pred]


import os


def _ridge_predict(x_train: List[List[float]], y_train: List[float], x_pred: List[List[float]], alpha: float = 1.2) -> tuple[List[float], str]:
    # On Windows systems with Application Control blocking unsigned scipy .pyd DLLs,
    # set USE_SKLEARN_RIDGE=false (default on win32) to use the identical closed-form solver.
    use_sklearn = os.getenv("USE_SKLEARN_RIDGE", "false" if os.name == "nt" else "true").lower() == "true"
    if use_sklearn:
        try:
            from sklearn.linear_model import Ridge  # type: ignore

            model = Ridge(alpha=alpha)
            model.fit(x_train, y_train)
            preds = [float(v) for v in model.predict(x_pred)]
            return preds, "scikit-learn Ridge Regression (4-Week Horizon)"
        except (ImportError, OSError):
            pass
    preds = _pure_ridge_fit_predict(x_train, y_train, x_pred, alpha=alpha)
    return preds, "Ridge Regression Forecaster (4-Week Horizon)"


def forecast_crop_prices(db: Session, crop_name: str, market_name: str = "Shivamogga") -> Dict[str, Any]:
    """Fit Ridge model on 8-week history and project 4 weeks ahead."""
    rows = db.scalars(
        select(MarketPrice)
        .where(
            MarketPrice.crop_name.ilike(f"%{crop_name}%"),
            MarketPrice.market_name.ilike(f"%{market_name}%"),
        )
        .order_by(asc(MarketPrice.recorded_date))
    ).all()

    if len(rows) < 3:
        return {
            "crop_name": crop_name,
            "market_name": market_name,
            "has_data": False,
            "history": [],
            "forecast": [],
            "trend": "insufficient_data",
            "model_label": "Ridge Forecaster (Simulated Seed Data)",
        }

    prices = [float(r.modal_price) for r in rows]
    x_train = [[float(i), math.sin(i * 0.7), math.cos(i * 0.7)] for i in range(len(prices))]
    x_future = [
        [float(len(prices) - 1 + step), math.sin((len(prices) - 1 + step) * 0.7), math.cos((len(prices) - 1 + step) * 0.7)]
        for step in range(1, 5)
    ]
    preds, model_label = _ridge_predict(x_train, prices, x_future, alpha=1.2)

    last_date = rows[-1].recorded_date
    forecast_points: List[Dict[str, Any]] = []
    for step, raw_pred in enumerate(preds, start=1):
        pred = round(max(5.0, raw_pred), 2)
        forecast_points.append(
            {
                "week": f"Week +{step}",
                "date": (last_date + timedelta(days=7 * step)).isoformat(),
                "predicted_price": pred,
                "low_band": round(pred * 0.94, 2),
                "high_band": round(pred * 1.06, 2),
            }
        )

    delta = forecast_points[-1]["predicted_price"] - prices[-1]
    trend = "rising" if delta > 0.6 else ("softening" if delta < -0.6 else "stable")

    return {
        "crop_name": rows[-1].crop_name,
        "market_name": rows[-1].market_name,
        "unit": rows[-1].unit,
        "has_data": True,
        "current_modal_price": prices[-1],
        "trend": trend,
        "is_simulated": rows[-1].is_simulated,
        "source_label": rows[-1].source_label,
        "model_label": model_label,
        "history": [
            {
                "date": r.recorded_date.isoformat(),
                "min_price": r.min_price,
                "modal_price": r.modal_price,
                "max_price": r.max_price,
            }
            for r in rows
        ],
        "forecast": forecast_points,
    }


def forecast_freight_loads(base_weekly_loads: int = 18) -> List[Dict[str, Any]]:
    """Project 4-week logistics load volume using Ridge regression."""
    historical = [12.0, 14.0, 13.0, 16.0, 17.0, 15.0, 19.0, float(base_weekly_loads)]
    x_train = [[float(w), math.sin(w * 0.8)] for w in range(8)]
    x_future = [[float(7 + step), math.sin((7 + step) * 0.8)] for step in range(1, 5)]
    preds, _ = _ridge_predict(x_train, historical, x_future, alpha=1.0)

    out: List[Dict[str, Any]] = []
    for step, raw in enumerate(preds, start=1):
        pred = max(8, int(round(raw)))
        cold_chain = max(3, int(round(pred * 0.42)))
        out.append(
            {
                "week": f"Week +{step}",
                "projected_loads": pred,
                "cold_chain_loads": cold_chain,
                "demand_level": "High" if pred >= 20 else ("Moderate" if pred >= 14 else "Normal"),
            }
        )
    return out
