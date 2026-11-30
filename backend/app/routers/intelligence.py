"""Market Intelligence: mandi comparisons, net price after transport, and 4-week ML forecast."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.deps import get_db
from app.services.ai_agent import tool_get_active_bids, tool_get_market_prices
from app.services.forecasting import forecast_crop_prices

router = APIRouter(prefix="/api/v1/intelligence", tags=["Market Intelligence"])


@router.get("/markets")
def market_intelligence(
    crop: str = Query(default="Tomato"),
    origin: str = Query(default="Shivamogga"),
    quantity_kg: float = Query(default=200.0, gt=0),
    db: Session = Depends(get_db),
):
    comparisons = tool_get_market_prices(db, crop, origin, quantity_kg)
    active_bids = tool_get_active_bids(db, crop, None)
    best_live_bid = max((b["highest_bid"] or b["minimum_price"] for b in active_bids), default=None)
    forecast = forecast_crop_prices(db, crop, origin)

    best_market = comparisons[0] if comparisons else None
    recommendation = "No market records found for this crop."
    if best_market:
        if best_live_bid is not None and best_live_bid >= best_market["net_price_per_kg"]:
            recommendation = (
                f"Accept or hold for live bid (₹{best_live_bid}/kg), which beats the top net mandi price "
                f"({best_market['market_name']} ₹{best_market['net_price_per_kg']}/kg net)."
            )
        else:
            recommendation = (
                f"{best_market['market_name']} offers the highest net return after transport at "
                f"₹{best_market['net_price_per_kg']}/kg (gross ₹{best_market['modal_price']}/kg minus "
                f"₹{best_market['transport_per_kg']}/kg freight; est. ₹{best_market['net_revenue_total']} for {quantity_kg:g} kg)."
            )

    # Check if an approved dataset_source exists
    from sqlalchemy import select as sa_select
    from app.models.dataset_voice import DatasetSource

    latest_ds = (
        db.execute(
            sa_select(DatasetSource)
            .where(DatasetSource.status == "approved")
            .order_by(DatasetSource.approved_at.desc())
            .limit(1)
        )
        .scalars()
        .first()
    )
    is_sim = True if (not latest_ds or latest_ds.source_type == "seed") else False
    attribution = (
        f"Source: {latest_ds.name} ({latest_ds.licence})"
        if latest_ds
        else "Simulated Agmarknet / eNAM Karnataka mandi benchmarks"
    )

    return {
        "crop": crop,
        "origin": origin,
        "quantity_kg": quantity_kg,
        "is_simulated_dataset": is_sim,
        "dataset_attribution": attribution,
        "market_comparison": comparisons,
        "best_live_bid": best_live_bid,
        "active_bids": active_bids,
        "recommendation": recommendation,
        "forecast": forecast,
    }
