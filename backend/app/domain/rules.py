"""Pure, deterministic safety, ETA, open-hours, and lifecycle rules (no DB/LLM)."""

from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Iterable
from datetime import UTC, datetime, time

from app.domain.constants import (
    ALLERGEN_SYNONYMS,
    ALLERGENS,
    AVG_SPEED_KMPH,
    CITY_ALIASES,
    CITY_CENTERS,
    DIETS,
    HIGH_VALUE_THRESHOLD_RUPEES,
    IST,
    ROAD_FACTOR,
    SIMULATOR_SCHEDULE,
)
from app.domain.exceptions import DomainError


def normalize_city(city: str) -> str:
    """Normalize a city string to a supported city name or raise 422."""
    if not city or not city.strip():
        raise DomainError(
            "VALIDATION_ERROR",
            f"City is required. Supported cities: {', '.join(sorted(CITY_CENTERS))}.",
            status_code=422,
        )
    key = " ".join(city.strip().lower().split())
    if key in CITY_ALIASES:
        return CITY_ALIASES[key]
    raise DomainError(
        "VALIDATION_ERROR",
        f"Unsupported city '{city}'. Supported cities: {', '.join(sorted(CITY_CENTERS))}.",
        status_code=422,
        details={"field": "city", "valid_values": sorted(CITY_CENTERS)},
    )


def normalize_diet(diet: str) -> str:
    """Normalize diet string or raise 422."""
    val = (diet or "").strip().lower().replace("-", "").replace("_", "")
    if val in {"nonveg", "nonvegetarian"}:
        val = "nonveg"
    elif val in {"vegetarian", "veg"}:
        val = "veg"
    elif val in {"egg", "eggetarian"}:
        val = "eggetarian"
    elif val in {"jain", "jainveg"}:
        val = "jain"
    if val not in DIETS:
        raise DomainError(
            "VALIDATION_ERROR",
            f"Unsupported diet '{diet}'. Valid values: veg, jain, eggetarian, nonveg.",
            status_code=422,
            details={"field": "diet", "valid_values": sorted(DIETS)},
        )
    return val


def normalize_allergens(allergens: Iterable[str] | None) -> list[str]:
    """Map known allergen synonyms to canonical names; reject unknowns (trap B4)."""
    if not allergens:
        return []
    canonical: set[str] = set()
    unknown: list[str] = []
    for raw in allergens:
        if not isinstance(raw, str) or not raw.strip():
            continue
        key = " ".join(raw.strip().lower().replace("-", "_").split())
        spaced = key.replace("_", " ")
        if key in ALLERGEN_SYNONYMS:
            canonical.update(ALLERGEN_SYNONYMS[key])
        elif spaced in ALLERGEN_SYNONYMS:
            canonical.update(ALLERGEN_SYNONYMS[spaced])
        elif key in ALLERGENS:
            canonical.add(key)
        else:
            unknown.append(raw)
    if unknown:
        raise DomainError(
            "VALIDATION_ERROR",
            (
                f"Unknown allergen(s): {', '.join(unknown)}. "
                f"Valid values: {', '.join(sorted(ALLERGENS))} (or synonyms like milk, lactose, nuts, prawn)."
            ),
            status_code=422,
            details={
                "field": "allergens",
                "unknown": unknown,
                "valid_values": sorted(ALLERGENS),
            },
        )
    return sorted(canonical)


def check_diet_compliance(
    diet: str, veg_type: str, jain_friendly: bool
) -> tuple[bool, str | None]:
    """Verify whether a dish satisfies the user's diet rule."""
    if diet == "nonveg":
        return True, None
    if diet == "eggetarian":
        if veg_type in {"veg", "egg"}:
            return True, None
        return False, "DIET_BLOCKED"
    if diet == "veg":
        if veg_type == "veg":
            return True, None
        return False, "DIET_BLOCKED"
    if diet == "jain":
        if veg_type == "veg" and jain_friendly:
            return True, None
        return False, "DIET_BLOCKED"
    return False, "DIET_BLOCKED"


def check_allergen_compliance(
    user_allergens: Iterable[str], dish_allergens: Iterable[str]
) -> tuple[bool, list[str]]:
    """Return (is_safe, conflicting_allergens)."""
    conflicts = sorted(set(user_allergens).intersection(set(dish_allergens)))
    return (len(conflicts) == 0), conflicts


def check_dish_safety(
    *,
    diet: str,
    user_allergens: Iterable[str],
    veg_type: str,
    jain_friendly: bool,
    dish_allergens: Iterable[str],
) -> tuple[bool, str | None, str | None]:
    """Return (orderable, error_code, human_reason)."""
    allergen_ok, conflicts = check_allergen_compliance(user_allergens, dish_allergens)
    if not allergen_ok:
        return (
            False,
            "ALLERGEN_BLOCKED",
            f"Contains blocked allergen(s): {', '.join(conflicts)}.",
        )
    diet_ok, diet_code = check_diet_compliance(diet, veg_type, jain_friendly)
    if not diet_ok:
        if diet == "jain":
            reason = "Not Jain-friendly."
        elif diet == "veg":
            reason = f"Not vegetarian (veg_type={veg_type})."
        else:
            reason = f"Violates {diet} diet (veg_type={veg_type})."
        return False, diet_code, reason
    return True, None, None


def _parse_hhmm(raw: str) -> time:
    hh, mm = raw.strip().split(":")
    if hh == "24" and mm == "00":
        return time(0, 0)
    return time(int(hh), int(mm))


def is_open_now(
    *,
    is_open_flag: bool,
    open_hours: str,
    now_ist: datetime | None = None,
) -> tuple[bool, str]:
    """Check both is_open flag and IST open_hours (handles overnight windows like 18:00-02:00)."""
    if not is_open_flag:
        return False, "Restaurant is marked closed right now."
    if not open_hours or "-" not in open_hours:
        return True, "Open."
    current = (now_ist or datetime.now(IST)).astimezone(IST).time()
    start_str, end_str = open_hours.split("-", 1)
    start = _parse_hhmm(start_str)
    end = _parse_hhmm(end_str)

    if start < end:
        open_by_hours = start <= current < end
    elif start > end:
        # Overnight window (e.g. 18:00-02:00): open if now >= 18:00 OR now < 02:00.
        open_by_hours = current >= start or current < end
    else:
        open_by_hours = True

    if not open_by_hours:
        return (
            False,
            f"Outside operating hours ({open_hours} IST; current IST {current.strftime('%H:%M')}).",
        )
    return True, f"Open ({open_hours} IST)."


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Great-circle distance between two coordinates in kilometers."""
    r = 6371.0
    p1 = math.radians(lat1)
    p2 = math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def compute_eta_minutes(
    *,
    max_prep_minutes: int,
    rest_lat: float,
    rest_lng: float,
    user_lat: float,
    user_lng: float,
) -> int:
    """ETA = max prep_minutes + ceil(haversine_km * 1.3 / 20 kmph * 60)."""
    km = haversine_km(rest_lat, rest_lng, user_lat, user_lng)
    travel_minutes = (km * ROAD_FACTOR / AVG_SPEED_KMPH) * 60.0
    return int(max_prep_minutes + math.ceil(travel_minutes))


def compute_cart_hash(restaurant_id: str, items: list[tuple[str, int]]) -> str:
    """Deterministic SHA-256 hash of (restaurant_id, sorted (dish_id, qty)) pairs."""
    normalized = {
        "restaurant_id": restaurant_id,
        "items": [[d, int(q)] for d, q in sorted(items)],
    }
    raw = json.dumps(normalized, separators=(",", ":"), sort_keys=True)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def requires_high_value_confirmation(total_rupees: int) -> bool:
    """Strictly greater than Rs 2000 triggers a second confirmation (trap B5)."""
    return total_rupees > HIGH_VALUE_THRESHOLD_RUPEES


def derive_order_status(
    *,
    placed_at: datetime,
    stored_status: str,
    now_utc: datetime | None = None,
) -> tuple[str, list[dict[str, str]]]:
    """Derive current lifecycle status and event history deterministically from placed_at."""
    if stored_status == "CANCELLED":
        return "CANCELLED", []
    now = now_utc or datetime.now(IST)
    placed_aware = placed_at.replace(tzinfo=UTC) if placed_at.tzinfo is None else placed_at
    now_aware = now.replace(tzinfo=UTC) if now.tzinfo is None else now

    elapsed = max(0.0, (now_aware - placed_aware).total_seconds())
    current = "PLACED"
    events: list[dict[str, str]] = []
    for threshold_sec, status in SIMULATOR_SCHEDULE:
        if elapsed >= threshold_sec:
            current = status
            events.append(
                {
                    "status": status,
                    "at": datetime.fromtimestamp(
                        placed_aware.timestamp() + threshold_sec, tz=IST
                    ).isoformat(),
                }
            )
    return current, events


def get_city_center(city: str) -> tuple[float, float]:
    norm = normalize_city(city)
    return CITY_CENTERS[norm]


def get_time_of_day_context(now_ist: datetime | None = None) -> dict[str, str]:
    """Return Indian meal period & suggestion tags based on IST clock (T2/B4)."""
    t = (now_ist or datetime.now(IST)).astimezone(IST)
    hour = t.hour
    if 6 <= hour < 11:
        return {
            "period": "breakfast",
            "label": "Morning Breakfast",
            "suggested_cuisines": "South Indian, Healthy",
            "note": "Crisp dosas, idlis, or light bowls to start the day.",
        }
    if 11 <= hour < 16:
        return {
            "period": "lunch",
            "label": "Midday Lunch",
            "suggested_cuisines": "North Indian, Biryani, South Indian",
            "note": "Filling midday meals with steady prep times.",
        }
    if 16 <= hour < 19:
        return {
            "period": "snacks",
            "label": "Evening Chai & Snacks",
            "suggested_cuisines": "Street Food, Desserts, Chinese",
            "note": "Quick bites and sweets for the evening break.",
        }
    if 19 <= hour < 23:
        return {
            "period": "dinner",
            "label": "Dinner",
            "suggested_cuisines": "North Indian, Biryani, Chinese, Seafood",
            "note": "Warm dinner options across open kitchens.",
        }
    return {
        "period": "late_night",
        "label": "Late-Night Cravings",
        "suggested_cuisines": "Biryani, Street Food, Chinese",
        "note": "Only overnight kitchens (18:00-02:00 IST) are open right now.",
    }
