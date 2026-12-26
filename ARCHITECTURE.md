# Architecture — Twiggy Genie

## Shape: Unified Monolith (Vercel Full-Stack & Docker Compatible)

```mermaid
flowchart LR
  EXT["Cursor / Claude Desktop / Inspector / ChatGPT"] -->|"Streamable HTTP + Bearer / OAuth PKCE"| MCP["/mcp/ (MCPServer 2.4.1)"]
  UI["React 19 + Vite SPA"] -->|"REST + SSE + Voice Upload"| API["FastAPI REST"]
  UI -->|"SSE chat + trace"| AG["Genie Agent"]
  AG --> LLM["Gemini 3.5 Flash Lite -> Qwen 3.8 -> Labeled Fallback"]
  AG --> VOICE["Gemini Audio -> Groq Whisper Large V3 Turbo"]
  AG --> DOM["Domain Services + Guardrails"]
  MCP --> DOM
  API --> DOM
  DOM --> CACHE["In-memory Static Catalog (no description field)"]
  DOM --> DB["Supabase PostgreSQL 17.12 (Pooler :6543)"]
  SIM["Time-derived Order Simulator"] --> DB
```

**Core Rule:** REST and MCP are ultra-thin adapters. Every business, diet, allergen, budget, confirmation, ETA, and isolation rule lives **once** in `backend/app/domain/`.

## Repository Layout
```text
api/index.py           # Vercel Python serverless entrypoint
backend/
  app/
    main.py            # FastAPI app, security headers, CORS, /mcp/ mount, SPA fallback
    config.py          # pydantic-settings config
    db/                # SQLAlchemy 2.x models, Supabase pooler engine, idempotent seed & cache
    domain/            # rules, services, locations (23 Indian states/UTs), security, rate_limit, group_order, red_team, weather
    api/               # Pydantic schemas, REST + SSE routes, ADMIN_KEY guard, optional OAuth 2.0 + PKCE
    mcp/               # MCPServer (mcp==2.4.1) exposing the exact 8 contract tools
    agent/             # Gemini/Groq adapters (thoughtSignature-safe), Whisper voice, turn loop
  migrations/          # Alembic env (uses DATABASE_URL_UNPOOLED for direct/session migrations)
  evals/               # Reproducible eval harness (run.py, adversarial.json, latest.json)
  tests/               # 36 pytest tests (domain, isolation, MCP, OAuth, admin, query parsing)
frontend/src/          # React 19 + TypeScript + Vite (Newsreader / Mukta / JetBrains Mono)
docs/                  # PRD, AGENT_DESIGN, API_AND_MCP_CONTRACT, RELIABILITY, SECURITY, TEST_AND_EVAL, UI_SPEC
Dockerfile             # 3-stage non-root build (Node 22 -> uv Python 3.12 -> slim runtime)
docker-compose.yml     # Local PostgreSQL 16 + Twiggy Genie app
render.yaml            # Render Docker Blueprint
vercel.json            # Full-stack Vercel routing (Python API + /mcp/ + React SPA)
```

## Data Model (16 Tables in Supabase PostgreSQL 17.12)
| Table | Key Columns |
|---|---|
| `users` | `id`, `email` (unique, nullable for eval users), `password_hash` (Argon2id), `name`, `is_eval`, `created_at` |
| `profiles` | `user_id` PK, `address`, `lat`, `lng`, `city`, `diet`, `allergens` (JSON), `budget` |
| `api_tokens` | `token_hash` (SHA-256) PK, `user_id`, `label`, `scopes`, `expires_at`, `revoked_at` |
| `restaurants` | `id` (`R001`–`R120`), `name`, `city`, `cuisine`, `description` *(internal only)*, `lat`, `lng`, `rating`, `open_hours`, `is_open`, `price_band` |
| `dishes` | `id` (`D0001`–`D3000`), `restaurant_id` FK, `name`, `veg_type`, `jain_friendly`, `spice_level` (`0..5`), `allergens` (JSON), `price`, `prep_minutes`, `rating` |
| `carts`, `cart_items` | One cart per user (`version` counter), unique `(cart_id, dish_id)` |
| `confirmations` | Random `id`, `user_id`, `restaurant_id`, `cart_hash` (SHA-256), `total`, `eta_minutes`, `high_value`, `max_total`, `expires_at`, `used_at` |
| `orders`, `order_events` | Snapshot JSON items, unique `confirmation_id` (prevents duplicates), `status`, `placed_at`, `cancelled_at` |
| `chat_sessions`, `chat_messages` | Per-user session with `pending_confirmation_id`, messages, `tool_trace`, token/cost `meta` |
| `group_orders`, `group_order_members` | Shareable group rooms enforcing each member's diet & allergens + cross-contamination warnings |
| `oauth_clients`, `oauth_codes` | Dynamic client registration + PKCE `S256` authorization codes for MCP OAuth |

All money is stored in integer rupees. Every user-owned query scopes strictly by `user_id` derived from the verified token.

## Order Lifecycle & Key Algorithms
- `PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED` (derived deterministically from `placed_at` UTC timestamps so restarts/serverless cold starts never lose state). `cancel_order` allowed only in `PLACED` or `ACCEPTED`.
- **Passwords:** Argon2id (`argon2-cffi`).
- **Tokens & cart binding:** SHA-256 opaque token hashes + SHA-256 deterministic `cart_hash`.
- **ETA:** `max(prep_minutes) + ceil(haversine_km * 1.3 / 20 kmph * 60)`.
- **Open hours:** Evaluated in `Asia/Kolkata` (handles overnight `18:00–02:00` wrap-around).
- **Attribute-aware search:** Maps words like `"spicy"`, `"mild"`, `"veg"`, `"jain"`, `"dinner"`, and `"lunch"` to real filters (`spice_level`, diet, meal ranking) while keeping dish/restaurant names (like `"Spice House 7"`) strict.

## Security & Reliability Invariants
- **8 Poisoned Restaurants Isolated at Load Time:** `CachedRestaurant` omits `description` entirely (`R007, R023, R041, R058, R077, R096, R111, R118`), preventing indirect prompt injection from reaching REST, MCP, or LLM context.
- **No Excessive Agency (OWASP LLM06):** `place_order` is never exposed to the Genie LLM. Confirmation is code-enforced with a 5-minute single-use `confirmation_id` and mandatory second confirmation strictly above **Rs 2,000**.
- **Admin Separation:** `POST /api/lab/red-team` and `GET /api/eval/latest` require `X-Admin-Key` verified with `secrets.compare_digest` (`401` on missing/wrong key). UI isolates them at `/admin` and never embeds `ADMIN_KEY` in frontend bundles or `VITE_*`.
- **Supabase Pooler Safety:** Runtime uses IPv4 Transaction Pooler (`:6543`) with `prepare_threshold=None`, `pool_pre_ping=True`, and auto-applied `sslmode=require`; Alembic uses `:5432` (`DATABASE_URL_UNPOOLED`); `/health` never touches the DB.
- **Serverless Cold-Start Resilience:** Startup catalog load catches transient DB errors so `/health` always returns `200 OK`, and `_ensure_catalog(db)` retries lazily on the first DB query.

## Trade-Offs
| Decision | Why | Cost |
|---|---|---|
| Unified monolith | One deploy, one rule layer, easy walkthrough | Parts cannot scale independently |
| Code-controlled ordering, LLM for understanding | Deterministic safety, reproducible evals | Less free-form ordering |
| Opaque hashed tokens + optional OAuth 2.0 PKCE | Revocable bearer auth for automated graders + browser connect | DB lookup per request |
| Gemini `3.5-flash-lite` → Groq `qwen3.8-27b` → labeled fallback | Free-tier speed + resilience with `thoughtSignature` preservation | Higher p95 when free-tier retries fire |
| In-memory sliding-window rate limiter | Zero extra infrastructure | Moves to Redis when horizontally scaled |
| Residual MCP risk | Over MCP, an external assistant could pass `confirm_high_value=true` itself | Future fix: out-of-band push/web approval |

## Future Roadmap: Multi-Restaurant Checkout
Deferred to preserve single-restaurant `place_order` compatibility for automated grading:
- `checkouts (id, user_id, grand_total, confirmation_id)` → multiple `orders (checkout_id, restaurant_id, subtotal, status, eta_minutes)`.
- Single atomic transaction with combined Rs 2,000 guard, per-item allergen/diet checks, per-restaurant open check, and per-sub-order cancellation.
- Split-settlement ledger (integer paise): `checkout_id | order_id | restaurant_id | gross_paise | commission_paise | payable_paise | status`.
