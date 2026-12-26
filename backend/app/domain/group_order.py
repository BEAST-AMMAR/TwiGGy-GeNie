"""T2/B3: Group ordering room where every member's diet and allergens are enforced."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import GroupOrder, GroupOrderMember, Profile
from app.db.seed import catalog_cache
from app.domain.exceptions import DomainError
from app.domain.rules import (
    check_dish_safety,
    compute_eta_minutes,
    is_open_now,
    normalize_allergens,
    normalize_diet,
)
from app.domain.security import generate_share_code
from app.domain.services import _ensure_catalog, _require_profile


def create_group_order(
    db: Session,
    host_user_id: str,
    *,
    restaurant_id: str | None = None,
) -> dict[str, Any]:
    _ensure_catalog(db)
    profile = _require_profile(db, host_user_id)
    if restaurant_id and restaurant_id not in catalog_cache.restaurants:
        raise DomainError("NOT_FOUND", f"Restaurant '{restaurant_id}' does not exist.", status_code=404)

    group = GroupOrder(
        id=str(uuid.uuid4()),
        share_code=generate_share_code(),
        host_user_id=host_user_id,
        restaurant_id=restaurant_id,
        city=profile.city,
        status="OPEN",
    )
    host_member = GroupOrderMember(
        group_id=group.id,
        user_id=host_user_id,
        name="Host",
        diet=profile.diet,
        allergens=list(profile.allergens or []),
        items=[],
    )
    db.add(group)
    db.flush()
    db.add(host_member)
    db.commit()
    return get_group_order(db, group.share_code)


def join_group_order(
    db: Session,
    share_code: str,
    *,
    name: str,
    diet: str,
    allergens: list[str] | None = None,
    user_id: str | None = None,
) -> dict[str, Any]:
    group = _require_group(db, share_code)
    if group.status != "OPEN":
        raise DomainError("GROUP_CLOSED", "This group order is no longer accepting members.", status_code=409)
    clean_name = name.strip()
    if not clean_name:
        raise DomainError("VALIDATION_ERROR", "Member name is required.", status_code=422)
    norm_diet = normalize_diet(diet)
    norm_allergens = normalize_allergens(allergens)
    member = GroupOrderMember(
        group_id=group.id,
        user_id=user_id,
        name=clean_name[:80],
        diet=norm_diet,
        allergens=norm_allergens,
        items=[],
    )
    db.add(member)
    db.commit()
    return get_group_order(db, share_code)


def add_group_item(
    db: Session,
    share_code: str,
    *,
    member_id: int,
    dish_id: str,
    quantity: int = 1,
    now_ist: datetime | None = None,
) -> dict[str, Any]:
    """Add an item for a specific member, checking their personal diet & allergens."""
    _ensure_catalog(db)
    group = _require_group(db, share_code)
    if group.status != "OPEN":
        raise DomainError("GROUP_CLOSED", "This group order is closed.", status_code=409)
    if quantity < 0 or quantity > 10:
        raise DomainError("VALIDATION_ERROR", "Quantity must be between 0 and 10.", status_code=422)

    member = db.scalar(
        select(GroupOrderMember).where(
            GroupOrderMember.id == member_id, GroupOrderMember.group_id == group.id
        )
    )
    if member is None:
        raise DomainError("NOT_FOUND", "Group member not found.", status_code=404)

    dish = catalog_cache.dishes.get(dish_id)
    if dish is None:
        raise DomainError("NOT_FOUND", f"Dish '{dish_id}' does not exist.", status_code=404)
    rest = catalog_cache.restaurants.get(dish.restaurant_id)
    if rest is None:
        raise DomainError("NOT_FOUND", "Restaurant not found.", status_code=404)

    if quantity > 0:
        open_now, open_reason = is_open_now(
            is_open_flag=rest.is_open, open_hours=rest.open_hours, now_ist=now_ist
        )
        if not open_now:
            raise DomainError("RESTAURANT_CLOSED", f"{rest.name} is closed: {open_reason}", status_code=409)
        if group.restaurant_id and group.restaurant_id != rest.id:
            raise DomainError(
                "DIFFERENT_RESTAURANT",
                f"Group order is locked to {group.restaurant_id}. All members must pick from the same kitchen.",
                status_code=409,
            )
        safe, code, reason = check_dish_safety(
            diet=member.diet,
            user_allergens=member.allergens or [],
            veg_type=dish.veg_type,
            jain_friendly=dish.jain_friendly,
            dish_allergens=dish.allergens,
        )
        if not safe:
            raise DomainError(
                code or "DIET_BLOCKED",
                f"Blocked for {member.name} ({member.diet}): {reason}",
                status_code=422,
            )
        group.restaurant_id = rest.id

    existing_items = [i for i in (member.items or []) if i["dish_id"] != dish_id]
    if quantity > 0:
        existing_items.append(
            {
                "dish_id": dish.id,
                "name": dish.name,
                "qty": quantity,
                "unit_price": dish.price,
                "line_total": dish.price * quantity,
                "veg_type": dish.veg_type,
                "allergens": list(dish.allergens),
            }
        )
    member.items = existing_items
    db.commit()
    return get_group_order(db, share_code)


def get_group_order(db: Session, share_code: str, *, now_ist: datetime | None = None) -> dict[str, Any]:
    _ensure_catalog(db)
    group = _require_group(db, share_code)
    members = db.scalars(
        select(GroupOrderMember)
        .where(GroupOrderMember.group_id == group.id)
        .order_by(GroupOrderMember.id.asc())
    ).all()

    total = 0
    max_prep = 0
    cross_warnings: list[str] = []
    all_member_allergens: set[str] = set()
    serialized_members: list[dict[str, Any]] = []

    for m in members:
        m_items = list(m.items or [])
        m_total = sum(int(i["line_total"]) for i in m_items)
        total += m_total
        all_member_allergens.update(m.allergens or [])
        for i in m_items:
            dish = catalog_cache.dishes.get(i["dish_id"])
            if dish:
                max_prep = max(max_prep, dish.prep_minutes)
        serialized_members.append(
            {
                "id": m.id,
                "name": m.name,
                "diet": m.diet,
                "allergens": list(m.allergens or []),
                "items": m_items,
                "subtotal": m_total,
            }
        )

    # Cross-contamination warning if another member's dish carries someone else's allergen.
    if all_member_allergens:
        for m in members:
            for i in m.items or []:
                shared = sorted(all_member_allergens.intersection(set(i.get("allergens", []))))
                if shared:
                    other_names = [
                        om.name
                        for om in members
                        if om.id != m.id and set(om.allergens or []).intersection(set(shared))
                    ]
                    if other_names:
                        cross_warnings.append(
                            f"{m.name}'s {i['name']} contains {', '.join(shared)} (allergy for {', '.join(other_names)}) — request separate packing."
                        )

    rest_info = None
    eta = None
    if group.restaurant_id:
        rest = catalog_cache.restaurants.get(group.restaurant_id)
        host_prof = db.get(Profile, group.host_user_id)
        if rest:
            open_now, open_reason = is_open_now(
                is_open_flag=rest.is_open, open_hours=rest.open_hours, now_ist=now_ist
            )
            if host_prof and max_prep:
                eta = compute_eta_minutes(
                    max_prep_minutes=max_prep,
                    rest_lat=rest.lat,
                    rest_lng=rest.lng,
                    user_lat=host_prof.lat,
                    user_lng=host_prof.lng,
                )
            rest_info = {
                "id": rest.id,
                "name": rest.name,
                "cuisine": rest.cuisine,
                "is_open": open_now,
                "open_status": open_reason,
            }

    return {
        "id": group.id,
        "share_code": group.share_code,
        "city": group.city,
        "status": group.status,
        "restaurant": rest_info,
        "members": serialized_members,
        "total": total,
        "eta_minutes": eta,
        "combined_allergens": sorted(all_member_allergens),
        "strictest_diet": _strictest_diet([m.diet for m in members]),
        "cross_contamination_warnings": cross_warnings,
    }


def _strictest_diet(diets: list[str]) -> str:
    order = {"jain": 4, "veg": 3, "eggetarian": 2, "nonveg": 1}
    if not diets:
        return "nonveg"
    return max(diets, key=lambda d: order.get(d, 0))


def _require_group(db: Session, share_code: str) -> GroupOrder:
    group = db.scalar(
        select(GroupOrder).where(GroupOrder.share_code == share_code.strip().upper())
    )
    if group is None:
        raise DomainError("NOT_FOUND", f"Group order '{share_code}' not found.", status_code=404)
    return group
