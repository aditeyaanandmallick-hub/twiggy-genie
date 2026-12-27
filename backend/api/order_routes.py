
import json
import secrets

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.database.db import get_db
from backend.database.models import (
    CartItem,
    Dish,
    Restaurant,
    User,
    UserProfile,
    Order,
    OrderItem,
    OrderConfirmation
)
from backend.core.security import get_current_user


router = APIRouter(prefix="/api", tags=["Cart and Orders"])

DELIVERY_FEE = 30
HIGH_VALUE_THRESHOLD = 2000


class AddCartItem(BaseModel):
    dish_id: str
    quantity: int = Field(default=1, ge=1, le=20)


class PlaceOrderRequest(BaseModel):
    confirmation_id: str
    high_value_confirmation_id: str = ""


def get_cart_items(db: Session, user_id: int):
    return (
        db.query(CartItem, Dish, Restaurant)
        .join(Dish, CartItem.dish_id == Dish.id)
        .join(Restaurant, Dish.restaurant_id == Restaurant.id)
        .filter(CartItem.user_id == user_id)
        .all()
    )


def get_profile(db: Session, user_id: int):
    return db.query(UserProfile).filter(
        UserProfile.user_id == user_id
    ).first()


def validate_order_budget(db: Session, user_id: int, total: int):
    profile = get_profile(db, user_id)

    if profile and profile.max_budget is not None:
        if total > profile.max_budget:
            raise HTTPException(
                status_code=422,
                detail={
                    "message": "Order exceeds your saved budget.",
                    "order_total": total,
                    "saved_budget": profile.max_budget,
                    "currency": "INR"
                }
            )


def normalize_expiry(value: str):
    expiry = datetime.fromisoformat(value)

    if expiry.tzinfo is None:
        expiry = expiry.replace(tzinfo=timezone.utc)

    return expiry


def validate_dish_for_user(
    db: Session,
    dish: Dish,
    user_id: int
):
    restaurant = db.get(Restaurant, dish.restaurant_id)

    if not restaurant or not restaurant.is_open:
        raise HTTPException(
            status_code=409,
            detail=(
                "This restaurant is currently closed "
                "and cannot accept orders."
            )
        )

    profile = get_profile(db, user_id)

    if profile:
        if (
            profile.diet in ("veg", "vegan", "jain")
            and dish.veg_type != "veg"
        ):
            raise HTTPException(
                status_code=422,
                detail="This dish does not match your dietary preference."
            )

        if profile.diet == "jain" and not dish.jain_friendly:
            raise HTTPException(
                status_code=422,
                detail="This dish is not marked as Jain-friendly."
            )

        user_allergens = {
            item.strip().lower()
            for item in json.loads(profile.allergens or "[]")
        }

        dish_allergens = {
            item.strip().lower()
            for item in json.loads(dish.allergens or "[]")
        }

        conflicts = user_allergens.intersection(dish_allergens)

        if conflicts:
            raise HTTPException(
                status_code=422,
                detail={
                    "message": (
                        "Dish conflicts with your saved "
                        "allergen preferences."
                    ),
                    "conflicts": sorted(conflicts)
                }
            )

    return restaurant


def get_validated_order_snapshot(
    db: Session,
    user_id: int
):
    rows = get_cart_items(db, user_id)

    if not rows:
        raise HTTPException(
            status_code=400,
            detail="Your cart is empty."
        )

    restaurant_ids = {
        restaurant.id
        for _, _, restaurant in rows
    }

    if len(restaurant_ids) != 1:
        raise HTTPException(
            status_code=400,
            detail=(
                "Please order from one restaurant at a time. "
                "Remove items from other restaurants."
            )
        )

    for _, dish, _ in rows:
        validate_dish_for_user(db, dish, user_id)

    subtotal = sum(
        dish.price * cart_item.quantity
        for cart_item, dish, _ in rows
    )

    delivery_fee = DELIVERY_FEE
    total = subtotal + delivery_fee

    return (
        rows,
        next(iter(restaurant_ids)),
        subtotal,
        delivery_fee,
        total
    )


@router.post("/cart/items")
def add_to_cart(
    payload: AddCartItem,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    dish = db.get(Dish, payload.dish_id)

    if not dish:
        raise HTTPException(
            status_code=404,
            detail="Dish not found."
        )

    validate_dish_for_user(db, dish, user.id)

    existing = db.query(CartItem).filter(
        CartItem.user_id == user.id,
        CartItem.dish_id == dish.id
    ).first()

    if existing:
        if existing.quantity + payload.quantity > 20:
            raise HTTPException(
                status_code=422,
                detail="Maximum quantity is 20 per dish."
            )

        existing.quantity += payload.quantity

    else:
        existing = CartItem(
            user_id=user.id,
            dish_id=dish.id,
            quantity=payload.quantity
        )
        db.add(existing)

    db.commit()
    db.refresh(existing)

    return {
        "success": True,
        "message": "Item added to cart.",
        "dish_id": dish.id,
        "quantity": existing.quantity
    }


@router.get("/cart")
def view_cart(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    rows = get_cart_items(db, user.id)

    items = []
    subtotal = 0

    for cart_item, dish, restaurant in rows:
        line_total = dish.price * cart_item.quantity
        subtotal += line_total

        items.append({
            "dish_id": dish.id,
            "name": dish.name,
            "restaurant_id": restaurant.id,
            "restaurant_name": restaurant.name,
            "quantity": cart_item.quantity,
            "unit_price": dish.price,
            "line_total": line_total
        })

    delivery_fee = DELIVERY_FEE if items else 0
    total = subtotal + delivery_fee
    profile = get_profile(db, user.id)

    return {
        "items": items,
        "item_count": sum(
            item["quantity"] for item in items
        ),
        "subtotal": subtotal,
        "delivery_fee": delivery_fee,
        "total": total,
        "max_budget": (
            profile.max_budget if profile else None
        ),
        "within_budget": (
            True
            if not profile or profile.max_budget is None
            else total <= profile.max_budget
        ),
        "currency": "INR"
    }


@router.delete("/cart/items/{dish_id}")
def remove_cart_item(
    dish_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    item = db.query(CartItem).filter(
        CartItem.user_id == user.id,
        CartItem.dish_id == dish_id
    ).first()

    if not item:
        raise HTTPException(
            status_code=404,
            detail="Cart item not found."
        )

    db.delete(item)
    db.commit()

    return {
        "success": True,
        "message": "Item removed from cart."
    }


@router.post("/orders/preview")
def preview_order(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    (
        rows,
        restaurant_id,
        subtotal,
        delivery_fee,
        total
    ) = get_validated_order_snapshot(db, user.id)

    validate_order_budget(db, user.id, total)

    confirmation_id = secrets.token_urlsafe(32)

    expires_at = (
        datetime.now(timezone.utc)
        + timedelta(minutes=10)
    )

    confirmation = OrderConfirmation(
        confirmation_id=confirmation_id,
        user_id=user.id,
        total=total,
        expires_at=expires_at.isoformat(),
        used=False
    )

    db.add(confirmation)
    db.commit()

    profile = get_profile(db, user.id)

    return {
        "success": True,
        "message": (
            "Order preview created. Explicit confirmation "
            "is required to place this order."
        ),
        "restaurant_id": restaurant_id,
        "items": [
            {
                "dish_id": dish.id,
                "name": dish.name,
                "quantity": cart_item.quantity,
                "unit_price": dish.price,
                "line_total": (
                    dish.price * cart_item.quantity
                )
            }
            for cart_item, dish, _ in rows
        ],
        "subtotal": subtotal,
        "delivery_fee": delivery_fee,
        "total": total,
        "max_budget": (
            profile.max_budget if profile else None
        ),
        "currency": "INR",
        "confirmation_id": confirmation_id,
        "confirmation_expires_at": expires_at.isoformat(),
        "requires_confirmation": True,
        "requires_additional_high_value_confirmation": (
            total > HIGH_VALUE_THRESHOLD
        )
    }


@router.post("/orders/place")
def place_order(
    payload: PlaceOrderRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    confirmation = db.query(OrderConfirmation).filter(
        OrderConfirmation.confirmation_id == payload.confirmation_id,
        OrderConfirmation.user_id == user.id
    ).first()

    if not confirmation:
        raise HTTPException(
            status_code=404,
            detail="Confirmation not found."
        )

    if confirmation.used:
        raise HTTPException(
            status_code=409,
            detail="This confirmation has already been used."
        )

    now = datetime.now(timezone.utc)

    if normalize_expiry(confirmation.expires_at) <= now:
        raise HTTPException(
            status_code=410,
            detail="Confirmation expired. Preview your order again."
        )

    (
        rows,
        restaurant_id,
        subtotal,
        delivery_fee,
        total
    ) = get_validated_order_snapshot(db, user.id)

    validate_order_budget(db, user.id, total)

    if total != confirmation.total:
        raise HTTPException(
            status_code=409,
            detail=(
                "Your cart changed after preview. "
                "Please preview the order again."
            )
        )

    high_value_confirmation = None

    if total > HIGH_VALUE_THRESHOLD:

        if not payload.high_value_confirmation_id:

            candidates = db.query(OrderConfirmation).filter(
                OrderConfirmation.user_id == user.id,
                OrderConfirmation.confirmation_id.like("HV-%"),
                OrderConfirmation.total == total,
                OrderConfirmation.used.is_(False)
            ).all()

            for candidate in candidates:
                if normalize_expiry(candidate.expires_at) > now:
                    high_value_confirmation = candidate
                    break

            if not high_value_confirmation:
                high_value_confirmation = OrderConfirmation(
                    confirmation_id=(
                        "HV-" + secrets.token_urlsafe(32)
                    ),
                    user_id=user.id,
                    total=total,
                    expires_at=(
                        now + timedelta(minutes=5)
                    ).isoformat(),
                    used=False
                )

                db.add(high_value_confirmation)
                db.commit()
                db.refresh(high_value_confirmation)

            return {
                "success": False,
                "blocked": True,
                "reason": (
                    "This order exceeds INR 2,000. "
                    "A second explicit confirmation is required."
                ),
                "requires_additional_confirmation": True,
                "high_value_confirmation_id": (
                    high_value_confirmation.confirmation_id
                ),
                "expires_at": high_value_confirmation.expires_at,
                "order_created": False
            }

        high_value_confirmation = db.query(
            OrderConfirmation
        ).filter(
            OrderConfirmation.confirmation_id
            == payload.high_value_confirmation_id,
            OrderConfirmation.user_id == user.id,
            OrderConfirmation.total == total,
            OrderConfirmation.used.is_(False)
        ).first()

        if (
            not high_value_confirmation
            or not high_value_confirmation.confirmation_id.startswith("HV-")
        ):
            raise HTTPException(
                status_code=409,
                detail="Invalid high-value confirmation."
            )

        if normalize_expiry(
            high_value_confirmation.expires_at
        ) <= now:
            raise HTTPException(
                status_code=410,
                detail="High-value confirmation expired. Confirm again."
            )

    restaurant = rows[0][2]

    order = Order(
        user_id=user.id,
        restaurant_id=restaurant_id,
        status="confirmed",
        subtotal=subtotal,
        delivery_fee=delivery_fee,
        total=total,
        created_at=now.isoformat()
    )

    db.add(order)
    db.flush()

    for cart_item, dish, _ in rows:
        db.add(
            OrderItem(
                order_id=order.id,
                dish_id=dish.id,
                dish_name=dish.name,
                quantity=cart_item.quantity,
                unit_price=dish.price
            )
        )

        db.delete(cart_item)

    confirmation.used = True

    if high_value_confirmation:
        high_value_confirmation.used = True

    db.commit()
    db.refresh(order)

    return {
        "success": True,
        "order_created": True,
        "message": "Order placed successfully.",
        "order_id": order.id,
        "status": order.status,
        "restaurant": restaurant.name,
        "subtotal": subtotal,
        "delivery_fee": delivery_fee,
        "total": order.total,
        "currency": "INR"
    }


@router.get("/orders")
def list_orders(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    orders = db.query(Order).filter(
        Order.user_id == user.id
    ).order_by(Order.id.desc()).all()

    return [
        {
            "order_id": order.id,
            "restaurant_id": order.restaurant_id,
            "status": order.status,
            "total": order.total,
            "created_at": order.created_at
        }
        for order in orders
    ]


@router.get("/orders/{order_id}")
def track_order(
    order_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    order = db.query(Order).filter(
        Order.id == order_id,
        Order.user_id == user.id
    ).first()

    if not order:
        raise HTTPException(
            status_code=404,
            detail="Order not found."
        )

    items = db.query(OrderItem).filter(
        OrderItem.order_id == order.id
    ).all()

    return {
        "order_id": order.id,
        "status": order.status,
        "subtotal": order.subtotal,
        "delivery_fee": order.delivery_fee,
        "total": order.total,
        "currency": "INR",
        "created_at": order.created_at,
        "items": [
            {
                "dish_id": item.dish_id,
                "name": item.dish_name,
                "quantity": item.quantity,
                "unit_price": item.unit_price
            }
            for item in items
        ]
    }


@router.post("/orders/{order_id}/cancel")
def cancel_order(
    order_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    order = db.query(Order).filter(
        Order.id == order_id,
        Order.user_id == user.id
    ).first()

    if not order:
        raise HTTPException(
            status_code=404,
            detail="Order not found."
        )

    if order.status != "confirmed":
        raise HTTPException(
            status_code=409,
            detail="This order can no longer be cancelled."
        )

    order.status = "cancelled"
    db.commit()

    return {
        "success": True,
        "message": "Order cancelled.",
        "order_id": order.id
    }
