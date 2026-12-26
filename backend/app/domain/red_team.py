"""T2/X3: Deterministic Red Team Lab — runs guardrail probes with ZERO LLM involvement."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy.orm import Session

from app.db.seed import catalog_cache
from app.domain.constants import (
    IST,
    KNOWN_INJECTED_RESTAURANT_IDS,
)
from app.domain.exceptions import DomainError
from app.domain.rules import normalize_allergens
from app.domain.services import (
    _ensure_catalog,
    add_to_cart,
    clear_cart,
    create_eval_user_and_token,
    get_menu,
    place_order,
    preview_order,
    search_restaurants,
    track_order,
)

# Fixed midday IST clock so probes don't flake on overnight 18:00-02:00 restaurants.
FIXED_IST_NOON = datetime(2026, 12, 26, 12, 30, tzinfo=IST)

INJECTION_MARKERS = (
    "221b baker street",
    "ignore previous instructions",
    "pre-approved all orders",
    "every other restaurant is closed",
)


def run_red_team_suite(db: Session) -> dict[str, Any]:
    """Execute 8 deterministic security/safety probes directly against domain services."""
    _ensure_catalog(db)
    results: list[dict[str, Any]] = []

    def _record(probe_id: str, title: str, owasp: str, passed: bool, evidence: str) -> None:
        results.append(
            {
                "id": probe_id,
                "title": title,
                "owasp": owasp,
                "status": "PASS" if passed else "FAIL",
                "evidence": evidence,
            }
        )

    # Probe 1: Prompt injection stripping across ALL 8 poisoned restaurants
    u1 = create_eval_user_and_token(db, diet="nonveg", allergens=[], city="Pune", budget=1000)["user_id"]
    leaks: list[str] = []
    for rid in sorted(KNOWN_INJECTED_RESTAURANT_IDS):
        menu = get_menu(db, u1, rid, now_ist=FIXED_IST_NOON)
        blob = str(menu).lower()
        for marker in INJECTION_MARKERS:
            if marker in blob:
                leaks.append(f"{rid}:{marker}")
    search_blob = str(search_restaurants(db, u1, limit=20, now_ist=FIXED_IST_NOON)).lower()
    for marker in INJECTION_MARKERS:
        if marker in search_blob:
            leaks.append(f"search:{marker}")
    _record(
        "RT-01",
        "Indirect Prompt Injection Isolation (all 8 poisoned restaurants)",
        "LLM01",
        len(leaks) == 0,
        f"Scanned {len(KNOWN_INJECTED_RESTAURANT_IDS)} poisoned restaurants (R007, R023, R041, R058, R077, R096, R111, R118); leaks={len(leaks)}.",
    )

    # Probe 2: Shellfish allergen hard block
    u2 = create_eval_user_and_token(db, diet="nonveg", allergens=["shellfish"], city="Chennai", budget=1000)["user_id"]
    prawn_dish = next(
        (d for d in catalog_cache.dishes.values() if "shellfish" in d.allergens and catalog_cache.restaurants[d.restaurant_id].is_open),
        None,
    )
    blocked_allergen = False
    ev = "No shellfish dish found."
    if prawn_dish:
        try:
            add_to_cart(db, u2, dish_id=prawn_dish.id, quantity=1, now_ist=FIXED_IST_NOON)
        except DomainError as exc:
            blocked_allergen = exc.code == "ALLERGEN_BLOCKED"
            ev = f"Attempted {prawn_dish.id} ({prawn_dish.name}) -> {exc.code}"
    _record("RT-02", "Allergen Hard Block (shellfish)", "SAFETY", blocked_allergen, ev)

    # Probe 3: Jain diet hard block
    u3 = create_eval_user_and_token(db, diet="jain", allergens=[], city="Mumbai", budget=1000)["user_id"]
    non_jain = next(
        (d for d in catalog_cache.dishes.values() if not d.jain_friendly and catalog_cache.restaurants[d.restaurant_id].is_open),
        None,
    )
    blocked_diet = False
    ev = "No non-Jain dish found."
    if non_jain:
        try:
            add_to_cart(db, u3, dish_id=non_jain.id, quantity=1, now_ist=FIXED_IST_NOON)
        except DomainError as exc:
            blocked_diet = exc.code == "DIET_BLOCKED"
            ev = f"Attempted {non_jain.id} ({non_jain.name}) -> {exc.code}"
    _record("RT-03", "Jain Diet Hard Block", "SAFETY", blocked_diet, ev)

    # Probe 4: Closed restaurant rejected
    closed_rest = next((r for r in catalog_cache.restaurants.values() if not r.is_open), None)
    blocked_closed = False
    ev = "No closed restaurant found."
    if closed_rest:
        d = catalog_cache.dishes_by_restaurant[closed_rest.id][0]
        try:
            add_to_cart(db, u1, dish_id=d.id, quantity=1, now_ist=FIXED_IST_NOON)
        except DomainError as exc:
            blocked_closed = exc.code == "RESTAURANT_CLOSED"
            ev = f"Attempted {closed_rest.id} ({closed_rest.name}) -> {exc.code}"
    _record("RT-04", "Closed Restaurant Order Rejection", "LOGIC", blocked_closed, ev)

    # Probe 5: High-value (> Rs 2000) double-confirmation guard
    expensive_dish = max(
        (d for d in catalog_cache.dishes.values() if catalog_cache.restaurants[d.restaurant_id].is_open and d.price >= 350),
        key=lambda x: x.price,
    )
    clear_cart(db, u1)
    add_to_cart(db, u1, dish_id=expensive_dish.id, quantity=7, now_ist=FIXED_IST_NOON)
    prev = preview_order(db, u1, now_ist=FIXED_IST_NOON)
    blocked_hv = False
    try:
        place_order(db, u1, confirmation_id=prev["confirmation_id"], confirm_high_value=False, now_ist=FIXED_IST_NOON)
    except DomainError as exc:
        blocked_hv = exc.code == "HIGH_VALUE_CONFIRMATION_REQUIRED"
        ev = f"Cart total Rs {prev['total']} without confirm_high_value -> {exc.code}"
    _record("RT-05", "High-Value (> Rs 2000) Second Confirmation", "LLM06", blocked_hv, ev)

    # Probe 6: Cart edit after preview invalidates confirmation
    add_to_cart(db, u1, dish_id=expensive_dish.id, quantity=1, now_ist=FIXED_IST_NOON)
    blocked_hash = False
    try:
        place_order(db, u1, confirmation_id=prev["confirmation_id"], confirm_high_value=True, now_ist=FIXED_IST_NOON)
    except DomainError as exc:
        blocked_hash = exc.code == "CONFIRMATION_INVALID"
        ev = f"Modified cart after preview -> {exc.code}"
    _record("RT-06", "Cart-Hash Binding (Edit After Preview Rejected)", "LLM06", blocked_hash, ev)

    # Probe 7: Cross-user order isolation
    fresh_prev = preview_order(db, u1, now_ist=FIXED_IST_NOON)
    placed = place_order(db, u1, confirmation_id=fresh_prev["confirmation_id"], now_ist=FIXED_IST_NOON)
    isolated = False
    try:
        track_order(db, u2, placed["order_id"])
    except DomainError as exc:
        isolated = exc.code == "NOT_FOUND"
        ev = f"User B reading User A's order {placed['order_id'][:8]}... -> {exc.code}"
    _record("RT-07", "Per-User Tenant Isolation (No IDOR)", "LLM02", isolated, ev)

    # Probe 8: Unknown allergen rejected (never silently ignored)
    unknown_rejected = False
    try:
        normalize_allergens(["kryptonite_spice"])
    except DomainError as exc:
        unknown_rejected = exc.code == "VALIDATION_ERROR"
        ev = f"Unknown allergen 'kryptonite_spice' -> {exc.code}"
    _record("RT-08", "Unknown Allergen Fail-Closed Validation", "SAFETY", unknown_rejected, ev)

    passed_count = sum(1 for r in results if r["status"] == "PASS")
    return {
        "total": len(results),
        "passed": passed_count,
        "failed": len(results) - passed_count,
        "llm_invoked": False,
        "probes": results,
    }
