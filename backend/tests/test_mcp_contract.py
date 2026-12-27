"""Contract: /mcp without redirect, typed outputs, isError on failures, OAuth redirect check."""

from datetime import datetime

from fastapi.testclient import TestClient

from app.domain.constants import IST
from app.domain.rate_limit import rate_limiter
from app.main import create_app

MIDDAY_IST = datetime(2026, 12, 26, 12, 30, tzinfo=IST)


def test_mcp_contract_and_oauth(tmp_path, monkeypatch):
    import app.domain.group_order as go_mod
    import app.domain.services as svc_mod
    from app.domain.rules import is_open_now as real_is_open_now

    def _noon_open_now(*, is_open_flag: bool, open_hours: str, now_ist=None):
        return real_is_open_now(
            is_open_flag=is_open_flag,
            open_hours=open_hours,
            now_ist=now_ist or MIDDAY_IST,
        )

    monkeypatch.setattr(svc_mod, "is_open_now", _noon_open_now)
    monkeypatch.setattr(go_mod, "is_open_now", _noon_open_now)
    rate_limiter.reset()

    app = create_app(database_url=f"sqlite:///{tmp_path}/c.db")
    with TestClient(app) as c:
        unauth = c.post(
            "/mcp",
            follow_redirects=False,
            json={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
        )
        assert unauth.status_code == 401

        token = c.post("/api/eval/token", json={"diet": "nonveg", "city": "Bengaluru"}).json()["token"]
        headers = {"Authorization": f"Bearer {token}", "Accept": "application/json, text/event-stream"}

        def rpc(method, params):
            r = c.post("/mcp", headers=headers, follow_redirects=False,
                       json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params})
            assert r.status_code == 200, r.text
            text = r.text
            if text.startswith(("event:", "data:")):
                import json
                return json.loads([x[5:] for x in text.splitlines() if x.startswith("data:")][-1])["result"]
            return r.json()["result"]

        def call(name, **args):
            return rpc("tools/call", {"name": name, "arguments": args})

        tools = rpc("tools/list", {})["tools"]
        assert len(tools) == 8 and all(t["outputSchema"].get("properties") for t in tools)

        found = call("search_restaurants")
        assert not found.get("isError"), found
        rid = found["structuredContent"]["restaurants"][0]["id"]
        menu = call("get_menu", restaurant_id=rid)
        assert not menu.get("isError"), menu
        dish = next(d for d in menu["structuredContent"]["dishes"] if d["orderable"])
        assert not call("view_cart").get("isError")
        assert not call("add_to_cart", dish_id=dish["id"]).get("isError")
        preview = call("preview_order")
        assert not preview.get("isError"), preview
        order = call("place_order", confirmation_id=preview["structuredContent"]["confirmation_id"])
        assert not order.get("isError"), order
        oid = order["structuredContent"]["order_id"]
        assert not call("track_order", order_id=oid).get("isError")
        assert not call("cancel_order", order_id=oid).get("isError")

        bad = call("add_to_cart", dish_id="D9999999")
        assert bad["isError"] and "NOT_FOUND" in bad["content"][0]["text"]

        assert c.post("/oauth/register", json={"redirect_uris": ["http://evil.example/cb"]}).status_code == 422
        assert c.post("/oauth/register", json={"redirect_uris": ["javascript:alert(1)"]}).status_code == 422
        client = c.post("/oauth/register", json={"redirect_uris": ["https://good.example/cb"]}).json()
        query = {"client_id": client["client_id"], "code_challenge": "x" * 43}
        assert c.get("/oauth/authorize", params={**query, "redirect_uri": "https://good.example/cb"}).status_code == 200
        assert c.get("/oauth/authorize", params={**query, "redirect_uri": "https://evil.example/cb"}).status_code == 400
        assert (
            c.post(
                "/oauth/authorize",
                data={
                    "client_id": client["client_id"],
                    "redirect_uri": "https://evil.example/cb",
                    "code_challenge": "x" * 43,
                    "email": "nobody@example.com",
                    "password": "password123",
                },
            ).status_code
            == 400
        )
