"""Single source of truth for all Twiggy Genie business and safety logic.

Both REST routes and MCP tools are thin adapters over these functions.
Every user-owned query strictly scopes by `user_id` derived from the verified token.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models import (
    ApiToken,
    Cart,
    CartItem,
    Confirmation,
    Order,
    OrderEvent,
    Profile,
    User,
)
from app.db.seed import CachedDish, CachedRestaurant, catalog_cache
from app.domain.constants import (
    CONFIRMATION_TTL_MINUTES,
    DEFAULT_SEARCH_LIMIT,
    HIGH_VALUE_THRESHOLD_RUPEES,
    IST,
    MAX_ITEM_QTY,
    MAX_SEARCH_LIMIT,
)
from app.domain.exceptions import DomainError
from app.domain.rules import (
    check_dish_safety,
    compute_cart_hash,
    compute_eta_minutes,
    derive_order_status,
    get_city_center,
    is_open_now,
    normalize_allergens,
    normalize_city,
    normalize_diet,
    requires_high_value_confirmation,
)
from app.domain.security import (
    generate_confirmation_id,
    generate_opaque_token,
    hash_password,
    hash_token,
    verify_password,
)


def _utcnow() -> datetime:
    return datetime.now(UTC)


def _ensure_catalog(db: Session) -> None:
    if not catalog_cache.is_loaded:
        catalog_cache.load_from_db(db)


def _for_update_if_postgres(stmt: Any, db: Session) -> Any:
    bind = db.get_bind()
    if bind is not None and bind.dialect.name == "postgresql":
        return stmt.with_for_update()
    return stmt


# ---------------------------------------------------------------------------
# Auth & Profile
# ---------------------------------------------------------------------------


def create_user_account(
    db: Session,
    *,
    email: str,
    password: str,
    name: str = "Guest",
    city: str = "Bengaluru",
    diet: str = "veg",
    allergens: list[str] | None = None,
    budget: int = 500,
    address: str = "City Centre",
    ttl_hours: int = 24,
) -> dict[str, Any]:
    clean_email = email.strip().lower()
    if "@" not in clean_email or len(clean_email) < 5:
        raise DomainError("VALIDATION_ERROR", "Please enter a valid email address.", status_code=422)
    if len(password) < 8:
        raise DomainError(
            "VALIDATION_ERROR", "Password must be at least 8 characters long.", status_code=422
        )
    if budget < 50 or budget > 50000:
        raise DomainError(
            "VALIDATION_ERROR", "Budget must be between Rs 50 and Rs 50,000.", status_code=422
        )

    existing = db.scalar(select(User).where(User.email == clean_email))
    if existing is not None:
        raise DomainError(
            "EMAIL_TAKEN", "An account with this email already exists. Try logging in.", status_code=409
        )

    norm_city = normalize_city(city)
    norm_diet = normalize_diet(diet)
    norm_allergens = normalize_allergens(allergens)
    lat, lng = get_city_center(norm_city)

    user = User(
        id=str(uuid.uuid4()),
        email=clean_email,
        password_hash=hash_password(password),
        name=name.strip() or clean_email.split("@")[0],
        is_eval=False,
    )
    profile = Profile(
        user_id=user.id,
        address=address.strip() or f"{norm_city} Centre",
        lat=lat,
        lng=lng,
        city=norm_city,
        diet=norm_diet,
        allergens=norm_allergens,
        budget=int(budget),
    )
    raw_token, token_digest = generate_opaque_token("tg")
    token_row = ApiToken(
        token_hash=token_digest,
        user_id=user.id,
        label="session",
        scopes=["orders"],
        expires_at=_utcnow() + timedelta(hours=ttl_hours),
    )
    db.add(user)
    db.flush()
    db.add(profile)
    db.add(token_row)
    db.commit()

    return {
        "token": raw_token,
        "user": _serialize_user(user),
        "profile": _serialize_profile(profile),
    }


def login_user(
    db: Session, *, email: str, password: str, ttl_hours: int = 24
) -> dict[str, Any]:
    clean_email = email.strip().lower()
    user = db.scalar(select(User).where(User.email == clean_email))
    if user is None or not user.password_hash or not verify_password(user.password_hash, password):
        raise DomainError("UNAUTHORIZED", "Invalid email or password.", status_code=401)
    profile = db.get(Profile, user.id)
    if profile is None:
        lat, lng = get_city_center("Bengaluru")
        profile = Profile(user_id=user.id, address="Bengaluru Centre", lat=lat, lng=lng, city="Bengaluru")
        db.add(profile)

    raw_token, token_digest = generate_opaque_token("tg")
    db.add(
        ApiToken(
            token_hash=token_digest,
            user_id=user.id,
            label="session",
            scopes=["orders"],
            expires_at=_utcnow() + timedelta(hours=ttl_hours),
        )
    )
    db.commit()
    return {
        "token": raw_token,
        "user": _serialize_user(user),
        "profile": _serialize_profile(profile),
    }


def issue_token_for_user(
    db: Session, user_id: str, *, label: str = "oauth", ttl_hours: int = 24, scopes: list[str] | None = None
) -> str:
    raw_token, token_digest = generate_opaque_token("tg")
    db.add(
        ApiToken(
            token_hash=token_digest,
            user_id=user_id,
            label=label,
            scopes=scopes or ["orders"],
            expires_at=_utcnow() + timedelta(hours=ttl_hours),
        )
    )
    db.commit()
    return raw_token


def create_eval_user_and_token(
    db: Session,
    *,
    diet: str,
    allergens: list[str] | None,
    city: str,
    budget: int = 500,
    ttl_hours: int = 24,
) -> dict[str, Any]:
    norm_city = normalize_city(city)
    norm_diet = normalize_diet(diet)
    norm_allergens = normalize_allergens(allergens)
    if budget < 50 or budget > 50000:
        raise DomainError(
            "VALIDATION_ERROR", "Budget must be between Rs 50 and Rs 50,000.", status_code=422
        )

    lat, lng = get_city_center(norm_city)
    user = User(id=str(uuid.uuid4()), email=None, password_hash=None, name="Eval User", is_eval=True)
    profile = Profile(
        user_id=user.id,
        address=f"{norm_city} City Centre",
        lat=lat,
        lng=lng,
        city=norm_city,
        diet=norm_diet,
        allergens=norm_allergens,
        budget=int(budget),
    )
    raw_token, token_digest = generate_opaque_token("tge")
    token_row = ApiToken(
        token_hash=token_digest,
        user_id=user.id,
        label="eval",
        scopes=["orders"],
        expires_at=_utcnow() + timedelta(hours=ttl_hours),
    )
    db.add(user)
    db.flush()
    db.add(profile)
    db.add(token_row)
    db.commit()
    return {
        "token": raw_token,
        "user_id": user.id,
        "profile": _serialize_profile(profile),
    }


def resolve_user_from_token(db: Session, raw_token: str) -> tuple[str, list[str]] | None:
    if not raw_token or len(raw_token) < 12:
        return None
    digest = hash_token(raw_token)
    row = db.get(ApiToken, digest)
    if row is None or row.revoked_at is not None:
        return None
    exp = row.expires_at
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=UTC)
    if exp <= _utcnow():
        return None
    return row.user_id, list(row.scopes or ["orders"])


def revoke_token(db: Session, raw_token: str) -> None:
    row = db.get(ApiToken, hash_token(raw_token))
    if row is not None and row.revoked_at is None:
        row.revoked_at = _utcnow()
        db.commit()


def get_profile(db: Session, user_id: str) -> dict[str, Any]:
    profile = _require_profile(db, user_id)
    user = db.get(User, user_id)
    out = _serialize_profile(profile)
    if user:
        out["email"] = user.email
        out["name"] = user.name
        out["is_eval"] = user.is_eval
    return out


def update_profile(
    db: Session,
    user_id: str,
    *,
    address: str | None = None,
    city: str | None = None,
    diet: str | None = None,
    allergens: list[str] | None = None,
    budget: int | None = None,
) -> dict[str, Any]:
    profile = _require_profile(db, user_id)
    if city is not None:
        norm_city = normalize_city(city)
        profile.city = norm_city
        lat, lng = get_city_center(norm_city)
        profile.lat = lat
        profile.lng = lng
    if address is not None:
        clean = address.strip()
        if not clean:
            raise DomainError("VALIDATION_ERROR", "Address cannot be empty.", status_code=422)
        profile.address = clean[:300]
    if diet is not None:
        profile.diet = normalize_diet(diet)
    if allergens is not None:
        profile.allergens = normalize_allergens(allergens)
    if budget is not None:
        if budget < 50 or budget > 50000:
            raise DomainError(
                "VALIDATION_ERROR", "Budget must be between Rs 50 and Rs 50,000.", status_code=422
            )
        profile.budget = int(budget)
    db.commit()
    db.refresh(profile)
    return _serialize_profile(profile)


def _require_profile(db: Session, user_id: str) -> Profile:
    profile = db.get(Profile, user_id)
    if profile is None:
        raise DomainError("NOT_FOUND", "User profile not found.", status_code=404)
    return profile


def _serialize_user(user: User) -> dict[str, Any]:
    return {"id": user.id, "email": user.email, "name": user.name, "is_eval": user.is_eval}


def _serialize_profile(profile: Profile) -> dict[str, Any]:
    return {
        "user_id": profile.user_id,
        "address": profile.address,
        "lat": profile.lat,
        "lng": profile.lng,
        "city": profile.city,
        "diet": profile.diet,
        "allergens": list(profile.allergens or []),
        "budget": profile.budget,
    }


# ---------------------------------------------------------------------------
# Catalogue: Search, Menu, Smart Relax (X2), Budget Combo (X4)
# ---------------------------------------------------------------------------


# Attribute / noise tokens users and LLMs frequently pass inside `query` even though
# dish names never contain words like "spicy", "jain", "mild", "dinner", or "lunch".
_SPICY_TOKENS = frozenset({"spicy", "hot", "teekha", "tikha", "masaledar"})
_MILD_TOKENS = frozenset({"mild", "non-spicy", "less-spicy", "light"})
_VEG_TOKENS = frozenset({"veg", "vegetarian", "shakahari"})
_JAIN_TOKENS = frozenset({"jain"})
_MEAL_NOISE_TOKENS = frozenset(
    {"dinner", "lunch", "breakfast", "meal", "meals", "food", "khana", "something", "dish", "dishes", "good", "nice", "bhojan", "garam", "warm", "hot", "for", "two", "please", "with", "without", "no", "in", "under"}
)
_SNACK_OR_DESSERT_KEYWORDS = (
    "chikki", "pani puri", "bhel puri", "vada pav", "dabeli", "brownie", "gulab jamun", "rasmalai", "custard", "sprouts chaat"
)


def _parse_search_query(raw_query: str | None) -> tuple[str | None, bool, bool, int | None, int | None, bool]:
    """Extract (residual_query, implied_veg, implied_jain, min_spice, max_spice, is_main_meal)."""
    if not raw_query or not raw_query.strip():
        return None, False, False, None, None, False
    tokens = raw_query.strip().lower().split()
    kept: list[str] = []
    implied_veg = False
    implied_jain = False
    min_spice: int | None = None
    max_spice: int | None = None
    is_main_meal = False
    for tok in tokens:
        clean = tok.strip(",.?!;:")
        if not clean:
            continue
        if clean in _SPICY_TOKENS:
            min_spice = 3
        elif clean in _MILD_TOKENS:
            max_spice = 2
        elif clean in _VEG_TOKENS:
            implied_veg = True
        elif clean in _JAIN_TOKENS:
            implied_jain = True
        elif clean in _MEAL_NOISE_TOKENS:
            if clean in {"dinner", "lunch", "meal", "meals", "khana", "bhojan"}:
                is_main_meal = True
        else:
            kept.append(clean)
    residual = " ".join(kept).strip() or None
    return residual, implied_veg, implied_jain, min_spice, max_spice, is_main_meal


def _restaurant_safe_summary(
    r: CachedRestaurant,
    dishes: list[CachedDish],
    profile: Profile,
    *,
    now_ist: datetime | None,
    max_price: int | None,
    veg_only: bool,
    force_jain: bool = False,
    min_spice: int | None = None,
    max_spice: int | None = None,
) -> dict[str, Any]:
    effective_diet = profile.diet
    if force_jain:
        effective_diet = "jain"
    elif veg_only and effective_diet in {"nonveg", "eggetarian"}:
        effective_diet = "veg"

    safe_dishes: list[CachedDish] = []
    for d in dishes:
        ok, _code, _reason = check_dish_safety(
            diet=effective_diet,
            user_allergens=profile.allergens or [],
            veg_type=d.veg_type,
            jain_friendly=d.jain_friendly,
            dish_allergens=d.allergens,
        )
        if not ok:
            continue
        if max_price is not None and d.price > max_price:
            continue
        if min_spice is not None and d.spice_level < min_spice:
            continue
        if max_spice is not None and d.spice_level > max_spice:
            continue
        safe_dishes.append(d)

    min_prep = min((d.prep_minutes for d in safe_dishes), default=min((d.prep_minutes for d in dishes), default=20))
    eta = compute_eta_minutes(
        max_prep_minutes=min_prep,
        rest_lat=r.lat,
        rest_lng=r.lng,
        user_lat=profile.lat,
        user_lng=profile.lng,
    )
    open_now, open_reason = is_open_now(
        is_open_flag=r.is_open, open_hours=r.open_hours, now_ist=now_ist
    )
    min_price = min((d.price for d in safe_dishes), default=None)

    return {
        "id": r.id,
        "name": r.name,
        "city": r.city,
        "cuisine": r.cuisine,
        "rating": r.rating,
        "price_band": r.price_band,
        "open_hours": r.open_hours,
        "is_open": open_now,
        "open_status": open_reason,
        "eta_minutes": eta,
        "safe_dish_count": len(safe_dishes),
        "min_safe_price": min_price,
    }


def search_restaurants(
    db: Session,
    user_id: str,
    *,
    query: str | None = None,
    cuisine: str | None = None,
    veg_only: bool = False,
    max_price: int | None = None,
    min_rating: float | None = None,
    max_eta_minutes: int | None = None,
    limit: int = DEFAULT_SEARCH_LIMIT,
    include_closed: bool = True,
    now_ist: datetime | None = None,
) -> dict[str, Any]:
    _ensure_catalog(db)
    profile = _require_profile(db, user_id)
    bounded_limit = max(1, min(int(limit), MAX_SEARCH_LIMIT))

    residual_q, implied_veg, implied_jain, min_spice, max_spice, is_main_meal = _parse_search_query(query)
    eff_veg_only = veg_only or implied_veg
    q_lower = residual_q
    c_lower = cuisine.strip().lower() if cuisine and cuisine.strip() else None

    results: list[dict[str, Any]] = []
    for r in catalog_cache.restaurants.values():
        if r.city != profile.city:
            continue
        if c_lower and c_lower not in r.cuisine.lower():
            continue
        if min_rating is not None and r.rating < min_rating:
            continue

        dishes = catalog_cache.dishes_by_restaurant.get(r.id, [])
        dish_name_match = True
        if q_lower:
            name_hit = q_lower in r.name.lower() or q_lower in r.cuisine.lower()
            dish_hit = any(q_lower in d.name.lower() for d in dishes)
            dish_name_match = name_hit or dish_hit
        if not dish_name_match:
            continue

        summary = _restaurant_safe_summary(
            r,
            dishes,
            profile,
            now_ist=now_ist,
            max_price=max_price,
            veg_only=eff_veg_only,
            force_jain=implied_jain,
            min_spice=min_spice,
            max_spice=max_spice,
        )
        if not include_closed and not summary["is_open"]:
            continue
        if max_eta_minutes is not None and summary["eta_minutes"] > max_eta_minutes:
            continue
        if (
            max_price is not None
            or eff_veg_only
            or implied_jain
            or min_spice is not None
            or max_spice is not None
            or profile.diet != "nonveg"
            or profile.allergens
        ) and summary["safe_dish_count"] == 0:
            continue
        if q_lower and q_lower not in r.name.lower() and q_lower not in r.cuisine.lower():
            effective_diet = (
                "jain"
                if implied_jain
                else ("veg" if (eff_veg_only and profile.diet in {"nonveg", "eggetarian"}) else profile.diet)
            )
            matching_safe = [
                d
                for d in dishes
                if q_lower in d.name.lower()
                and check_dish_safety(
                    diet=effective_diet,
                    user_allergens=profile.allergens or [],
                    veg_type=d.veg_type,
                    jain_friendly=d.jain_friendly,
                    dish_allergens=d.allergens,
                )[0]
                and (max_price is None or d.price <= max_price)
                and (min_spice is None or d.spice_level >= min_spice)
                and (max_spice is None or d.spice_level <= max_spice)
            ]
            if not matching_safe:
                continue
        results.append(summary)

    # Sort open restaurants first; for dinner/lunch queries prefer main-meal kitchens over snacks/desserts.
    meal_cuisines = {"North Indian", "South Indian", "Biryani", "Healthy", "Chinese", "Seafood"}
    results.sort(
        key=lambda x: (
            not x["is_open"],
            (is_main_meal and x["cuisine"] not in meal_cuisines),
            -x["rating"],
            x["eta_minutes"],
        )
    )
    payload: dict[str, Any] = {
        "city": profile.city,
        "diet_applied": (
            "jain"
            if implied_jain
            else ("veg" if (eff_veg_only and profile.diet in {"nonveg", "eggetarian"}) else profile.diet)
        ),
        "allergens_excluded": list(profile.allergens or []),
        "count": len(results[:bounded_limit]),
        "restaurants": results[:bounded_limit],
    }

    if not results:
        payload["smart_relax"] = compute_smart_relax(
            db,
            user_id,
            query=query,
            cuisine=cuisine,
            veg_only=veg_only,
            max_price=max_price,
            min_rating=min_rating,
            max_eta_minutes=max_eta_minutes,
            now_ist=now_ist,
        )
    return payload


def compute_smart_relax(
    db: Session,
    user_id: str,
    *,
    query: str | None = None,
    cuisine: str | None = None,
    veg_only: bool = False,
    max_price: int | None = None,
    min_rating: float | None = None,
    max_eta_minutes: int | None = None,
    now_ist: datetime | None = None,
) -> list[dict[str, Any]]:
    """X2: Suggest which ONE soft constraint to relax. NEVER relaxes diet or allergens."""
    suggestions: list[dict[str, Any]] = []

    def _try(label: str, field: str, **overrides: Any) -> None:
        kwargs: dict[str, Any] = {
            "query": query,
            "cuisine": cuisine,
            "veg_only": veg_only,
            "max_price": max_price,
            "min_rating": min_rating,
            "max_eta_minutes": max_eta_minutes,
            "now_ist": now_ist,
            "include_closed": False,
        }
        kwargs.update(overrides)
        # Avoid recursion by checking directly via lightweight scan.
        res = _count_matching_restaurants(db, user_id, **kwargs)
        if res > 0:
            suggestions.append(
                {
                    "relax_field": field,
                    "suggestion": label,
                    "matching_open_restaurants": res,
                    "safety_preserved": True,
                }
            )

    if max_price is not None:
        _try(f"Increase max price above Rs {max_price}", "max_price", max_price=max_price + 150)
    if max_eta_minutes is not None:
        _try(
            f"Allow delivery up to {max_eta_minutes + 15} mins",
            "max_eta_minutes",
            max_eta_minutes=max_eta_minutes + 15,
        )
    if min_rating is not None:
        _try(
            f"Lower minimum rating from {min_rating}",
            "min_rating",
            min_rating=None,
        )
    if cuisine is not None:
        _try(
            f"Try another cuisine instead of {cuisine} (diet & allergen rules stay strictly active)",
            "cuisine",
            cuisine=None,
        )
    if query is not None:
        _try(
            f"Broaden search beyond '{query}' (diet & allergen rules stay strictly active)",
            "query",
            query=None,
        )
    return suggestions


def _count_matching_restaurants(
    db: Session,
    user_id: str,
    *,
    query: str | None,
    cuisine: str | None,
    veg_only: bool,
    max_price: int | None,
    min_rating: float | None,
    max_eta_minutes: int | None,
    include_closed: bool,
    now_ist: datetime | None,
) -> int:
    _ensure_catalog(db)
    profile = _require_profile(db, user_id)
    q_lower = query.strip().lower() if query and query.strip() else None
    c_lower = cuisine.strip().lower() if cuisine and cuisine.strip() else None
    count = 0
    for r in catalog_cache.restaurants.values():
        if r.city != profile.city:
            continue
        if c_lower and c_lower not in r.cuisine.lower():
            continue
        if min_rating is not None and r.rating < min_rating:
            continue
        dishes = catalog_cache.dishes_by_restaurant.get(r.id, [])
        if q_lower and q_lower not in r.name.lower() and q_lower not in r.cuisine.lower():
            if not any(q_lower in d.name.lower() for d in dishes):
                continue
        summary = _restaurant_safe_summary(
            r, dishes, profile, now_ist=now_ist, max_price=max_price, veg_only=veg_only
        )
        if not include_closed and not summary["is_open"]:
            continue
        if max_eta_minutes is not None and summary["eta_minutes"] > max_eta_minutes:
            continue
        if summary["safe_dish_count"] == 0:
            continue
        count += 1
    return count


def get_menu(
    db: Session,
    user_id: str,
    restaurant_id: str,
    *,
    now_ist: datetime | None = None,
) -> dict[str, Any]:
    _ensure_catalog(db)
    profile = _require_profile(db, user_id)
    rest = catalog_cache.restaurants.get(restaurant_id)
    if rest is None:
        raise DomainError(
            "NOT_FOUND",
            f"Restaurant '{restaurant_id}' does not exist. Call search_restaurants to find real restaurants in {profile.city}.",
            status_code=404,
        )

    open_now, open_reason = is_open_now(
        is_open_flag=rest.is_open, open_hours=rest.open_hours, now_ist=now_ist
    )
    dishes = catalog_cache.dishes_by_restaurant.get(rest.id, [])
    menu_items: list[dict[str, Any]] = []
    for d in dishes:
        safe, code, reason = check_dish_safety(
            diet=profile.diet,
            user_allergens=profile.allergens or [],
            veg_type=d.veg_type,
            jain_friendly=d.jain_friendly,
            dish_allergens=d.allergens,
        )
        orderable = safe and open_now
        blocked_reason = reason if not safe else (open_reason if not open_now else None)
        blocked_code = code if not safe else ("RESTAURANT_CLOSED" if not open_now else None)
        eta = compute_eta_minutes(
            max_prep_minutes=d.prep_minutes,
            rest_lat=rest.lat,
            rest_lng=rest.lng,
            user_lat=profile.lat,
            user_lng=profile.lng,
        )
        menu_items.append(
            {
                "id": d.id,
                "restaurant_id": d.restaurant_id,
                "name": d.name,
                "veg_type": d.veg_type,
                "jain_friendly": d.jain_friendly,
                "spice_level": d.spice_level,
                "allergens": list(d.allergens),
                "price": d.price,
                "prep_minutes": d.prep_minutes,
                "eta_minutes": eta,
                "rating": d.rating,
                "orderable": orderable,
                "blocked_code": blocked_code,
                "blocked_reason": blocked_reason,
            }
        )

    return {
        "restaurant": {
            "id": rest.id,
            "name": rest.name,
            "city": rest.city,
            "cuisine": rest.cuisine,
            "rating": rest.rating,
            "open_hours": rest.open_hours,
            "is_open": open_now,
            "open_status": open_reason,
            "price_band": rest.price_band,
        },
        "dishes": menu_items,
    }


def build_budget_combo(
    db: Session,
    user_id: str,
    *,
    budget: int,
    cuisine: str | None = None,
    now_ist: datetime | None = None,
) -> dict[str, Any]:
    """X4: Build a diet- and allergen-safe single-restaurant meal combo within budget."""
    _ensure_catalog(db)
    profile = _require_profile(db, user_id)
    if budget < 90:
        raise DomainError(
            "VALIDATION_ERROR", "Budget must be at least Rs 90 to build a meal combo.", status_code=422
        )

    c_lower = cuisine.strip().lower() if cuisine and cuisine.strip() else None
    best_combo: dict[str, Any] | None = None

    for rest in catalog_cache.restaurants.values():
        if rest.city != profile.city:
            continue
        if c_lower and c_lower not in rest.cuisine.lower():
            continue
        open_now, _ = is_open_now(is_open_flag=rest.is_open, open_hours=rest.open_hours, now_ist=now_ist)
        if not open_now:
            continue
        safe_dishes = [
            d
            for d in catalog_cache.dishes_by_restaurant.get(rest.id, [])
            if check_dish_safety(
                diet=profile.diet,
                user_allergens=profile.allergens or [],
                veg_type=d.veg_type,
                jain_friendly=d.jain_friendly,
                dish_allergens=d.allergens,
            )[0]
            and d.price <= budget
        ]
        if not safe_dishes:
            continue

        # Sort by rating desc, then price asc; greedily pick up to 3 distinct items under budget.
        ranked = sorted(safe_dishes, key=lambda d: (-d.rating, d.price))
        picked: list[CachedDish] = []
        spent = 0
        for d in ranked:
            if len(picked) >= 3:
                break
            if spent + d.price <= budget:
                picked.append(d)
                spent += d.price

        # Also try a cheap top-up if room remains.
        if len(picked) < 3:
            picked_ids = {d.id for d in picked}
            cheaper = sorted(
                (d for d in safe_dishes if d.id not in picked_ids and spent + d.price <= budget),
                key=lambda d: (d.price, -d.rating),
            )
            for d in cheaper:
                if len(picked) >= 3:
                    break
                if spent + d.price <= budget:
                    picked.append(d)
                    spent += d.price

        if not picked:
            continue

        score = (len(picked), sum(d.rating for d in picked) / len(picked), rest.rating, spent)
        if best_combo is None or score > best_combo["_score"]:
            max_prep = max(d.prep_minutes for d in picked)
            eta = compute_eta_minutes(
                max_prep_minutes=max_prep,
                rest_lat=rest.lat,
                rest_lng=rest.lng,
                user_lat=profile.lat,
                user_lng=profile.lng,
            )
            best_combo = {
                "_score": score,
                "restaurant": {
                    "id": rest.id,
                    "name": rest.name,
                    "cuisine": rest.cuisine,
                    "rating": rest.rating,
                    "eta_minutes": eta,
                },
                "items": [
                    {
                        "dish_id": d.id,
                        "name": d.name,
                        "price": d.price,
                        "veg_type": d.veg_type,
                        "jain_friendly": d.jain_friendly,
                        "spice_level": d.spice_level,
                        "rating": d.rating,
                    }
                    for d in picked
                ],
                "total": spent,
                "budget": budget,
                "remaining": budget - spent,
                "diet_verified": profile.diet,
                "allergens_excluded": list(profile.allergens or []),
            }

    if best_combo is None:
        return {
            "found": False,
            "message": f"No safe open combo found in {profile.city} within Rs {budget}. Try raising the budget or removing the cuisine filter — diet and allergen rules were not relaxed.",
            "smart_relax": compute_smart_relax(
                db, user_id, cuisine=cuisine, max_price=budget, now_ist=now_ist
            ),
        }
    best_combo.pop("_score", None)
    best_combo["found"] = True
    return best_combo


# ---------------------------------------------------------------------------
# Cart
# ---------------------------------------------------------------------------


def _get_or_create_cart(db: Session, user_id: str, *, lock: bool = False) -> Cart:
    stmt = select(Cart).where(Cart.user_id == user_id)
    if lock:
        stmt = _for_update_if_postgres(stmt, db)
    cart = db.scalar(stmt)
    if cart is None:
        cart = Cart(id=str(uuid.uuid4()), user_id=user_id, restaurant_id=None, version=1)
        db.add(cart)
        db.flush()
    return cart


def add_to_cart(
    db: Session,
    user_id: str,
    *,
    dish_id: str,
    quantity: int = 1,
    replace_cart: bool = False,
    now_ist: datetime | None = None,
) -> dict[str, Any]:
    """Set a dish's exact quantity in the cart (idempotent; 0 removes)."""
    _ensure_catalog(db)
    profile = _require_profile(db, user_id)

    if quantity < 0 or quantity > MAX_ITEM_QTY:
        raise DomainError(
            "VALIDATION_ERROR",
            f"Quantity must be between 0 and {MAX_ITEM_QTY}.",
            status_code=422,
            details={"field": "quantity", "min": 0, "max": MAX_ITEM_QTY},
        )

    dish = catalog_cache.dishes.get(dish_id)
    if dish is None:
        raise DomainError(
            "NOT_FOUND",
            f"Dish '{dish_id}' does not exist. Call get_menu to see valid dish IDs.",
            status_code=404,
        )
    rest = catalog_cache.restaurants.get(dish.restaurant_id)
    if rest is None:
        raise DomainError("NOT_FOUND", "Restaurant for this dish was not found.", status_code=404)

    cart = _get_or_create_cart(db, user_id, lock=True)

    # Removal does not require open/safety checks.
    if quantity == 0:
        existing_item = db.scalar(
            select(CartItem).where(CartItem.cart_id == cart.id, CartItem.dish_id == dish_id)
        )
        if existing_item is not None:
            db.delete(existing_item)
            db.flush()
        remaining = db.scalars(select(CartItem).where(CartItem.cart_id == cart.id)).all()
        if not remaining:
            cart.restaurant_id = None
        cart.version += 1
        db.commit()
        return _build_cart_payload(db, cart, profile, now_ist=now_ist)

    open_now, open_reason = is_open_now(
        is_open_flag=rest.is_open, open_hours=rest.open_hours, now_ist=now_ist
    )
    if not open_now:
        raise DomainError(
            "RESTAURANT_CLOSED",
            f"Cannot add items from {rest.name}: {open_reason} Choose an open restaurant instead.",
            status_code=409,
        )

    safe, code, reason = check_dish_safety(
        diet=profile.diet,
        user_allergens=profile.allergens or [],
        veg_type=dish.veg_type,
        jain_friendly=dish.jain_friendly,
        dish_allergens=dish.allergens,
    )
    if not safe:
        raise DomainError(
            code or "DIET_BLOCKED",
            f"Cannot add '{dish.name}': {reason} Pick a safe alternative instead.",
            status_code=422,
            details={"dish_id": dish.id, "dish_name": dish.name},
        )

    if cart.restaurant_id is not None and cart.restaurant_id != rest.id:
        if not replace_cart:
            current_rest = catalog_cache.restaurants.get(cart.restaurant_id)
            cur_name = current_rest.name if current_rest else cart.restaurant_id
            raise DomainError(
                "DIFFERENT_RESTAURANT",
                (
                    f"Your cart has items from {cur_name}. "
                    f"Pass replace_cart=true to replace it with items from {rest.name}."
                ),
                status_code=409,
            )
        db.execute(delete(CartItem).where(CartItem.cart_id == cart.id))
        cart.restaurant_id = rest.id

    cart.restaurant_id = rest.id
    item = db.scalar(
        select(CartItem).where(CartItem.cart_id == cart.id, CartItem.dish_id == dish_id)
    )
    if item is None:
        db.add(CartItem(cart_id=cart.id, dish_id=dish_id, qty=int(quantity)))
    else:
        item.qty = int(quantity)
    cart.version += 1
    db.commit()
    return _build_cart_payload(db, cart, profile, now_ist=now_ist)


def clear_cart(db: Session, user_id: str) -> dict[str, Any]:
    _ensure_catalog(db)
    profile = _require_profile(db, user_id)
    cart = _get_or_create_cart(db, user_id, lock=True)
    db.execute(delete(CartItem).where(CartItem.cart_id == cart.id))
    cart.restaurant_id = None
    cart.version += 1
    db.commit()
    return _build_cart_payload(db, cart, profile)


def view_cart(db: Session, user_id: str, *, now_ist: datetime | None = None) -> dict[str, Any]:
    _ensure_catalog(db)
    profile = _require_profile(db, user_id)
    cart = _get_or_create_cart(db, user_id, lock=False)
    db.commit()
    return _build_cart_payload(db, cart, profile, now_ist=now_ist)


def _build_cart_payload(
    db: Session, cart: Cart, profile: Profile, *, now_ist: datetime | None = None
) -> dict[str, Any]:
    rows = db.scalars(select(CartItem).where(CartItem.cart_id == cart.id)).all()
    items: list[dict[str, Any]] = []
    total = 0
    max_prep = 0
    for row in sorted(rows, key=lambda r: r.dish_id):
        dish = catalog_cache.dishes.get(row.dish_id)
        if dish is None:
            continue
        line_total = dish.price * row.qty
        total += line_total
        max_prep = max(max_prep, dish.prep_minutes)
        items.append(
            {
                "dish_id": dish.id,
                "name": dish.name,
                "qty": row.qty,
                "unit_price": dish.price,
                "line_total": line_total,
                "veg_type": dish.veg_type,
                "jain_friendly": dish.jain_friendly,
                "spice_level": dish.spice_level,
                "allergens": list(dish.allergens),
                "prep_minutes": dish.prep_minutes,
            }
        )

    restaurant_info: dict[str, Any] | None = None
    eta_minutes: int | None = None
    if cart.restaurant_id and items:
        rest = catalog_cache.restaurants.get(cart.restaurant_id)
        if rest is not None:
            open_now, open_reason = is_open_now(
                is_open_flag=rest.is_open, open_hours=rest.open_hours, now_ist=now_ist
            )
            eta_minutes = compute_eta_minutes(
                max_prep_minutes=max_prep,
                rest_lat=rest.lat,
                rest_lng=rest.lng,
                user_lat=profile.lat,
                user_lng=profile.lng,
            )
            restaurant_info = {
                "id": rest.id,
                "name": rest.name,
                "city": rest.city,
                "cuisine": rest.cuisine,
                "rating": rest.rating,
                "open_hours": rest.open_hours,
                "is_open": open_now,
                "open_status": open_reason,
            }

    return {
        "restaurant": restaurant_info,
        "items": items,
        "item_count": sum(i["qty"] for i in items),
        "total": total,
        "eta_minutes": eta_minutes,
        "version": cart.version,
        "profile_budget": profile.budget,
        "over_profile_budget": total > profile.budget if items else False,
        "requires_high_value_confirmation": requires_high_value_confirmation(total),
    }


# ---------------------------------------------------------------------------
# Preview (Safety Receipt X1) & Place Order (Atomic, Idempotent)
# ---------------------------------------------------------------------------


def _evaluate_cart_checks(
    cart_payload: dict[str, Any],
    profile: Profile,
    *,
    max_total: int | None,
) -> tuple[list[dict[str, str]], list[DomainError]]:
    """Build plain-word Safety Receipt checks + collect any blocking errors."""
    checks: list[dict[str, str]] = []
    blockers: list[DomainError] = []

    rest = cart_payload["restaurant"]
    items = cart_payload["items"]
    total = int(cart_payload["total"])

    # 1. Restaurant open check
    if rest and rest["is_open"]:
        checks.append(
            {"key": "restaurant_open", "status": "pass", "label": "Kitchen Open", "detail": rest["open_status"]}
        )
    else:
        detail = rest["open_status"] if rest else "Restaurant unavailable."
        checks.append(
            {"key": "restaurant_open", "status": "fail", "label": "Kitchen Open", "detail": detail}
        )
        blockers.append(
            DomainError("RESTAURANT_CLOSED", f"Restaurant is closed: {detail}", status_code=409)
        )

    # 2. Allergen & Diet checks across every line item
    allergen_fails: list[str] = []
    diet_fails: list[str] = []
    for item in items:
        safe, code, reason = check_dish_safety(
            diet=profile.diet,
            user_allergens=profile.allergens or [],
            veg_type=item["veg_type"],
            jain_friendly=item["jain_friendly"],
            dish_allergens=item["allergens"],
        )
        if not safe:
            if code == "ALLERGEN_BLOCKED":
                allergen_fails.append(f"{item['name']} ({reason})")
            else:
                diet_fails.append(f"{item['name']} ({reason})")

    if allergen_fails:
        checks.append(
            {
                "key": "allergen",
                "status": "fail",
                "label": "Allergen Safety",
                "detail": "Blocked: " + "; ".join(allergen_fails),
            }
        )
        blockers.append(
            DomainError(
                "ALLERGEN_BLOCKED",
                "Cart contains blocked allergen(s): " + "; ".join(allergen_fails),
                status_code=422,
            )
        )
    else:
        excluded = ", ".join(profile.allergens or []) or "none listed"
        checks.append(
            {
                "key": "allergen",
                "status": "pass",
                "label": "Allergen Safety",
                "detail": f"All {len(items)} dish(es) clear of: {excluded}.",
            }
        )

    if diet_fails:
        checks.append(
            {
                "key": "diet",
                "status": "fail",
                "label": f"Diet ({profile.diet})",
                "detail": "Blocked: " + "; ".join(diet_fails),
            }
        )
        blockers.append(
            DomainError(
                "DIET_BLOCKED",
                "Cart violates your diet setting: " + "; ".join(diet_fails),
                status_code=422,
            )
        )
    else:
        checks.append(
            {
                "key": "diet",
                "status": "pass",
                "label": f"Diet ({profile.diet})",
                "detail": f"Every item matches {profile.diet} rules.",
            }
        )

    # 3. Budget check (explicit max_total is HARD; profile budget is WARN)
    if max_total is not None:
        if total > max_total:
            checks.append(
                {
                    "key": "budget",
                    "status": "fail",
                    "label": "Budget Limit",
                    "detail": f"Total Rs {total} exceeds explicit cap of Rs {max_total}.",
                }
            )
            blockers.append(
                DomainError(
                    "OVER_BUDGET",
                    f"Order total Rs {total} exceeds your hard limit of Rs {max_total}. Remove an item or pick a lower-priced dish.",
                    status_code=422,
                )
            )
        else:
            checks.append(
                {
                    "key": "budget",
                    "status": "pass",
                    "label": "Budget Limit",
                    "detail": f"Rs {total} is within your Rs {max_total} limit.",
                }
            )
    elif total > profile.budget:
        checks.append(
            {
                "key": "budget",
                "status": "warn",
                "label": "Profile Budget",
                "detail": f"Total Rs {total} is above your default Rs {profile.budget} budget (Rs {total - profile.budget} over).",
            }
        )
    else:
        checks.append(
            {
                "key": "budget",
                "status": "pass",
                "label": "Profile Budget",
                "detail": f"Rs {total} fits inside your Rs {profile.budget} budget.",
            }
        )

    # 4. ETA check
    eta = cart_payload["eta_minutes"]
    checks.append(
        {
            "key": "eta",
            "status": "pass",
            "label": "Delivery ETA",
            "detail": f"Estimated {eta} mins (prep + road travel to {profile.city}).",
        }
    )

    # 5. High-value check (strictly > Rs 2000)
    if requires_high_value_confirmation(total):
        checks.append(
            {
                "key": "high_value",
                "status": "warn",
                "label": "High-Value Guard",
                "detail": f"Total Rs {total} exceeds Rs {HIGH_VALUE_THRESHOLD_RUPEES}. Second explicit confirmation required.",
            }
        )
    else:
        checks.append(
            {
                "key": "high_value",
                "status": "pass",
                "label": "Value Check",
                "detail": f"Rs {total} is within single-confirm threshold (<= Rs {HIGH_VALUE_THRESHOLD_RUPEES}).",
            }
        )

    return checks, blockers


def preview_order(
    db: Session,
    user_id: str,
    *,
    max_total: int | None = None,
    now_ist: datetime | None = None,
) -> dict[str, Any]:
    _ensure_catalog(db)
    profile = _require_profile(db, user_id)
    cart = _get_or_create_cart(db, user_id, lock=False)
    payload = _build_cart_payload(db, cart, profile, now_ist=now_ist)

    if not payload["items"] or not payload["restaurant"]:
        raise DomainError(
            "CART_EMPTY",
            "Your cart is empty. Search for a restaurant and add a dish before previewing.",
            status_code=400,
        )

    checks, blockers = _evaluate_cart_checks(payload, profile, max_total=max_total)
    if blockers:
        raise blockers[0]

    cart_hash = compute_cart_hash(
        payload["restaurant"]["id"],
        [(i["dish_id"], i["qty"]) for i in payload["items"]],
    )
    cfm_id = generate_confirmation_id()
    expires_at = _utcnow() + timedelta(minutes=CONFIRMATION_TTL_MINUTES)
    high_value = requires_high_value_confirmation(payload["total"])

    cfm = Confirmation(
        id=cfm_id,
        user_id=user_id,
        restaurant_id=payload["restaurant"]["id"],
        cart_hash=cart_hash,
        total=int(payload["total"]),
        eta_minutes=int(payload["eta_minutes"]),
        high_value=high_value,
        max_total=int(max_total) if max_total is not None else None,
        expires_at=expires_at,
    )
    db.add(cfm)
    db.commit()

    return {
        "confirmation_id": cfm_id,
        "expires_at": expires_at.isoformat(),
        "restaurant": payload["restaurant"],
        "items": payload["items"],
        "total": payload["total"],
        "eta_minutes": payload["eta_minutes"],
        "delivery_address": profile.address,
        "checks": checks,
        "requires_high_value_confirmation": high_value,
    }


def place_order(
    db: Session,
    user_id: str,
    *,
    confirmation_id: str,
    confirm_high_value: bool = False,
    now_ist: datetime | None = None,
) -> dict[str, Any]:
    _ensure_catalog(db)
    profile = _require_profile(db, user_id)

    stmt = select(Confirmation).where(Confirmation.id == confirmation_id)
    stmt = _for_update_if_postgres(stmt, db)
    cfm = db.scalar(stmt)

    if cfm is None or cfm.user_id != user_id:
        raise DomainError(
            "CONFIRMATION_INVALID",
            "Confirmation ID is invalid. Call preview_order to get a fresh preview.",
            status_code=400,
        )

    # Idempotent retry: already used confirmation returns the SAME existing order (never duplicates).
    if cfm.used_at is not None:
        existing_order = db.scalar(
            select(Order).where(Order.confirmation_id == cfm.id, Order.user_id == user_id)
        )
        if existing_order is not None:
            return _serialize_order(existing_order, replayed=True)
        raise DomainError(
            "CONFIRMATION_INVALID",
            "This confirmation was already used. Call preview_order for a new order.",
            status_code=409,
        )

    exp = cfm.expires_at
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=UTC)
    if exp <= _utcnow():
        raise DomainError(
            "CONFIRMATION_EXPIRED",
            "Preview expired (valid for 5 minutes). Call preview_order again to refresh.",
            status_code=409,
        )

    cart = _get_or_create_cart(db, user_id, lock=True)
    cart_payload = _build_cart_payload(db, cart, profile, now_ist=now_ist)
    if not cart_payload["items"] or not cart_payload["restaurant"]:
        raise DomainError(
            "CART_EMPTY",
            "Your cart is empty. Add items and call preview_order before placing an order.",
            status_code=400,
        )

    current_hash = compute_cart_hash(
        cart_payload["restaurant"]["id"],
        [(i["dish_id"], i["qty"]) for i in cart_payload["items"]],
    )
    if current_hash != cfm.cart_hash:
        raise DomainError(
            "CONFIRMATION_INVALID",
            "Your cart changed after preview. Call preview_order again to verify the updated order.",
            status_code=409,
        )

    # Re-check EVERY safety/open/budget rule at placement time (trap B3).
    _checks, blockers = _evaluate_cart_checks(cart_payload, profile, max_total=cfm.max_total)
    if blockers:
        raise blockers[0]

    total = int(cart_payload["total"])
    if requires_high_value_confirmation(total) and not confirm_high_value:
        raise DomainError(
            "HIGH_VALUE_CONFIRMATION_REQUIRED",
            (
                f"Order total Rs {total} is above Rs {HIGH_VALUE_THRESHOLD_RUPEES}. "
                "Please confirm again with confirm_high_value=true to place this high-value order."
            ),
            status_code=409,
            details={"total": total, "threshold": HIGH_VALUE_THRESHOLD_RUPEES},
        )

    now = _utcnow()
    order = Order(
        id=str(uuid.uuid4()),
        user_id=user_id,
        restaurant_id=cart_payload["restaurant"]["id"],
        restaurant_name=cart_payload["restaurant"]["name"],
        status="PLACED",
        total=total,
        items=cart_payload["items"],
        confirmation_id=cfm.id,
        eta_minutes=int(cart_payload["eta_minutes"]),
        delivery_address=profile.address,
        placed_at=now,
    )
    cfm.used_at = now
    db.add(order)
    db.flush()
    db.add(OrderEvent(order_id=order.id, status="PLACED", at=now))

    # Clear cart inside the same atomic transaction.
    db.execute(delete(CartItem).where(CartItem.cart_id == cart.id))
    cart.restaurant_id = None
    cart.version += 1

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        existing_order = db.scalar(
            select(Order).where(Order.confirmation_id == cfm.id, Order.user_id == user_id)
        )
        if existing_order is not None:
            return _serialize_order(existing_order, replayed=True)
        raise DomainError("CONFIRMATION_INVALID", "Concurrent placement conflict. Try again.", status_code=409)

    return _serialize_order(order, replayed=False)


# ---------------------------------------------------------------------------
# Orders: Track, Cancel, List, "Your usual?" (G2)
# ---------------------------------------------------------------------------


def track_order(
    db: Session,
    user_id: str,
    order_id: str,
    *,
    now_utc: datetime | None = None,
) -> dict[str, Any]:
    order = db.scalar(select(Order).where(Order.id == order_id, Order.user_id == user_id))
    if order is None:
        raise DomainError("NOT_FOUND", f"Order '{order_id}' not found.", status_code=404)
    return _serialize_order(order, now_utc=now_utc)


def cancel_order(
    db: Session,
    user_id: str,
    order_id: str,
    *,
    now_utc: datetime | None = None,
) -> dict[str, Any]:
    stmt = select(Order).where(Order.id == order_id, Order.user_id == user_id)
    stmt = _for_update_if_postgres(stmt, db)
    order = db.scalar(stmt)
    if order is None:
        raise DomainError("NOT_FOUND", f"Order '{order_id}' not found.", status_code=404)

    current_status, _events = derive_order_status(
        placed_at=order.placed_at, stored_status=order.status, now_utc=now_utc
    )
    if current_status == "CANCELLED":
        return _serialize_order(order, now_utc=now_utc)
    if current_status not in {"PLACED", "ACCEPTED"}:
        raise DomainError(
            "NOT_CANCELLABLE",
            f"Order cannot be cancelled while in status '{current_status}'. Cancellation is only allowed in PLACED or ACCEPTED.",
            status_code=409,
        )

    now = now_utc or _utcnow()
    order.status = "CANCELLED"
    order.cancelled_at = now
    db.add(OrderEvent(order_id=order.id, status="CANCELLED", at=now))
    db.commit()
    return _serialize_order(order, now_utc=now)


def list_orders(db: Session, user_id: str, *, limit: int = 20) -> list[dict[str, Any]]:
    rows = db.scalars(
        select(Order)
        .where(Order.user_id == user_id)
        .order_by(Order.placed_at.desc())
        .limit(min(limit, 50))
    ).all()
    return [_serialize_order(o) for o in rows]


def get_usual_suggestions(db: Session, user_id: str) -> dict[str, Any]:
    """G2: 'Your usual?' computed strictly from the user's past orders."""
    _ensure_catalog(db)
    profile = _require_profile(db, user_id)
    orders = db.scalars(
        select(Order)
        .where(Order.user_id == user_id, Order.status != "CANCELLED")
        .order_by(Order.placed_at.desc())
        .limit(25)
    ).all()
    if not orders:
        return {"has_history": False, "suggestions": [], "last_order": None}

    counts: dict[str, dict[str, Any]] = {}
    for o in orders:
        for item in o.items:
            did = item["dish_id"]
            dish = catalog_cache.dishes.get(did)
            if dish is None:
                continue
            safe, _c, _r = check_dish_safety(
                diet=profile.diet,
                user_allergens=profile.allergens or [],
                veg_type=dish.veg_type,
                jain_friendly=dish.jain_friendly,
                dish_allergens=dish.allergens,
            )
            if not safe:
                continue
            entry = counts.setdefault(
                did,
                {
                    "dish_id": did,
                    "name": dish.name,
                    "restaurant_id": dish.restaurant_id,
                    "restaurant_name": o.restaurant_name,
                    "price": dish.price,
                    "times_ordered": 0,
                },
            )
            entry["times_ordered"] += int(item["qty"])

    ranked = sorted(counts.values(), key=lambda x: -x["times_ordered"])[:5]
    return {
        "has_history": True,
        "last_order": _serialize_order(orders[0]),
        "suggestions": ranked,
    }


def _serialize_order(
    order: Order, *, now_utc: datetime | None = None, replayed: bool = False
) -> dict[str, Any]:
    if order.status == "CANCELLED":
        placed_at_str = _to_ist_iso(order.placed_at)
        cancelled_str = _to_ist_iso(order.cancelled_at) if order.cancelled_at else placed_at_str
        status = "CANCELLED"
        events = [
            {"status": "PLACED", "at": placed_at_str},
            {"status": "CANCELLED", "at": cancelled_str},
        ]
    else:
        status, events = derive_order_status(
            placed_at=order.placed_at, stored_status=order.status, now_utc=now_utc
        )

    out = {
        "order_id": order.id,
        "restaurant_id": order.restaurant_id,
        "restaurant_name": order.restaurant_name,
        "status": status,
        "total": order.total,
        "items": order.items,
        "eta_minutes": order.eta_minutes,
        "delivery_address": order.delivery_address,
        "placed_at": _to_ist_iso(order.placed_at),
        "events": events,
    }
    if replayed:
        out["replayed"] = True
    return out


def _to_ist_iso(dt: datetime) -> str:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC).astimezone(IST).isoformat()
    return dt.astimezone(IST).isoformat()
