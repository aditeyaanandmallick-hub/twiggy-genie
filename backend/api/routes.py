import json
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from backend.database.db import get_db
from backend.database.models import Restaurant, Dish

router = APIRouter(prefix="/api", tags=["Food Discovery"])

@router.get("/restaurants")
def search_restaurants(
    city: str | None = None,
    cuisine: str | None = None,
    open_only: bool = True,
    db: Session = Depends(get_db)
):
    query = db.query(Restaurant)

    if city:
        query = query.filter(Restaurant.city.ilike(f"%{city}%"))

    if cuisine:
        query = query.filter(Restaurant.cuisine.ilike(f"%{cuisine}%"))

    if open_only:
        query = query.filter(Restaurant.is_open.is_(True))

    results = query.order_by(Restaurant.rating.desc()).all()

    return [
        {
            "id": r.id,
            "name": r.name,
            "city": r.city,
            "cuisine": r.cuisine,
            "description": r.description,
            "rating": r.rating,
            "open_hours": r.open_hours,
            "is_open": r.is_open,
            "price_band": r.price_band
        }
        for r in results
    ]

@router.get("/restaurants/{restaurant_id}/menu")
def get_menu(
    restaurant_id: str,
    db: Session = Depends(get_db)
):
    restaurant = db.get(Restaurant, restaurant_id)

    if not restaurant:
        raise HTTPException(status_code=404, detail="Restaurant not found")

    dishes = db.query(Dish).filter(
        Dish.restaurant_id == restaurant_id
    ).all()

    return {
        "restaurant": {
            "id": restaurant.id,
            "name": restaurant.name,
            "city": restaurant.city,
            "is_open": restaurant.is_open
        },
        "menu": [
            {
                "id": d.id,
                "restaurant_id": d.restaurant_id,
                "name": d.name,
                "veg_type": d.veg_type,
                "jain_friendly": d.jain_friendly,
                "spice_level": d.spice_level,
                "allergens": json.loads(d.allergens),
                "price": d.price,
                "prep_minutes": d.prep_minutes,
                "rating": d.rating
            }
            for d in dishes
        ]
    }

@router.get("/dishes/search")
def search_dishes(
    city: str | None = None,
    vegetarian: bool = False,
    max_price: int | None = Query(default=None, ge=0),
    max_spice: int | None = Query(default=None, ge=0, le=5),
    db: Session = Depends(get_db)
):
    query = db.query(Dish).join(
        Restaurant,
        Dish.restaurant_id == Restaurant.id
    ).filter(Restaurant.is_open.is_(True))

    if city:
        query = query.filter(Restaurant.city.ilike(f"%{city}%"))

    if vegetarian:
        query = query.filter(Dish.veg_type == "veg")

    if max_price is not None:
        query = query.filter(Dish.price <= max_price)

    if max_spice is not None:
        query = query.filter(Dish.spice_level <= max_spice)

    return [
        {
            "id": d.id,
            "restaurant_id": d.restaurant_id,
            "restaurant_name": d.restaurant.name,
            "name": d.name,
            "veg_type": d.veg_type,
            "spice_level": d.spice_level,
            "allergens": json.loads(d.allergens),
            "price": d.price,
            "prep_minutes": d.prep_minutes,
            "rating": d.rating
        }
        for d in query.all()
    ]
