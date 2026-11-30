"""Equipment store: products, cart, checkout with points redemption, and drone eligibility."""

from typing import Optional
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.deps import get_current_user, get_db
from app.models.commerce import Cart, EquipmentProduct, Order
from app.models.user import User
from app.services.document_service import issue_store_order_documents
from app.services.reward_service import get_points_balance, redeem_points
from app.services.wallet_service import debit_wallet

router = APIRouter(prefix="/api/v1/store", tags=["Equipment Store"])


class CartItemIn(BaseModel):
    product_id: int
    quantity: int = Field(default=1, ge=1, le=50)


class CheckoutIn(BaseModel):
    use_points: int = Field(default=0, ge=0)
    payment_method: str = Field(default="wallet")
    delivery_address: str = Field(default="Holehonnur, Shivamogga", max_length=255)


@router.get("/products")
def list_products(
    category: Optional[str] = None,
    q: Optional[str] = None,
    db: Session = Depends(get_db),
):
    stmt = select(EquipmentProduct).where(EquipmentProduct.is_active.is_(True))
    if category and category != "all":
        stmt = stmt.where(EquipmentProduct.category == category)
    if q:
        stmt = stmt.where(EquipmentProduct.name.ilike(f"%{q}%"))
    items = db.scalars(stmt.order_by(EquipmentProduct.id)).all()
    return [
        {
            "id": p.id,
            "name": p.name,
            "category": p.category,
            "description": p.description,
            "price": p.price,
            "weight_kg": p.weight_kg,
            "sponsor_name": p.sponsor_name,
            "discount_percent": p.discount_percent,
            "discounted_price": round(p.price * (1 - p.discount_percent / 100.0), 2),
            "max_points_redeemable": p.max_points_redeemable,
            "stock_qty": p.stock_qty,
            "image_url": p.image_url,
            "drone_eligible": p.weight_kg <= 5.0,
        }
        for p in items
    ]


@router.get("/cart")
def get_cart(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    cart = db.scalar(select(Cart).where(Cart.user_id == current_user.id))
    return {"items": cart.items_json if cart else []}


@router.post("/cart")
def update_cart(
    payload: CartItemIn,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    product = db.get(EquipmentProduct, payload.product_id)
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")

    cart = db.scalar(select(Cart).where(Cart.user_id == current_user.id))
    if not cart:
        cart = Cart(user_id=current_user.id, items_json=[])
        db.add(cart)
        db.flush()

    items = [item for item in (cart.items_json or []) if item["product_id"] != payload.product_id]
    items.append(
        {
            "product_id": product.id,
            "name": product.name,
            "quantity": payload.quantity,
            "unit_price": product.price,
            "discount_percent": product.discount_percent,
            "weight_kg": product.weight_kg,
        }
    )
    cart.items_json = items
    db.commit()
    return {"items": cart.items_json}


@router.delete("/cart/{product_id}")
def remove_from_cart(
    product_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    cart = db.scalar(select(Cart).where(Cart.user_id == current_user.id))
    if cart:
        cart.items_json = [item for item in (cart.items_json or []) if item["product_id"] != product_id]
        db.commit()
    return {"items": cart.items_json if cart else []}


@router.post("/checkout", status_code=status.HTTP_201_CREATED)
def checkout_store(
    payload: CheckoutIn,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    cart = db.scalar(select(Cart).where(Cart.user_id == current_user.id))
    if not cart or not cart.items_json:
        raise HTTPException(status_code=400, detail="Your cart is empty")

    subtotal = 0.0
    sponsor_discount = 0.0
    total_weight = 0.0
    max_points_cap = 0

    for item in cart.items_json:
        prod = db.get(EquipmentProduct, item["product_id"])
        if not prod:
            continue
        qty = int(item["quantity"])
        line_gross = prod.price * qty
        line_disc = line_gross * (prod.discount_percent / 100.0)
        subtotal += line_gross
        sponsor_discount += line_disc
        total_weight += prod.weight_kg * qty
        max_points_cap += prod.max_points_redeemable * qty

    points_balance = get_points_balance(db, current_user.id)
    points_to_use = min(payload.use_points, points_balance, max_points_cap)
    points_discount = float(points_to_use)  # 1 loyalty point = ₹1 store discount
    total_paid = max(0.0, round(subtotal - sponsor_discount - points_discount, 2))

    if payload.payment_method == "wallet" and total_paid > 0:
        debit_wallet(
            db,
            current_user.id,
            total_paid,
            "store_order",
            0,
            "Equipment Store checkout",
        )

    reward_entry = None
    if points_to_use > 0:
        reward_entry = redeem_points(db, current_user.id, points_to_use, f"Store discount (₹{points_discount:.0f} off)")

    order = Order(
        user_id=current_user.id,
        items_json=cart.items_json,
        subtotal=round(subtotal, 2),
        discount_amount=round(sponsor_discount, 2),
        points_used=points_to_use,
        points_discount=points_discount,
        total_paid=total_paid,
        payment_method=payload.payment_method,
        status="placed",
        drone_eligible=total_weight <= 5.0,
        tracking_code=f"ORD-{uuid.uuid4().hex[:8].upper()}",
        delivery_address=payload.delivery_address,
    )
    db.add(order)
    db.flush()
    store_docs = issue_store_order_documents(db, order.id, reward_id=reward_entry.id if reward_entry else None)
    cart.items_json = []
    db.commit()
    db.refresh(order)

    return {
        "order_id": order.id,
        "tracking_code": order.tracking_code,
        "document_numbers": [d.number for d in store_docs],
        "subtotal": order.subtotal,
        "discount_amount": order.discount_amount,
        "points_used": order.points_used,
        "total_paid": order.total_paid,
        "total_weight_kg": round(total_weight, 2),
        "drone_eligible": order.drone_eligible,
        "status": order.status,
    }


@router.get("/orders")
def list_my_orders(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    orders = db.scalars(
        select(Order).where(Order.user_id == current_user.id).order_by(desc(Order.id))
    ).all()
    return [
        {
            "id": o.id,
            "items": o.items_json,
            "subtotal": o.subtotal,
            "discount_amount": o.discount_amount,
            "points_used": o.points_used,
            "total_paid": o.total_paid,
            "status": o.status,
            "drone_eligible": o.drone_eligible,
            "tracking_code": o.tracking_code,
            "delivery_address": o.delivery_address,
            "created_at": o.created_at.isoformat(),
        }
        for o in orders
    ]
