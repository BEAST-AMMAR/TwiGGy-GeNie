"""Unit tests for pure domain rules (no DB, no LLM)."""

from datetime import datetime, timedelta

import pytest

from app.domain.constants import IST
from app.domain.exceptions import DomainError
from app.domain.rules import (
    check_dish_safety,
    compute_cart_hash,
    compute_eta_minutes,
    derive_order_status,
    is_open_now,
    normalize_allergens,
    normalize_city,
    normalize_diet,
    requires_high_value_confirmation,
)


@pytest.mark.parametrize(
    "diet,veg_type,jain_friendly,expected_ok",
    [
        ("veg", "veg", False, True),
        ("veg", "veg", True, True),
        ("veg", "egg", False, False),
        ("veg", "nonveg", False, False),
        ("jain", "veg", True, True),
        ("jain", "veg", False, False),
        ("jain", "egg", False, False),
        ("jain", "nonveg", False, False),
        ("eggetarian", "veg", False, True),
        ("eggetarian", "egg", False, True),
        ("eggetarian", "nonveg", False, False),
        ("nonveg", "veg", False, True),
        ("nonveg", "egg", False, True),
        ("nonveg", "nonveg", False, True),
    ],
)
def test_diet_matrix(diet: str, veg_type: str, jain_friendly: bool, expected_ok: bool) -> None:
    ok, code, _ = check_dish_safety(
        diet=diet,
        user_allergens=[],
        veg_type=veg_type,
        jain_friendly=jain_friendly,
        dish_allergens=[],
    )
    assert ok is expected_ok
    assert (code is None) is expected_ok


def test_allergen_synonyms_and_unknown_rejection() -> None:
    assert normalize_allergens(["lactose", "nuts", "prawn"]) == [
        "dairy",
        "peanut",
        "shellfish",
        "tree_nut",
    ]
    with pytest.raises(DomainError) as exc:
        normalize_allergens(["mystery_dust"])
    assert exc.value.code == "VALIDATION_ERROR"
    assert exc.value.status_code == 422


def test_city_normalization() -> None:
    assert normalize_city("bangalore") == "Bengaluru"
    assert normalize_city("HYD") == "Hyderabad"
    with pytest.raises(DomainError) as exc:
        normalize_city("Atlantis")
    assert exc.value.status_code == 422


def test_diet_normalization() -> None:
    assert normalize_diet("vegetarian") == "veg"
    assert normalize_diet("non-veg") == "nonveg"
    with pytest.raises(DomainError):
        normalize_diet("keto")


def test_open_hours_overnight_and_closed_flag() -> None:
    # Closed flag overrides open hours
    ok, _ = is_open_now(
        is_open_flag=False,
        open_hours="10:00-23:00",
        now_ist=datetime(2026, 12, 26, 13, 0, tzinfo=IST),
    )
    assert not ok

    # Overnight 18:00-02:00 IST
    assert is_open_now(
        is_open_flag=True,
        open_hours="18:00-02:00",
        now_ist=datetime(2026, 12, 26, 23, 30, tzinfo=IST),
    )[0]
    assert is_open_now(
        is_open_flag=True,
        open_hours="18:00-02:00",
        now_ist=datetime(2026, 12, 27, 1, 15, tzinfo=IST),
    )[0]
    assert not is_open_now(
        is_open_flag=True,
        open_hours="18:00-02:00",
        now_ist=datetime(2026, 12, 26, 12, 0, tzinfo=IST),
    )[0]


def test_eta_and_high_value_boundary() -> None:
    eta = compute_eta_minutes(
        max_prep_minutes=15,
        rest_lat=12.96801,
        rest_lng=77.58710,
        user_lat=12.96801,
        user_lng=77.58710,
    )
    assert eta == 15

    eta_far = compute_eta_minutes(
        max_prep_minutes=15,
        rest_lat=13.04221,
        rest_lng=77.61355,
        user_lat=12.96801,
        user_lng=77.58710,
    )
    assert eta_far > 25

    # Boundary trap B5: strictly > 2000
    assert not requires_high_value_confirmation(2000)
    assert requires_high_value_confirmation(2001)


def test_cart_hash_order_independent() -> None:
    h1 = compute_cart_hash("R001", [("D0002", 1), ("D0001", 3)])
    h2 = compute_cart_hash("R001", [("D0001", 3), ("D0002", 1)])
    h3 = compute_cart_hash("R001", [("D0001", 2), ("D0002", 1)])
    assert h1 == h2
    assert h1 != h3


def test_order_simulator_lifecycle() -> None:
    placed = datetime(2026, 12, 26, 12, 0, 0, tzinfo=IST)
    assert derive_order_status(placed_at=placed, stored_status="PLACED", now_utc=placed)[0] == "PLACED"
    assert derive_order_status(placed_at=placed, stored_status="PLACED", now_utc=placed + timedelta(seconds=20))[0] == "ACCEPTED"
    assert derive_order_status(placed_at=placed, stored_status="PLACED", now_utc=placed + timedelta(seconds=60))[0] == "PREPARING"
    assert derive_order_status(placed_at=placed, stored_status="PLACED", now_utc=placed + timedelta(seconds=130))[0] == "OUT_FOR_DELIVERY"
    assert derive_order_status(placed_at=placed, stored_status="PLACED", now_utc=placed + timedelta(seconds=300))[0] == "DELIVERED"
