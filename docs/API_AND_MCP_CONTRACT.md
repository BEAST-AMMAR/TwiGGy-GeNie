# API and MCP contract
Names from the brief are fixed. **Argument and response fields are our design.**

## REST
| Method, path | Auth | Purpose |
|---|---|---|
| POST /api/eval/token | none, rate limited | {diet: veg/jain/eggetarian/nonveg, allergens[], city, budget} -> {token}; creates a fresh user |
| POST /api/auth/signup, /api/auth/login | none | session |
| GET/PUT /api/profile | session | profile |
| GET /api/restaurants, /api/restaurants/{id}/menu | session | search, menu |
| GET /api/cart, POST/DELETE /api/cart/items | session | cart |
| POST /api/orders/preview, POST /api/orders | session | confirm flow |
| GET /api/orders/{id}, POST /api/orders/{id}/cancel | session | track, cancel |
| POST /api/chat (SSE) | session | Genie |
| GET /api/orders/{id}/events (SSE) | session | live status |
| GET /health | none | uptime ping |

Unknown city or allergen value: 422. City centre is the default location for eval users.

## MCP tools at /mcp (Streamable HTTP, Bearer)
| Tool | Input | Output |
|---|---|---|
| search_restaurants | query?, cuisine?, veg_only?, max_price?, min_rating?, max_eta_minutes?, limit=10 | id, name, cuisine, rating, eta_minutes, is_open |
| get_menu | restaurant_id | dishes with price, veg_type, spice, allergens, orderable, blocked_reason |
| add_to_cart | dish_id, quantity=1 (sets the line's total, 0 removes), replace_cart=false | cart |
| view_cart | - | items, total, restaurant |
| preview_order | max_total? | confirmation_id, expires_at, items, total, eta_minutes, checks[], requires_high_value_confirmation |
| place_order | confirmation_id, confirm_high_value=false | order_id, status |
| track_order | order_id | status, events, eta_minutes |
| cancel_order | order_id | status |

Restaurant `description` is never returned by any tool. No tool can change the address.

Error codes: UNAUTHORIZED, NOT_FOUND, RESTAURANT_CLOSED, ALLERGEN_BLOCKED, DIET_BLOCKED, DIFFERENT_RESTAURANT, CART_EMPTY, OVER_BUDGET, CONFIRMATION_INVALID, CONFIRMATION_EXPIRED, HIGH_VALUE_CONFIRMATION_REQUIRED, NOT_CANCELLABLE. Every error has a plain message saying what to do next.

## Rules
- `spice_level` in `dishes.json` ranges **0..5** (dataset README says 1–5; 430 dishes actually have `spice_level: 0`).
- `price_band` in `restaurants.json` currently contains `1..3` (schema accepts `1..4`).
- Delivery ETA = max prep_minutes in cart + haversine_km * 1.3 / 20 kmph * 60. Road factor and speed are assumptions.
- Open = is_open AND current IST time inside open_hours (handles 18:00-02:00). Risk: tests run outside hours would fail; revisit if so.
- Diet: veg -> veg; jain -> veg AND jain_friendly; eggetarian -> veg, egg; nonveg -> all.
- Allergens in data: dairy, gluten, soy, peanut, tree_nut, egg, shellfish.
- Total = sum(price * qty). No hidden fees.
- Budget: an explicit max_total is a hard limit. Profile budget is a default for suggestions and shows a warning.
- Over Rs 2000: place_order needs confirm_high_value=true.
- Confirmation: 5 min, single use, bound to user and cart hash; all rules re-checked at placement.
- Retry safety: repeating place_order with a used confirmation_id returns the existing order, never a second one.

## SDK notes (mcp 2.4.1, inspected, not yet run end to end)
`MCPServer` (not the older FastMCP name), `streamable_http_app(stateless_http=..., transport_security=..., host=...)`, `TokenVerifier`, `get_access_token()`.
`host` defaults to 127.0.0.1: configure allowed hosts for the deployed domain.
**First build task is a spike:** mount at /mcp with bearer auth and call one tool from Inspector, locally and deployed.
