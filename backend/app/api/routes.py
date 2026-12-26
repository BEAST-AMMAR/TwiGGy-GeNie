"""REST and SSE API routes (thin adapters over app.domain services)."""

from __future__ import annotations

import asyncio
import json
import secrets
from collections.abc import AsyncIterable
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, Depends, File, Header, Query, Request, UploadFile
from fastapi.sse import EventSourceResponse, ServerSentEvent
from sqlalchemy.orm import Session

from app.agent.engine import get_chat_history, run_chat_turn_stream
from app.agent.voice import MAX_AUDIO_BYTES, transcribe_audio
from app.api.schemas import (
    CartItemRequest,
    ChatRequest,
    EvalTokenRequest,
    GroupCreateRequest,
    GroupItemRequest,
    GroupJoinRequest,
    LoginRequest,
    PlaceOrderRequest,
    PreviewOrderRequest,
    ProfileUpdateRequest,
    SignupRequest,
)
from app.config import REPO_ROOT, get_settings
from app.db.seed import catalog_cache
from app.db.session import get_db, session_scope
from app.domain import group_order, locations, red_team, services, weather
from app.domain.constants import KNOWN_CUISINES
from app.domain.exceptions import DomainError
from app.domain.rate_limit import rate_limiter

router = APIRouter()

DBDep = Annotated[Session, Depends(get_db)]


def _client_ip(request: Request) -> str:
    fwd = request.headers.get("x-forwarded-for", "")
    if fwd:
        return fwd.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def _extract_bearer(authorization: str | None) -> str:
    if not authorization:
        raise DomainError("UNAUTHORIZED", "Authorization header is required.", status_code=401)
    parts = authorization.strip().split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1].strip():
        raise DomainError("UNAUTHORIZED", "Expected 'Authorization: Bearer <token>'.", status_code=401)
    return parts[1].strip()


def get_current_user_id(
    db: DBDep,
    authorization: Annotated[str | None, Header()] = None,
) -> str:
    token = _extract_bearer(authorization)
    resolved = services.resolve_user_from_token(db, token)
    if resolved is None:
        raise DomainError(
            "UNAUTHORIZED", "Token is invalid, expired, or revoked. Please log in again.", status_code=401
        )
    return resolved[0]


CurrentUserDep = Annotated[str, Depends(get_current_user_id)]


def require_admin(x_admin_key: Annotated[str, Header(alias="X-Admin-Key")] = "") -> None:
    """Protect Red Team Lab and Eval Dashboard endpoints with constant-time ADMIN_KEY check."""
    expected = get_settings().admin_key.strip()
    if not expected or not x_admin_key or not secrets.compare_digest(x_admin_key.encode("utf-8"), expected.encode("utf-8")):
        raise DomainError(
            "UNAUTHORIZED",
            "Admin access required. Provide a valid X-Admin-Key header.",
            status_code=401,
        )


AdminDep = Annotated[None, Depends(require_admin)]


# ---------------------------------------------------------------------------
# Health (NEVER touches DB — preserves Neon free compute per RELIABILITY D3)
# ---------------------------------------------------------------------------


@router.get("/health", tags=["system"])
def health() -> dict[str, str]:
    return {"status": "ok", "service": "twiggy-genie"}


@router.get("/api/meta", tags=["system"])
def app_metadata(db: DBDep) -> dict[str, Any]:
    """Dynamic app metadata served from backend so frontend avoids hardcoded lists."""
    services._ensure_catalog(db)
    return {
        "active_cities": list(locations.ACTIVE_DELIVERY_CITIES),
        "states": locations.INDIAN_STATES,
        "allergens": locations.COMMON_ALLERGENS_CATALOG,
        "diets": [
            {"key": "veg", "label": "Vegetarian", "desc": "No meat, fish, or egg"},
            {"key": "jain", "label": "Jain", "desc": "Strict Jain-friendly vegetarian dishes"},
            {"key": "eggetarian", "label": "Eggetarian", "desc": "Vegetarian plus egg dishes"},
            {"key": "nonveg", "label": "Non-Veg", "desc": "All dishes (allergens still blocked)"},
        ],
        "cuisines": list(KNOWN_CUISINES),
        "stats": {
            "restaurants": len(catalog_cache.restaurants),
            "dishes": len(catalog_cache.dishes),
            "cities": len(locations.ACTIVE_DELIVERY_CITIES),
        },
        "budget_presets": [250, 400, 600, 1000, 1500, 2000],
    }


# ---------------------------------------------------------------------------
# Auth & Eval Token
# ---------------------------------------------------------------------------


@router.post("/api/eval/token", tags=["auth"])
def create_eval_token(body: EvalTokenRequest, request: Request, db: DBDep) -> dict[str, Any]:
    rate_limiter.check(f"eval_tok:{_client_ip(request)}", get_settings().rate_limit_eval_token_per_min)
    return services.create_eval_user_and_token(
        db,
        diet=body.diet,
        allergens=body.allergens,
        city=body.city,
        budget=body.budget,
        ttl_hours=get_settings().eval_token_ttl_hours,
    )


@router.post("/api/auth/signup", tags=["auth"])
def signup(body: SignupRequest, request: Request, db: DBDep) -> dict[str, Any]:
    rate_limiter.check(f"auth:{_client_ip(request)}", get_settings().rate_limit_auth_per_min)
    return services.create_user_account(
        db,
        email=body.email,
        password=body.password,
        name=body.name,
        city=body.city,
        diet=body.diet,
        allergens=body.allergens,
        budget=body.budget,
        address=body.address,
        ttl_hours=get_settings().token_ttl_hours,
    )


@router.post("/api/auth/login", tags=["auth"])
def login(body: LoginRequest, request: Request, db: DBDep) -> dict[str, Any]:
    rate_limiter.check(f"auth:{_client_ip(request)}", get_settings().rate_limit_auth_per_min)
    return services.login_user(
        db,
        email=body.email,
        password=body.password,
        ttl_hours=get_settings().token_ttl_hours,
    )


@router.post("/api/auth/logout", tags=["auth"])
def logout(db: DBDep, authorization: Annotated[str | None, Header()] = None) -> dict[str, bool]:
    token = _extract_bearer(authorization)
    services.revoke_token(db, token)
    return {"ok": True}


# ---------------------------------------------------------------------------
# Profile
# ---------------------------------------------------------------------------


@router.get("/api/profile", tags=["profile"])
def read_profile(user_id: CurrentUserDep, db: DBDep) -> dict[str, Any]:
    return services.get_profile(db, user_id)


@router.put("/api/profile", tags=["profile"])
def update_profile(body: ProfileUpdateRequest, user_id: CurrentUserDep, db: DBDep) -> dict[str, Any]:
    return services.update_profile(
        db,
        user_id,
        address=body.address,
        city=body.city,
        diet=body.diet,
        allergens=body.allergens,
        budget=body.budget,
    )


# ---------------------------------------------------------------------------
# Catalogue & Budget Combo Builder (X4)
# ---------------------------------------------------------------------------


@router.get("/api/restaurants", tags=["catalog"])
def list_restaurants(
    user_id: CurrentUserDep,
    db: DBDep,
    query: Annotated[str | None, Query(max_length=120)] = None,
    cuisine: Annotated[str | None, Query(max_length=64)] = None,
    veg_only: bool = False,
    max_price: Annotated[int | None, Query(ge=1, le=50000)] = None,
    min_rating: Annotated[float | None, Query(ge=0, le=5)] = None,
    max_eta_minutes: Annotated[int | None, Query(ge=5, le=240)] = None,
    limit: Annotated[int, Query(ge=1, le=20)] = 10,
) -> dict[str, Any]:
    return services.search_restaurants(
        db,
        user_id,
        query=query,
        cuisine=cuisine,
        veg_only=veg_only,
        max_price=max_price,
        min_rating=min_rating,
        max_eta_minutes=max_eta_minutes,
        limit=limit,
    )


@router.get("/api/restaurants/{restaurant_id}/menu", tags=["catalog"])
def read_menu(restaurant_id: str, user_id: CurrentUserDep, db: DBDep) -> dict[str, Any]:
    return services.get_menu(db, user_id, restaurant_id)


@router.get("/api/combos", tags=["extras"])
def budget_combo(
    user_id: CurrentUserDep,
    db: DBDep,
    budget: Annotated[int, Query(ge=90, le=5000)] = 450,
    cuisine: Annotated[str | None, Query(max_length=64)] = None,
) -> dict[str, Any]:
    return services.build_budget_combo(db, user_id, budget=budget, cuisine=cuisine)


# ---------------------------------------------------------------------------
# Cart
# ---------------------------------------------------------------------------


@router.get("/api/cart", tags=["cart"])
def read_cart(user_id: CurrentUserDep, db: DBDep) -> dict[str, Any]:
    return services.view_cart(db, user_id)


@router.post("/api/cart/items", tags=["cart"])
def set_cart_item(body: CartItemRequest, user_id: CurrentUserDep, db: DBDep) -> dict[str, Any]:
    return services.add_to_cart(
        db,
        user_id,
        dish_id=body.dish_id,
        quantity=body.quantity,
        replace_cart=body.replace_cart,
    )


@router.delete("/api/cart/items/{dish_id}", tags=["cart"])
def remove_cart_item(dish_id: str, user_id: CurrentUserDep, db: DBDep) -> dict[str, Any]:
    return services.add_to_cart(db, user_id, dish_id=dish_id, quantity=0)


@router.delete("/api/cart", tags=["cart"])
def empty_cart(user_id: CurrentUserDep, db: DBDep) -> dict[str, Any]:
    return services.clear_cart(db, user_id)


# ---------------------------------------------------------------------------
# Orders, Preview (Safety Receipt X1), Usual (G2), Live SSE Tracking (G3)
# ---------------------------------------------------------------------------


@router.get("/api/orders/usual", tags=["orders"])
def read_usual(user_id: CurrentUserDep, db: DBDep) -> dict[str, Any]:
    return services.get_usual_suggestions(db, user_id)


@router.get("/api/orders", tags=["orders"])
def read_orders(user_id: CurrentUserDep, db: DBDep) -> dict[str, Any]:
    return {"orders": services.list_orders(db, user_id)}


@router.post("/api/orders/preview", tags=["orders"])
def preview(body: PreviewOrderRequest, user_id: CurrentUserDep, db: DBDep) -> dict[str, Any]:
    return services.preview_order(db, user_id, max_total=body.max_total)


@router.post("/api/orders", tags=["orders"])
def place(body: PlaceOrderRequest, user_id: CurrentUserDep, db: DBDep) -> dict[str, Any]:
    return services.place_order(
        db,
        user_id,
        confirmation_id=body.confirmation_id,
        confirm_high_value=body.confirm_high_value,
    )


@router.get("/api/orders/{order_id}", tags=["orders"])
def read_order(order_id: str, user_id: CurrentUserDep, db: DBDep) -> dict[str, Any]:
    return services.track_order(db, user_id, order_id)


@router.post("/api/orders/{order_id}/cancel", tags=["orders"])
def cancel(order_id: str, user_id: CurrentUserDep, db: DBDep) -> dict[str, Any]:
    return services.cancel_order(db, user_id, order_id)


@router.get("/api/orders/{order_id}/events", response_class=EventSourceResponse, tags=["orders"])
async def stream_order_events(
    order_id: str,
    user_id: CurrentUserDep,
) -> AsyncIterable[ServerSentEvent]:
    """G3: Live SSE order lifecycle updates derived from placed_at."""
    last_status: str | None = None
    for _ in range(180):
        with session_scope() as db:
            order = services.track_order(db, user_id, order_id)
        if order["status"] != last_status:
            last_status = order["status"]
            yield ServerSentEvent(data=order, event="status")
        else:
            yield ServerSentEvent(comment="keepalive")
        if last_status in {"DELIVERED", "CANCELLED"}:
            break
        await asyncio.sleep(2.0)


# ---------------------------------------------------------------------------
# Genie SSE Chat (G1)
# ---------------------------------------------------------------------------


@router.post("/api/chat", response_class=EventSourceResponse, tags=["agent"])
async def chat_stream(
    body: ChatRequest,
    user_id: CurrentUserDep,
) -> AsyncIterable[ServerSentEvent]:
    rate_limiter.check(f"chat:{user_id}", get_settings().rate_limit_chat_per_min)
    async for evt in run_chat_turn_stream(user_id, body.message, body.session_id):
        yield ServerSentEvent(data=evt["data"], event=evt["event"])


@router.get("/api/chat/{session_id}/messages", tags=["agent"])
def chat_messages(session_id: str, user_id: CurrentUserDep, db: DBDep) -> dict[str, Any]:
    return {"messages": get_chat_history(db, user_id, session_id)}


@router.post("/api/voice/transcribe", tags=["agent"])
async def voice_transcribe(
    user_id: CurrentUserDep,
    audio: Annotated[UploadFile, File()],
) -> dict[str, str]:
    """Transcribe recorded voice clip (English/Hinglish) via Gemini — works in Brave, Firefox, Chrome, Safari."""
    rate_limiter.check(f"voice:{user_id}", get_settings().rate_limit_chat_per_min)
    data = await audio.read(MAX_AUDIO_BYTES + 1)
    return await transcribe_audio(data, audio.content_type)


# ---------------------------------------------------------------------------
# T2 Extras: Contextual Weather/Time (B4), Group Order (B3), Red Team (X3), Eval Dashboard (X5)
# ---------------------------------------------------------------------------


@router.get("/api/suggestions/context", tags=["extras"])
async def contextual_suggestions(user_id: CurrentUserDep, db: DBDep) -> dict[str, Any]:
    prof = services.get_profile(db, user_id)
    return await weather.get_contextual_suggestions(prof["city"])


@router.post("/api/groups", tags=["groups"])
def create_group(body: GroupCreateRequest, user_id: CurrentUserDep, db: DBDep) -> dict[str, Any]:
    return group_order.create_group_order(db, user_id, restaurant_id=body.restaurant_id)


@router.get("/api/groups/{share_code}", tags=["groups"])
def read_group(share_code: str, db: DBDep) -> dict[str, Any]:
    return group_order.get_group_order(db, share_code)


@router.post("/api/groups/{share_code}/join", tags=["groups"])
def join_group(share_code: str, body: GroupJoinRequest, db: DBDep) -> dict[str, Any]:
    return group_order.join_group_order(
        db, share_code, name=body.name, diet=body.diet, allergens=body.allergens
    )


@router.post("/api/groups/{share_code}/items", tags=["groups"])
def add_group_dish(share_code: str, body: GroupItemRequest, db: DBDep) -> dict[str, Any]:
    return group_order.add_group_item(
        db,
        share_code,
        member_id=body.member_id,
        dish_id=body.dish_id,
        quantity=body.quantity,
    )


@router.post("/api/lab/red-team", tags=["lab"], dependencies=[Depends(require_admin)])
def run_red_team_lab(db: DBDep) -> dict[str, Any]:
    return red_team.run_red_team_suite(db)


@router.get("/api/eval/latest", tags=["eval"], dependencies=[Depends(require_admin)])
def latest_eval_report() -> dict[str, Any]:
    candidates = [
        REPO_ROOT / "backend" / "evals" / "latest.json",
        Path("evals/latest.json"),
    ]
    for p in candidates:
        if p.exists():
            return json.loads(p.read_text(encoding="utf-8"))
    return {
        "available": False,
        "message": "No eval report found yet. Run `uv run python evals/run.py` inside backend/ to generate real results.",
    }
