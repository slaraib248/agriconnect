"""Crop listings CRUD, filtering, image attachment, and perishable flags."""

from datetime import date, datetime, timedelta, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.deps import get_db, require_roles
from app.models.market import Bid, CropListing, ListingStatus, ProductImage
from app.models.user import User, UserRole
from app.services.dispatch import resolve_coords
from app.services.reward_service import award_points

router = APIRouter(prefix="/api/v1/crops", tags=["Crops & Listings"])


class CropCreateIn(BaseModel):
    crop_name: str = Field(..., min_length=2, max_length=120)
    category: str = Field(default="Vegetables", max_length=80)
    quantity: float = Field(..., gt=0)
    unit: str = Field(default="kg", max_length=30)
    grade: str = Field(default="A", max_length=30)
    harvest_date: date
    expected_price: float = Field(..., gt=0)
    minimum_price: float = Field(..., gt=0)
    location_name: str = Field(default="Shivamogga", max_length=140)
    description: Optional[str] = None
    is_perishable: bool = False
    early_order_enabled: bool = False
    auction_hours: int = Field(default=24, ge=1, le=168)
    image_urls: List[str] = Field(default_factory=list)


def serialize_listing(listing: CropListing, db: Session) -> dict:
    farmer = db.get(User, listing.farmer_id)
    days_to_harvest = (listing.harvest_date - date.today()).days
    bids = db.scalars(
        select(Bid).where(Bid.listing_id == listing.id).order_by(desc(Bid.amount_per_unit), desc(Bid.id))
    ).all()
    bid_list = []
    for b in bids:
        buyer = db.get(User, b.buyer_id)
        bid_list.append(
            {
                "id": b.id,
                "listing_id": b.listing_id,
                "buyer_id": b.buyer_id,
                "buyer_name": buyer.full_name if buyer else f"Buyer #{b.buyer_id}",
                "amount_per_unit": b.amount_per_unit,
                "quantity": b.quantity,
                "total_amount": b.total_amount,
                "is_bulk_bid": b.is_bulk_bid,
                "status": b.status.value,
                "created_at": b.created_at.isoformat(),
            }
        )

    return {
        "id": listing.id,
        "farmer_id": listing.farmer_id,
        "farmer_name": farmer.full_name if farmer else f"Farmer #{listing.farmer_id}",
        "crop_name": listing.crop_name,
        "category": listing.category,
        "quantity": listing.quantity,
        "unit": listing.unit,
        "grade": listing.grade,
        "harvest_date": listing.harvest_date.isoformat(),
        "days_to_harvest": days_to_harvest,
        "expected_price": listing.expected_price,
        "minimum_price": listing.minimum_price,
        "current_highest_bid": listing.current_highest_bid,
        "location_name": listing.location_name,
        "latitude": listing.latitude,
        "longitude": listing.longitude,
        "description": listing.description,
        "is_perishable": listing.is_perishable,
        "early_order_enabled": listing.early_order_enabled,
        "prebooked_quantity": listing.prebooked_quantity,
        "remaining_early_order_qty": max(0.0, round(listing.quantity - listing.prebooked_quantity, 2)),
        "auction_ends_at": listing.auction_ends_at.isoformat(),
        "status": listing.status.value,
        "created_at": listing.created_at.isoformat(),
        "images": [{"id": img.id, "url": img.image_url, "caption": img.caption} for img in listing.images],
        "bids": bid_list,
    }


@router.get("")
def list_crops(
    crop: Optional[str] = None,
    location: Optional[str] = None,
    min_price: Optional[float] = Query(default=None, ge=0),
    max_price: Optional[float] = Query(default=None, ge=0),
    min_qty: Optional[float] = Query(default=None, ge=0),
    grade: Optional[str] = None,
    perishable: Optional[bool] = None,
    status_filter: Optional[str] = Query(default="active"),
    farmer_id: Optional[int] = None,
    db: Session = Depends(get_db),
):
    stmt = select(CropListing)
    if status_filter and status_filter != "all":
        try:
            stmt = stmt.where(CropListing.status == ListingStatus(status_filter))
        except ValueError:
            pass
    if crop:
        stmt = stmt.where(CropListing.crop_name.ilike(f"%{crop}%"))
    if location:
        stmt = stmt.where(CropListing.location_name.ilike(f"%{location}%"))
    if min_price is not None:
        stmt = stmt.where(CropListing.minimum_price >= min_price)
    if max_price is not None:
        stmt = stmt.where(CropListing.minimum_price <= max_price)
    if min_qty is not None:
        stmt = stmt.where(CropListing.quantity >= min_qty)
    if grade:
        stmt = stmt.where(CropListing.grade == grade)
    if perishable is not None:
        stmt = stmt.where(CropListing.is_perishable == perishable)
    if farmer_id is not None:
        stmt = stmt.where(CropListing.farmer_id == farmer_id)

    listings = db.scalars(stmt.order_by(desc(CropListing.id))).all()
    return [serialize_listing(lst, db) for lst in listings]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_crop_listing(
    payload: CropCreateIn,
    current_user: User = Depends(require_roles(UserRole.FARMER)),
    db: Session = Depends(get_db),
):
    if payload.expected_price < payload.minimum_price:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Expected price must be greater than or equal to minimum price.",
        )

    lat, lng = resolve_coords(payload.location_name)
    listing = CropListing(
        farmer_id=current_user.id,
        crop_name=payload.crop_name.strip(),
        category=payload.category.strip(),
        quantity=payload.quantity,
        unit=payload.unit,
        grade=payload.grade,
        harvest_date=payload.harvest_date,
        expected_price=payload.expected_price,
        minimum_price=payload.minimum_price,
        location_name=payload.location_name.strip(),
        latitude=lat,
        longitude=lng,
        description=payload.description,
        is_perishable=payload.is_perishable,
        early_order_enabled=payload.early_order_enabled or payload.is_perishable,
        auction_ends_at=datetime.now(timezone.utc) + timedelta(hours=payload.auction_hours),
        status=ListingStatus.ACTIVE,
    )
    db.add(listing)
    db.flush()

    urls = payload.image_urls or [
        "https://images.unsplash.com/photo-1592924357228-91a4daadcfea?auto=format&fit=crop&w=800&q=80"
    ]
    for idx, url in enumerate(urls[:5]):
        db.add(ProductImage(listing_id=listing.id, image_url=url, sort_order=idx))

    award_points(
        db,
        current_user.id,
        20,
        "listing_created",
        f"Listed {payload.quantity:g} {payload.unit} {payload.crop_name}",
        reference_id=listing.id,
    )
    db.commit()
    db.refresh(listing)
    return serialize_listing(listing, db)


@router.get("/{listing_id}")
def get_crop_detail(listing_id: int, db: Session = Depends(get_db)):
    listing = db.get(CropListing, listing_id)
    if not listing:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Listing not found")
    return serialize_listing(listing, db)
