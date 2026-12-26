# Architecture

## Shape: one deployable service
```mermaid
flowchart LR
  EXT[Claude Desktop / Cursor / Inspector] -->|Streamable HTTP + Bearer| MCP
  UI[React: chat, trace, cart] -->|REST + SSE| API[FastAPI REST]
  UI -->|SSE chat| AG[Genie agent]
  AG -->|MCP client, user's token| MCP[/mcp/]
  AG --> LLM[LLM provider adapter]
  MCP --> DOM[Domain services + Guardrails]
  API --> DOM
  DOM --> DB[(Postgres - Neon)]
  SIM[Order simulator] --> DB
```
Rule: **MCP and REST are thin adapters.** Every business and safety rule lives in the domain layer, once.

## Layout
```
backend/app/{main.py, config.py, db/, domain/, api/, mcp/, agent/}
backend/{seed/, tests/, evals/}
frontend/src/{chat/, cart/, auth/, lib/}
docs/  Dockerfile  .env.example
```

## Stack (versions checked on PyPI/npm on 26 Dec 2026)
Python 3.12, FastAPI, SQLAlchemy 2.1, Alembic, `mcp` 2.4.1, React 19 + Vite, Neon Postgres, one Docker service on Render.
Pin exact versions in lockfiles. Prefer releases at least two weeks old.

## Data model
| Table | Key columns |
|---|---|
| users | id, email (unique, null for eval users), password_hash, is_eval, created_at |
| profiles | user_id PK, address, lat, lng, city, diet, allergens[], budget |
| api_tokens | token_hash PK, user_id, expires_at, revoked_at |
| restaurants | id (R001..), name, city, cuisine, description, lat, lng, rating, open_hours, is_open, price_band |
| dishes | id (D0001..), restaurant_id, name, veg_type, jain_friendly, spice_level, allergens[], price, prep_minutes, rating |
| carts | id, user_id (unique), restaurant_id, version |
| cart_items | cart_id, dish_id, qty |
| confirmations | id (random), user_id, cart_hash, total, high_value, expires_at, used_at |
| orders | id, user_id, restaurant_id, status, total, items (snapshot JSON), confirmation_id (unique), eta_minutes, placed_at |
| order_events | order_id, status, at |
| chat_sessions, messages | session per user; role, content, tool trace |

Money is stored in integer rupees. Every user-owned query filters by `user_id` from the token, never from input.

## Order lifecycle
PLACED -> ACCEPTED -> PREPARING -> OUT_FOR_DELIVERY -> DELIVERED. `cancel_order` allowed only in PLACED or ACCEPTED (our choice), ends in CANCELLED.
The simulator derives status from `placed_at` and records events, so a server restart or sleep loses nothing.

## Trade-offs (walkthrough material)
| Decision | Why | Cost |
|---|---|---|
| Monolith | one deploy, one set of logs, easy to explain | parts cannot scale separately |
| Python + React | clear layering, official MCP SDK | streaming UI wired by hand |
| Code-controlled ordering, LLM for understanding | repeatable and testable | less free-form |
| Opaque hashed tokens for MCP | revocable, simple | DB lookup per call |
| No OAuth in core | not required by the brief | less smooth "connect" in some clients |
| Over MCP the server cannot prove a human said yes | protocol limit; we enforce preview id, expiry, high-value flag | documented residual risk; future fix is out-of-band approval |
