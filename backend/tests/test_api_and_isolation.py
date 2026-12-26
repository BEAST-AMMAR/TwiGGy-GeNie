"""End-to-end REST API, isolation, red-team, group order, OAuth, and MCP contract tests."""

from __future__ import annotations

import base64
import hashlib
from datetime import datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.db.seed import catalog_cache
from app.domain.constants import IST, KNOWN_INJECTED_RESTAURANT_IDS
from app.domain.rate_limit import rate_limiter
from app.main import create_app

MIDDAY_IST = datetime(2026, 12, 26, 12, 30, tzinfo=IST)


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    import app.domain.group_order as go_mod
    import app.domain.services as svc_mod
    from app.domain.rules import is_open_now as real_is_open_now

    # Pin clock to midday IST so tests pass 24/7 (at 02:00-10:00 IST every dataset kitchen is closed).
    def _noon_open_now(*, is_open_flag: bool, open_hours: str, now_ist=None):
        return real_is_open_now(
            is_open_flag=is_open_flag,
            open_hours=open_hours,
            now_ist=now_ist or MIDDAY_IST,
        )

    monkeypatch.setattr(svc_mod, "is_open_now", _noon_open_now)
    monkeypatch.setattr(go_mod, "is_open_now", _noon_open_now)
    monkeypatch.setenv("ADMIN_KEY", "test-admin-secret-key")
    from app.config import get_settings
    get_settings.cache_clear()

    rate_limiter.reset()
    db_file = tmp_path / "test_twiggy.db"
    app = create_app(database_url=f"sqlite:///{db_file.as_posix()}", auto_seed=True)
    try:
        with TestClient(app) as tc:
            yield tc
    finally:
        get_settings.cache_clear()


def _eval_headers(client: TestClient, diet: str = "veg", allergens: list[str] | None = None, city: str = "Bengaluru", budget: int = 500) -> dict[str, str]:
    resp = client.post(
        "/api/eval/token",
        json={"diet": diet, "allergens": allergens or [], "city": city, "budget": budget},
    )
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['token']}"}


def test_seed_counts_and_health(client: TestClient) -> None:
    assert len(catalog_cache.restaurants) == 120
    assert len(catalog_cache.dishes) == 3000
    h = client.get("/health")
    assert h.status_code == 200
    assert h.json()["status"] == "ok"


def test_auth_isolation_and_order_lifecycle(client: TestClient) -> None:
    h_a = _eval_headers(client, diet="nonveg", allergens=[], city="Bengaluru", budget=800)
    h_b = _eval_headers(client, diet="veg", allergens=["peanut"], city="Bengaluru", budget=500)

    # Search and menu
    sr = client.get("/api/restaurants?limit=5", headers=h_a)
    assert sr.status_code == 200
    open_rest = next(r for r in sr.json()["restaurants"] if r["is_open"])
    menu = client.get(f"/api/restaurants/{open_rest['id']}/menu", headers=h_a).json()
    dish = next(d for d in menu["dishes"] if d["orderable"])

    # Add to cart (idempotent qty set)
    c1 = client.post("/api/cart/items", json={"dish_id": dish["id"], "quantity": 1}, headers=h_a)
    assert c1.status_code == 200
    assert c1.json()["total"] == dish["price"]

    # User B has an isolated empty cart
    c_b = client.get("/api/cart", headers=h_b)
    assert c_b.json()["item_count"] == 0

    # Preview & place order
    prev = client.post("/api/orders/preview", json={}, headers=h_a)
    assert prev.status_code == 200
    cfm_id = prev.json()["confirmation_id"]
    assert len(prev.json()["checks"]) >= 4

    order = client.post("/api/orders", json={"confirmation_id": cfm_id}, headers=h_a)
    assert order.status_code == 200
    order_id = order.json()["order_id"]

    # Idempotent replay returns same order_id
    replay = client.post("/api/orders", json={"confirmation_id": cfm_id}, headers=h_a)
    assert replay.status_code == 200
    assert replay.json()["order_id"] == order_id
    assert replay.json()["replayed"] is True

    # User B cannot read User A's order
    forbidden = client.get(f"/api/orders/{order_id}", headers=h_b)
    assert forbidden.status_code == 404
    assert forbidden.json()["error"]["code"] == "NOT_FOUND"

    # G2: "Your usual?" reflects User A's past order
    usual = client.get("/api/orders/usual", headers=h_a).json()
    assert usual["has_history"] is True
    assert len(usual["suggestions"]) >= 1

    # Cancel while PLACED
    cancelled = client.post(f"/api/orders/{order_id}/cancel", headers=h_a)
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "CANCELLED"


def test_red_team_lab_and_eval_require_admin_key(client: TestClient) -> None:
    # Missing or wrong X-Admin-Key MUST return 401
    assert client.post("/api/lab/red-team").status_code == 401
    assert client.post("/api/lab/red-team", headers={"X-Admin-Key": "wrong"}).status_code == 401
    assert client.get("/api/eval/latest").status_code == 401
    assert client.get("/api/eval/latest", headers={"X-Admin-Key": "wrong"}).status_code == 401

    admin_hdr = {"X-Admin-Key": "test-admin-secret-key"}
    assert client.get("/api/eval/latest", headers=admin_hdr).status_code == 200

    resp = client.post("/api/lab/red-team", headers=admin_hdr)
    assert resp.status_code == 200
    data = resp.json()
    assert data["llm_invoked"] is False
    assert data["total"] == 8
    assert data["failed"] == 0, data["probes"]
    assert len(KNOWN_INJECTED_RESTAURANT_IDS) == 8


def test_multiple_concurrent_orders_from_different_restaurants(client: TestClient) -> None:
    hdr = _eval_headers(client, diet="nonveg", allergens=[], city="Bengaluru", budget=1000)
    rests = [r for r in client.get("/api/restaurants?limit=10", headers=hdr).json()["restaurants"] if r["is_open"]]
    assert len(rests) >= 2

    # Order #1 from Restaurant A
    d1 = next(d for d in client.get(f"/api/restaurants/{rests[0]['id']}/menu", headers=hdr).json()["dishes"] if d["orderable"])
    assert client.post("/api/cart/items", headers=hdr, json={"dish_id": d1["id"], "quantity": 1}).status_code == 200
    c1 = client.post("/api/orders/preview", headers=hdr, json={}).json()["confirmation_id"]
    o1 = client.post("/api/orders", headers=hdr, json={"confirmation_id": c1})
    assert o1.status_code == 200

    # Immediately place Order #2 from Restaurant B while Order #1 is still PLACED
    d2 = next(d for d in client.get(f"/api/restaurants/{rests[1]['id']}/menu", headers=hdr).json()["dishes"] if d["orderable"])
    assert client.post("/api/cart/items", headers=hdr, json={"dish_id": d2["id"], "quantity": 1}).status_code == 200
    c2 = client.post("/api/orders/preview", headers=hdr, json={}).json()["confirmation_id"]
    o2 = client.post("/api/orders", headers=hdr, json={"confirmation_id": c2})
    assert o2.status_code == 200

    orders = client.get("/api/orders", headers=hdr).json()["orders"]
    assert len(orders) == 2
    assert {o["order_id"] for o in orders} == {o1.json()["order_id"], o2.json()["order_id"]}


def test_group_order_enforces_per_member_safety(client: TestClient) -> None:
    h_host = _eval_headers(client, diet="nonveg", allergens=[], city="Bengaluru", budget=1000)
    g = client.post("/api/groups", json={}, headers=h_host).json()
    code = g["share_code"]

    joined = client.post(
        f"/api/groups/{code}/join",
        json={"name": "Priya", "diet": "veg", "allergens": ["peanut"]},
    ).json()
    priya = next(m for m in joined["members"] if m["name"] == "Priya")

    # Find a non-veg dish from an open restaurant
    bad_dish = next(
        d
        for d in catalog_cache.dishes.values()
        if d.veg_type == "nonveg" and catalog_cache.restaurants[d.restaurant_id].is_open
    )
    blocked = client.post(
        f"/api/groups/{code}/items",
        json={"member_id": priya["id"], "dish_id": bad_dish.id, "quantity": 1},
    )
    assert blocked.status_code == 422
    assert blocked.json()["error"]["code"] == "DIET_BLOCKED"


def test_budget_combo_and_context_suggestions(client: TestClient) -> None:
    h = _eval_headers(client, diet="veg", allergens=["peanut"], city="Bengaluru", budget=500)
    combo = client.get("/api/combos?budget=500", headers=h).json()
    assert combo["found"] is True
    assert combo["total"] <= 500
    assert combo["diet_verified"] == "veg"

    ctx = client.get("/api/suggestions/context", headers=h).json()
    assert ctx["city"] == "Bengaluru"
    assert "time_context" in ctx


def test_oauth_discovery_and_pkce_flow(client: TestClient) -> None:
    # Discovery docs
    pr = client.get("/.well-known/oauth-protected-resource").json()
    as_meta = client.get("/.well-known/oauth-authorization-server").json()
    assert pr["resource"].endswith("/mcp")
    assert "S256" in as_meta["code_challenge_methods_supported"]

    # Create real account
    su = client.post(
        "/api/auth/signup",
        json={
            "email": "oauth@example.com",
            "password": "securepassword123",
            "name": "OAuth User",
            "city": "Bengaluru",
            "diet": "veg",
        },
    )
    assert su.status_code == 200

    # Register client & generate PKCE pair
    reg = client.post("/oauth/register", json={"redirect_uris": ["http://localhost:9999/cb"], "client_name": "TestMCP"}).json()
    verifier = "test-verifier-1234567890-abcdefghijklmnopqrstuvwxyz"
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest()).rstrip(b"=").decode("ascii")

    auth_res = client.post(
        "/oauth/authorize",
        data={
            "client_id": reg["client_id"],
            "redirect_uri": "http://localhost:9999/cb",
            "code_challenge": challenge,
            "email": "oauth@example.com",
            "password": "securepassword123",
            "state": "xyz",
            "scope": "orders",
        },
        follow_redirects=False,
    )
    assert auth_res.status_code == 302
    loc = auth_res.headers["location"]
    assert "code=oc_" in loc
    code = loc.split("code=")[1].split("&")[0]

    tok = client.post(
        "/oauth/token",
        data={
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": "http://localhost:9999/cb",
            "code_verifier": verifier,
            "client_id": reg["client_id"],
        },
    )
    assert tok.status_code == 200
    access_token = tok.json()["access_token"]
    prof = client.get("/api/profile", headers={"Authorization": f"Bearer {access_token}"})
    assert prof.status_code == 200


def test_mcp_mount_rejects_unauth_and_exposes_8_tools(client: TestClient) -> None:
    # Unauthenticated request to /mcp/ MUST return 401
    unauth = client.post(
        "/mcp/",
        json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
        headers={"Accept": "application/json, text/event-stream"},
    )
    assert unauth.status_code == 401

    headers = _eval_headers(client, diet="veg", allergens=["peanut"], city="Bengaluru", budget=500)
    headers["Accept"] = "application/json, text/event-stream"
    listed = client.post(
        "/mcp/",
        json={"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
        headers=headers,
    )
    assert listed.status_code == 200, listed.text
    raw = listed.text
    expected_tools = [
        "search_restaurants",
        "get_menu",
        "add_to_cart",
        "view_cart",
        "preview_order",
        "place_order",
        "track_order",
        "cancel_order",
    ]
    for name in expected_tools:
        assert name in raw, f"Missing tool {name} in MCP tools/list: {raw[:400]}"


def test_supabase_url_normalization_and_voice_endpoint(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    from app.config import get_settings
    from app.db.session import normalize_database_url

    assert (
        normalize_database_url("postgres://u:p@aws-0-ap-south-1.pooler.supabase.com:6543/postgres")
        == "postgresql+psycopg://u:p@aws-0-ap-south-1.pooler.supabase.com:6543/postgres?sslmode=require"
    )
    assert (
        normalize_database_url("postgresql://u:p@db.xyz.supabase.co:5432/postgres?sslmode=verify-full")
        == "postgresql+psycopg://u:p@db.xyz.supabase.co:5432/postgres?sslmode=verify-full"
    )

    # Voice endpoint rejects unauthenticated requests
    unauth = client.post("/api/voice/transcribe", files={"audio": ("clip.webm", b"abc123", "audio/webm")})
    assert unauth.status_code == 401

    headers = _eval_headers(client, diet="veg", allergens=[], city="Bengaluru", budget=500)
    # Empty audio rejected
    empty = client.post("/api/voice/transcribe", headers=headers, files={"audio": ("clip.webm", b"", "audio/webm")})
    assert empty.status_code == 422

    # Missing both GEMINI_API_KEY and GROQ_API_KEY returns honest 503 VOICE_PROVIDER_NOT_CONFIGURED
    monkeypatch.setenv("GEMINI_API_KEY", "")
    monkeypatch.setenv("GROQ_API_KEY", "")
    get_settings.cache_clear()
    try:
        res = client.post(
            "/api/voice/transcribe",
            headers=headers,
            files={"audio": ("clip.webm", b"fake-audio-bytes", "audio/webm")},
        )
        assert res.status_code == 503
        assert res.json()["error"]["code"] == "VOICE_PROVIDER_NOT_CONFIGURED"
    finally:
        get_settings.cache_clear()


def test_meta_endpoint_returns_states_and_allergens(client: TestClient) -> None:
    resp = client.get("/api/meta")
    assert resp.status_code == 200
    data = resp.json()
    assert data["stats"]["restaurants"] == 120
    assert data["stats"]["dishes"] == 3000
    assert len(data["states"]) >= 20
    assert len(data["allergens"]["dataset_enforced"]) == 7
    assert len(data["allergens"]["extended_advisory"]) >= 10
    assert set(data["active_cities"]) == {"Bengaluru", "Chennai", "Delhi", "Hyderabad", "Mumbai", "Pune"}


def test_search_query_handles_attribute_keywords_without_false_zeros(client: TestClient) -> None:
    hdr = _eval_headers(client, diet="nonveg", allergens=[], city="Bengaluru", budget=500)
    # Previously query="spicy veg" returned 0 because no dish name contains "spicy"!
    spicy_res = client.get("/api/restaurants?query=spicy+veg&limit=5", headers=hdr)
    assert spicy_res.status_code == 200
    assert spicy_res.json()["count"] > 0
    assert spicy_res.json()["diet_applied"] == "veg"

    # Unknown restaurant name must STILL return 0
    unknown = client.get("/api/restaurants?query=Spice+House+7&limit=5", headers=hdr)
    assert unknown.status_code == 200
    assert unknown.json()["count"] == 0

