"""Trading Centre (APMC) bulk lots, aggregated early-order demand, and price board."""

from collections import defaultdict

from fastapi import APIRouter, Depends
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.deps import get_db, require_roles
from app.models.market import CropListing, EarlyOrder, EarlyOrderStatus, ListingStatus, MarketPrice
from app.models.user import User, UserRole

router = APIRouter(prefix="/api/v1/trading-centre", tags=["Trading Centre (APMC)"])


@router.get("/overview")
def trading_centre_overview(
    _user: User = Depends(require_roles(UserRole.TRADING_CENTRE, UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    listings = db.scalars(
        select(CropListing).where(CropListing.status == ListingStatus.ACTIVE).order_by(desc(CropListing.id))
    ).all()

    early_orders = db.scalars(
        select(EarlyOrder).where(
            EarlyOrder.status.in_([EarlyOrderStatus.PENDING_FARMER, EarlyOrderStatus.CONFIRMED])
        )
    ).all()

    agg_demand: dict[str, dict] = defaultdict(lambda: {"crop_name": "", "total_prebooked_kg": 0.0, "order_count": 0, "confirmed_kg": 0.0})
    for eo in early_orders:
        listing = db.get(CropListing, eo.listing_id)
        crop = listing.crop_name if listing else "Produce"
        bucket = agg_demand[crop]
        bucket["crop_name"] = crop
        bucket["total_prebooked_kg"] = round(bucket["total_prebooked_kg"] + eo.quantity, 2)
        bucket["order_count"] += 1
        if eo.status == EarlyOrderStatus.CONFIRMED:
            bucket["confirmed_kg"] = round(bucket["confirmed_kg"] + eo.quantity, 2)

    latest_prices = {}
    for row in db.scalars(select(MarketPrice).order_by(desc(MarketPrice.recorded_date))).all():
        key = (row.crop_name, row.market_name)
        if key not in latest_prices:
            latest_prices[key] = {
                "crop_name": row.crop_name,
                "market_name": row.market_name,
                "min_price": row.min_price,
                "modal_price": row.modal_price,
                "max_price": row.max_price,
                "unit": row.unit,
                "source_label": row.source_label,
                "is_simulated": row.is_simulated,
            }

    return {
        "active_bulk_lots_count": len(listings),
        "aggregated_early_order_demand": list(agg_demand.values()),
        "price_board": list(latest_prices.values()),
        "cold_storage_utilization_hint": "Plan cold rooms in Shivamogga APMC based on confirmed perishable kg above.",
    }
