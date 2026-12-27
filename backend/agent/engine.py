
import json
import re
import secrets

from datetime import datetime, timedelta, timezone

from backend.database.models import (
    Restaurant,
    Dish,
    CartItem,
    UserProfile,
    Order,
    OrderItem,
    OrderConfirmation
)

DELIVERY_FEE = 30
HIGH_VALUE_THRESHOLD = 2000


def response(message, action="message", data=None, blocked=False):
    return {
        "message": message,
        "action": action,
        "data": data or {},
        "blocked": blocked
    }


def get_profile(db, user_id):
    return db.query(UserProfile).filter(
        UserProfile.user_id == user_id
    ).first()


def validate_dish(db, dish, user_id):
    restaurant = db.get(Restaurant, dish.restaurant_id)

    if not restaurant or not restaurant.is_open:
        raise ValueError("This restaurant is currently closed.")

    profile = get_profile(db, user_id)

    if profile:
        if (
            profile.diet in ("veg", "vegan", "jain")
            and dish.veg_type != "veg"
        ):
            raise ValueError(
                "This dish does not match your dietary preference."
            )

        if profile.diet == "jain" and not dish.jain_friendly:
            raise ValueError("This dish is not marked Jain-friendly.")

        user_allergens = {
            x.lower().strip()
            for x in json.loads(profile.allergens or "[]")
        }

        dish_allergens = {
            x.lower().strip()
            for x in json.loads(dish.allergens or "[]")
        }

        conflicts = user_allergens.intersection(dish_allergens)

        if conflicts:
            raise ValueError(
                "Allergen conflict: "
                + ", ".join(sorted(conflicts))
            )

    return restaurant


def get_cart(db, user_id):
    return (
        db.query(CartItem, Dish, Restaurant)
        .join(Dish, CartItem.dish_id == Dish.id)
        .join(Restaurant, Dish.restaurant_id == Restaurant.id)
        .filter(CartItem.user_id == user_id)
        .all()
    )


def cart_snapshot(db, user_id):
    rows = get_cart(db, user_id)

    if not rows:
        raise ValueError("Your cart is empty.")

    restaurant_ids = {
        restaurant.id for _, _, restaurant in rows
    }

    if len(restaurant_ids) != 1:
        raise ValueError(
            "Please order from one restaurant at a time."
        )

    for _, dish, _ in rows:
        validate_dish(db, dish, user_id)

    subtotal = sum(
        dish.price * item.quantity
        for item, dish, _ in rows
    )

    total = subtotal + DELIVERY_FEE

    profile = get_profile(db, user_id)

    if profile and profile.max_budget is not None:
        if total > profile.max_budget:
            raise ValueError(
                f"Your total is INR {total}, exceeding your saved "
                f"budget of INR {profile.max_budget}."
            )

    return (
        rows,
        next(iter(restaurant_ids)),
        subtotal,
        DELIVERY_FEE,
        total
    )


def search_restaurants(db, city="", cuisine=""):
    query = db.query(Restaurant).filter(
        Restaurant.is_open.is_(True)
    )

    if city:
        query = query.filter(
            Restaurant.city.ilike(f"%{city}%")
        )

    if cuisine:
        query = query.filter(
            Restaurant.cuisine.ilike(f"%{cuisine}%")
        )

    return query.order_by(
        Restaurant.rating.desc()
    ).limit(15).all()


def restaurant_menu(db, restaurant):
    dishes = db.query(Dish).filter(
        Dish.restaurant_id == restaurant.id
    ).all()

    return [
        {
            "id": dish.id,
            "name": dish.name,
            "price": dish.price,
            "veg_type": dish.veg_type,
            "spice_level": dish.spice_level,
            "jain_friendly": dish.jain_friendly,
            "allergens": json.loads(dish.allergens or "[]"),
            "rating": dish.rating
        }
        for dish in dishes
    ]


def preview_order(db, user_id):
    rows, restaurant_id, subtotal, delivery_fee, total = (
        cart_snapshot(db, user_id)
    )

    confirmation_id = secrets.token_urlsafe(32)
    expires_at = (
        datetime.now(timezone.utc) + timedelta(minutes=10)
    )

    db.add(OrderConfirmation(
        confirmation_id=confirmation_id,
        user_id=user_id,
        total=total,
        expires_at=expires_at.isoformat(),
        used=False
    ))

    db.commit()

    items = [
        {
            "dish": dish.name,
            "quantity": item.quantity,
            "unit_price": dish.price,
            "line_total": dish.price * item.quantity
        }
        for item, dish, _ in rows
    ]

    return {
        "restaurant_id": restaurant_id,
        "items": items,
        "subtotal": subtotal,
        "delivery_fee": delivery_fee,
        "total": total,
        "currency": "INR",
        "confirmation_id": confirmation_id,
        "expires_at": expires_at.isoformat(),
        "requires_second_confirmation": (
            total > HIGH_VALUE_THRESHOLD
        )
    }


def place_confirmed_order(
    db,
    user_id,
    confirmation_id,
    high_value_confirmation_id=""
):
    now = datetime.now(timezone.utc)

    confirmation = db.query(OrderConfirmation).filter_by(
        confirmation_id=confirmation_id,
        user_id=user_id,
        used=False
    ).first()

    if not confirmation:
        raise ValueError(
            "Invalid or already-used confirmation. Preview again."
        )

    expiry = datetime.fromisoformat(confirmation.expires_at)

    if expiry.tzinfo is None:
        expiry = expiry.replace(tzinfo=timezone.utc)

    if expiry <= now:
        raise ValueError(
            "Confirmation expired. Preview your cart again."
        )

    rows, restaurant_id, subtotal, delivery_fee, total = (
        cart_snapshot(db, user_id)
    )

    if total != confirmation.total:
        raise ValueError(
            "Your cart changed. Preview the order again."
        )

    high_confirmation = None

    if total > HIGH_VALUE_THRESHOLD:
        if not high_value_confirmation_id:
            high_confirmation = db.query(
                OrderConfirmation
            ).filter(
                OrderConfirmation.user_id == user_id,
                OrderConfirmation.confirmation_id.like("HV-%"),
                OrderConfirmation.total == total,
                OrderConfirmation.used.is_(False)
            ).first()

            if high_confirmation:
                high_expiry = datetime.fromisoformat(
                    high_confirmation.expires_at
                )

                if high_expiry.tzinfo is None:
                    high_expiry = high_expiry.replace(
                        tzinfo=timezone.utc
                    )

                if high_expiry <= now:
                    high_confirmation = None

            if not high_confirmation:
                high_confirmation = OrderConfirmation(
                    confirmation_id=(
                        "HV-" + secrets.token_urlsafe(32)
                    ),
                    user_id=user_id,
                    total=total,
                    expires_at=(
                        now + timedelta(minutes=5)
                    ).isoformat(),
                    used=False
                )

                db.add(high_confirmation)
                db.commit()
                db.refresh(high_confirmation)

            return {
                "requires_additional_confirmation": True,
                "high_value_confirmation_id":
                    high_confirmation.confirmation_id,
                "total": total
            }

        high_confirmation = db.query(
            OrderConfirmation
        ).filter_by(
            confirmation_id=high_value_confirmation_id,
            user_id=user_id,
            total=total,
            used=False
        ).first()

        if (
            not high_confirmation
            or not high_confirmation.confirmation_id.startswith("HV-")
        ):
            raise ValueError(
                "Invalid high-value confirmation."
            )

        high_expiry = datetime.fromisoformat(
            high_confirmation.expires_at
        )

        if high_expiry.tzinfo is None:
            high_expiry = high_expiry.replace(
                tzinfo=timezone.utc
            )

        if high_expiry <= now:
            raise ValueError(
                "High-value confirmation expired."
            )

    order = Order(
        user_id=user_id,
        restaurant_id=restaurant_id,
        status="confirmed",
        subtotal=subtotal,
        delivery_fee=delivery_fee,
        total=total,
        created_at=now.isoformat()
    )

    db.add(order)
    db.flush()

    for item, dish, _ in rows:
        db.add(OrderItem(
            order_id=order.id,
            dish_id=dish.id,
            dish_name=dish.name,
            quantity=item.quantity,
            unit_price=dish.price
        ))

        db.delete(item)

    confirmation.used = True

    if high_confirmation:
        high_confirmation.used = True

    db.commit()
    db.refresh(order)

    return {
        "order_created": True,
        "order_id": order.id,
        "total": total,
        "status": order.status
    }


def handle_chat(
    db,
    user,
    message,
    confirmation_id="",
    high_value_confirmation_id="",
    user_confirmed=False,
    order_id=None
):
    text = message.lower().strip()

    if not text:
        return response(
            "Tell me what food you're looking for."
        )

    try:
        # ORDER CANCELLATION
        if any(word in text for word in (
            "cancel order",
            "cancel my order"
        )):
            if not order_id:
                match = re.search(r"\b(\d+)\b", text)
                order_id = int(match.group(1)) if match else None

            if not order_id:
                return response(
                    "Please provide the order ID you want to cancel."
                )

            order = db.query(Order).filter(
                Order.id == order_id,
                Order.user_id == user.id
            ).first()

            if not order:
                raise ValueError("Order not found.")

            if order.status != "confirmed":
                raise ValueError(
                    "This order can no longer be cancelled."
                )

            order.status = "cancelled"
            db.commit()

            return response(
                f"Order #{order.id} has been cancelled.",
                "cancel_order",
                {
                    "order_id": order.id,
                    "status": order.status
                }
            )

        # ORDER TRACKING
        if any(word in text for word in (
            "track order",
            "order status",
            "where is my order"
        )):
            if not order_id:
                match = re.search(r"\b(\d+)\b", text)
                order_id = int(match.group(1)) if match else None

            if not order_id:
                return response(
                    "Please provide your order ID."
                )

            order = db.query(Order).filter(
                Order.id == order_id,
                Order.user_id == user.id
            ).first()

            if not order:
                raise ValueError("Order not found.")

            return response(
                f"Order #{order.id} status: {order.status}.",
                "track_order",
                {
                    "order_id": order.id,
                    "status": order.status,
                    "total": order.total
                }
            )

        # EXPLICIT ORDER CONFIRMATION
        if user_confirmed:
            if not confirmation_id:
                raise ValueError(
                    "A valid order preview confirmation ID is required."
                )

            result = place_confirmed_order(
                db,
                user.id,
                confirmation_id,
                high_value_confirmation_id
            )

            if result.get("requires_additional_confirmation"):
                return response(
                    "This order exceeds INR 2,000. "
                    "Please explicitly confirm the additional amount "
                    "before I place it.",
                    "high_value_confirmation",
                    result
                )

            return response(
                f"Your order #{result['order_id']} has been placed. "
                f"Total: INR {result['total']}.",
                "place_order",
                result
            )

        # ORDER PREVIEW
        if any(word in text for word in (
            "preview order",
            "checkout",
            "place order",
            "show my total",
            "review my order"
        )):
            result = preview_order(db, user.id)

            return response(
                f"Your order total is INR {result['total']}, "
                f"including INR {result['delivery_fee']} delivery. "
                "Please review the items and explicitly confirm "
                "before placing the order.",
                "preview_order",
                result
            )

        # ADD DISH TO CART
        add_intent = (
            re.match(
                r"^(add|please add|i want|i'd like|i would like|"
                r"put|include)\b",
                text
            ) is not None
            or (
                "add" in text
                and "cart" in text
            )
            or re.match(r"^order\s+", text) is not None
        )

        if add_intent:
            dish_id_match = re.search(
                r"\bD\d{4,}\b",
                text,
                re.IGNORECASE
            )

            dish_id = (
                dish_id_match.group(0).upper()
                if dish_id_match else ""
            )

            quantity_text = text

            if dish_id:
                quantity_text = quantity_text.replace(
                    dish_id.lower(), ""
                )

            quantity_match = re.search(
                r"\b(\d+)\b",
                quantity_text
            )

            quantity = (
                int(quantity_match.group(1))
                if quantity_match else 1
            )

            if quantity < 1 or quantity > 20:
                raise ValueError(
                    "Quantity must be between 1 and 20."
                )

            named_restaurant = None

            all_restaurants = db.query(Restaurant).all()

            for candidate in sorted(
                all_restaurants,
                key=lambda item: len(item.name),
                reverse=True
            ):
                if candidate.name.lower() in text:
                    named_restaurant = candidate
                    break

            if dish_id:
                query = db.query(Dish).filter(
                    Dish.id == dish_id
                )
            else:
                cleaned = text

                cleaned = re.sub(
                    r"\b(please|add|i want|i'd like|i would like|"
                    r"put|include|order)\b",
                    " ",
                    cleaned
                )

                cleaned = re.sub(
                    r"\b\d+\b",
                    " ",
                    cleaned
                )

                cleaned = re.sub(
                    r"\b(to my cart|to the cart|to cart|"
                    r"in my cart|in the cart|from the menu|"
                    r"into my cart|into the cart)\b",
                    " ",
                    cleaned
                )

                if named_restaurant:
                    cleaned = cleaned.replace(
                        named_restaurant.name.lower(),
                        " "
                    )

                cleaned = re.sub(
                    r"\s+",
                    " ",
                    cleaned
                ).strip(" .,!?")

                if not cleaned:
                    return response(
                        "Please tell me the dish name you'd like to add."
                    )

                query = db.query(Dish).filter(
                    Dish.name.ilike(f"%{cleaned}%")
                )

            if named_restaurant:
                query = query.filter(
                    Dish.restaurant_id == named_restaurant.id
                )

            query = query.join(
                Restaurant,
                Dish.restaurant_id == Restaurant.id
            ).filter(
                Restaurant.is_open.is_(True)
            )

            dishes = query.limit(20).all()

            if not dishes:
                return response(
                    "I couldn't find that dish at an open restaurant. "
                    "Try its exact menu name or restaurant name."
                )

            valid_matches = []
            blocked_reasons = []

            for candidate_dish in dishes:
                try:
                    candidate_restaurant = validate_dish(
                        db,
                        candidate_dish,
                        user.id
                    )

                    valid_matches.append(
                        (candidate_dish, candidate_restaurant)
                    )

                except ValueError as error:
                    blocked_reasons.append(str(error))

            if not valid_matches:
                reason = (
                    blocked_reasons[0]
                    if blocked_reasons
                    else "This dish cannot be added."
                )

                raise ValueError(reason)

            if len(valid_matches) > 1:
                choices = [
                    {
                        "dish_id": candidate_dish.id,
                        "dish": candidate_dish.name,
                        "restaurant": candidate_restaurant.name,
                        "price": candidate_dish.price
                    }
                    for candidate_dish, candidate_restaurant
                    in valid_matches
                ]

                return response(
                    "I found multiple eligible matches. "
                    "Please specify the restaurant or dish ID.",
                    "choose_dish",
                    {"matches": choices}
                )

            dish, restaurant = valid_matches[0]

            existing = db.query(CartItem).filter_by(
                user_id=user.id,
                dish_id=dish.id
            ).first()

            if existing:
                if existing.quantity + quantity > 20:
                    raise ValueError(
                        "Maximum quantity is 20 per dish."
                    )

                existing.quantity += quantity
            else:
                db.add(CartItem(
                    user_id=user.id,
                    dish_id=dish.id,
                    quantity=quantity
                ))

            db.commit()

            return response(
                f"Added {quantity} × {dish.name} from "
                f"{restaurant.name} to your cart. "
                "Would you like to view your cart?",
                "add_to_cart",
                {
                    "dish_id": dish.id,
                    "quantity_added": quantity,
                    "restaurant": restaurant.name
                }
            )

        # RESTAURANT DISCOVERY
        search_phrases = (
            "show me restaurants",
            "show restaurants",
            "find restaurants",
            "search restaurants",
            "list restaurants",
            "recommend restaurants",
            "nearby restaurants",
            "restaurants in",
            "restaurant in",
            "find food",
            "recommend food",
            "all restaurants",
            "more restaurants"
        )

        search_intent = any(
            phrase in text for phrase in search_phrases
        )

        if not search_intent and any(
            word in text for word in (
                "restaurants",
                "restaurant",
                "recommend",
                "search"
            )
        ):
            search_intent = True

        named_restaurant = None

        all_restaurants = db.query(Restaurant).all()

        for candidate in sorted(
            all_restaurants,
            key=lambda item: len(item.name),
            reverse=True
        ):
            if candidate.name.lower() in text:
                named_restaurant = candidate
                break

        if (
            named_restaurant
            and not any(phrase in text for phrase in (
                "all restaurants",
                "more restaurants",
                "other restaurants"
            ))
        ):
            if not named_restaurant.is_open:
                raise ValueError(
                    "This restaurant is currently closed."
                )

            menu = restaurant_menu(
                db,
                named_restaurant
            )

            return response(
                f"Here's the menu at {named_restaurant.name}. "
                "Tell me which dish you'd like.",
                "get_menu",
                {
                    "restaurant": {
                        "id": named_restaurant.id,
                        "name": named_restaurant.name,
                        "city": named_restaurant.city
                    },
                    "menu": menu
                }
            )

        if search_intent:
            profile = get_profile(db, user.id)

            available_cities = [
                row[0]
                for row in db.query(
                    Restaurant.city
                ).distinct().all()
                if row[0]
            ]

            requested_city = next(
                (
                    city for city in available_cities
                    if city.lower() in text
                ),
                ""
            )

            city = requested_city or (
                profile.city
                if profile and profile.city
                else ""
            )

            cuisine_options = (
                "south indian",
                "north indian",
                "chinese",
                "italian",
                "continental",
                "street food",
                "seafood",
                "desserts",
                "biryani",
                "healthy"
            )

            cuisine = next(
                (
                    value for value in cuisine_options
                    if value in text
                ),
                ""
            )

            restaurants = search_restaurants(
                db,
                city=city,
                cuisine=cuisine
            )

            if not restaurants:
                location_message = (
                    f" in {city}" if city else ""
                )

                return response(
                    f"I couldn't find open restaurants{location_message}.",
                    "search_restaurants",
                    {"restaurants": []}
                )

            matches = [
                {
                    "id": restaurant.id,
                    "name": restaurant.name,
                    "city": restaurant.city,
                    "cuisine": restaurant.cuisine,
                    "rating": restaurant.rating,
                    "price_band": restaurant.price_band
                }
                for restaurant in restaurants
            ]

            location_message = (
                f" in {city}" if city else ""
            )

            return response(
                f"Here are open restaurants{location_message}. "
                "Tell me a restaurant name to explore its menu.",
                "search_restaurants",
                {"restaurants": matches}
            )

        # CART VIEW
        if any(phrase in text for phrase in (
            "view cart",
            "show cart",
            "my cart",
            "what is in my cart",
            "what's in my cart"
        )):
            rows = get_cart(db, user.id)
            items = []
            subtotal = 0

            for item, dish, restaurant in rows:
                line_total = dish.price * item.quantity
                subtotal += line_total

                items.append({
                    "dish": dish.name,
                    "restaurant": restaurant.name,
                    "quantity": item.quantity,
                    "unit_price": dish.price,
                    "line_total": line_total
                })

            total = subtotal + (
                DELIVERY_FEE if items else 0
            )

            return response(
                f"Your cart has {len(items)} different items. "
                f"Subtotal: INR {subtotal}. Total: INR {total}.",
                "view_cart",
                {
                    "items": items,
                    "subtotal": subtotal,
                    "delivery_fee": (
                        DELIVERY_FEE if items else 0
                    ),
                    "total": total
                }
            )

        return response(
            "I can help you discover restaurants, explore menus, "
            "add dishes to your cart, preview orders, and track orders. "
            "What would you like to do?"
        )

    except ValueError as error:
        db.rollback()
        return response(
            str(error),
            "blocked",
            blocked=True
        )

    except Exception:
        db.rollback()
        raise
