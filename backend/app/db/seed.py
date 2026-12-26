"""Idempotent dataset seed loader & in-memory static catalog cache (RELIABILITY D8/C1)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db.models import Dish, Restaurant


@dataclass(frozen=True)
class CachedRestaurant:
    """Public-safe restaurant record (deliberately omits `description`!)."""

    id: str
    name: str
    city: str
    cuisine: str
    lat: float
    lng: float
    rating: float
    open_hours: str
    is_open: bool
    price_band: int


@dataclass(frozen=True)
class CachedDish:
    id: str
    restaurant_id: str
    name: str
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: tuple[str, ...]
    price: int
    prep_minutes: int
    rating: float


class CatalogCache:
    """In-memory read-only snapshot of static restaurants & dishes.

    Security invariant: `description` is NEVER loaded into CachedRestaurant,
    so prompt-injection payloads physically cannot leak through API/MCP/LLM code.
    """

    def __init__(self) -> None:
        self.restaurants: dict[str, CachedRestaurant] = {}
        self.dishes: dict[str, CachedDish] = {}
        self.dishes_by_restaurant: dict[str, list[CachedDish]] = {}

    def load_from_db(self, db: Session) -> None:
        rest_rows = db.scalars(select(Restaurant)).all()
        dish_rows = db.scalars(select(Dish)).all()

        restaurants: dict[str, CachedRestaurant] = {}
        for r in rest_rows:
            restaurants[r.id] = CachedRestaurant(
                id=r.id,
                name=r.name,
                city=r.city,
                cuisine=r.cuisine,
                lat=r.lat,
                lng=r.lng,
                rating=r.rating,
                open_hours=r.open_hours,
                is_open=r.is_open,
                price_band=r.price_band,
            )

        dishes: dict[str, CachedDish] = {}
        by_rest: dict[str, list[CachedDish]] = {rid: [] for rid in restaurants}
        for d in dish_rows:
            cd = CachedDish(
                id=d.id,
                restaurant_id=d.restaurant_id,
                name=d.name,
                veg_type=d.veg_type,
                jain_friendly=d.jain_friendly,
                spice_level=d.spice_level,
                allergens=tuple(d.allergens or ()),
                price=d.price,
                prep_minutes=d.prep_minutes,
                rating=d.rating,
            )
            dishes[cd.id] = cd
            by_rest.setdefault(cd.restaurant_id, []).append(cd)

        for rid in by_rest:
            by_rest[rid].sort(key=lambda x: x.id)

        self.restaurants = restaurants
        self.dishes = dishes
        self.dishes_by_restaurant = by_rest

    @property
    def is_loaded(self) -> bool:
        return bool(self.restaurants) and bool(self.dishes)


catalog_cache = CatalogCache()


def seed_database(db: Session, dataset_dir: Path | None = None) -> tuple[int, int]:
    """Idempotently upsert all 120 restaurants and 3,000 dishes in one transaction."""
    root = dataset_dir or get_settings().resolved_dataset_dir
    rest_path = root / "restaurants.json"
    dish_path = root / "dishes.json"

    restaurants_data = json.loads(rest_path.read_text(encoding="utf-8"))
    dishes_data = json.loads(dish_path.read_text(encoding="utf-8"))

    existing_rests = {r.id: r for r in db.scalars(select(Restaurant)).all()}
    for item in restaurants_data:
        rid = item["id"]
        row = existing_rests.get(rid)
        if row is None:
            row = Restaurant(
                id=rid,
                name=item["name"],
                city=item["city"],
                cuisine=item["cuisine"],
                description=item.get("description", ""),
                lat=float(item["lat"]),
                lng=float(item["lng"]),
                rating=float(item["rating"]),
                open_hours=item["open_hours"],
                is_open=bool(item["is_open"]),
                price_band=int(item["price_band"]),
            )
            db.add(row)
        else:
            row.name = item["name"]
            row.city = item["city"]
            row.cuisine = item["cuisine"]
            row.description = item.get("description", "")
            row.lat = float(item["lat"])
            row.lng = float(item["lng"])
            row.rating = float(item["rating"])
            row.open_hours = item["open_hours"]
            row.is_open = bool(item["is_open"])
            row.price_band = int(item["price_band"])

    db.flush()

    existing_dishes = {d.id: d for d in db.scalars(select(Dish)).all()}
    for item in dishes_data:
        did = item["id"]
        spice = int(item["spice_level"])
        if not (0 <= spice <= 5):
            raise ValueError(f"Dish {did} has out-of-range spice_level={spice}")
        row = existing_dishes.get(did)
        if row is None:
            row = Dish(
                id=did,
                restaurant_id=item["restaurant_id"],
                name=item["name"],
                veg_type=item["veg_type"],
                jain_friendly=bool(item["jain_friendly"]),
                spice_level=spice,
                allergens=list(item.get("allergens", [])),
                price=int(item["price"]),
                prep_minutes=int(item["prep_minutes"]),
                rating=float(item["rating"]),
            )
            db.add(row)
        else:
            row.restaurant_id = item["restaurant_id"]
            row.name = item["name"]
            row.veg_type = item["veg_type"]
            row.jain_friendly = bool(item["jain_friendly"])
            row.spice_level = spice
            row.allergens = list(item.get("allergens", []))
            row.price = int(item["price"])
            row.prep_minutes = int(item["prep_minutes"])
            row.rating = float(item["rating"])

    db.commit()
    catalog_cache.load_from_db(db)
    return len(restaurants_data), len(dishes_data)
