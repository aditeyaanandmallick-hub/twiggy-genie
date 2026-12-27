import json
from backend.core.config import DATASET_DIR
from backend.database.db import Base, engine, SessionLocal
from backend.database.models import Restaurant, Dish

def initialize_database():
    Base.metadata.create_all(bind=engine)

    db = SessionLocal()
    try:
        if db.query(Restaurant).count() == 0:
            with open(DATASET_DIR / "restaurants.json", encoding="utf-8") as file:
                restaurants = json.load(file)

            for item in restaurants:
                db.add(Restaurant(**item))

        if db.query(Dish).count() == 0:
            with open(DATASET_DIR / "dishes.json", encoding="utf-8") as file:
                dishes = json.load(file)

            for item in dishes:
                item["allergens"] = json.dumps(item.get("allergens", []))
                db.add(Dish(**item))

        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
