# Architecture — Twiggy Genie

## Shape: One Deployable Monolith
```mermaid
flowchart LR
  EXT["Claude Desktop / Cursor / Inspector"] -->|"Streamable HTTP + Bearer / OAuth PKCE"| MCP["/mcp (MCPServer 2.4.1)"]
  UI["React 19 + Vite (Editorial UI)"] -->|"REST + SSE"| API["FastAPI REST"]
  UI -->|"SSE chat + trace"| AG["Genie Agent"]
  AG --> LLM["Gemini primary / Groq fallback / Local rules"]
  AG --> DOM["Domain Services + Guardrails"]
  MCP --> DOM
  API --> DOM
  DOM --> CACHE["In-memory Static Catalog (no description field!)"]
  DOM --> DB["Postgres (Supabase / Docker) or SQLite local"]
  SIM["Time-derived Order Simulator"] --> DB
```

**Core Rule:** REST and MCP are ultra-thin adapters. Every business, diet, allergen, budget, confirmation, ETA, and isolation rule lives **once** in `backend/app/domain/`.

## Repository Layout
```
backend/
  app/
    main.py            # FastAPI monolith, lifespan, CORS, security headers, /mcp mount, SPA
    config.py          # pydantic-settings config
    db/                # SQLAlchemy 2.x models, Supabase-pooler-aware engine, idempotent seed + cache
    domain/            # rules, services, security (argon2id + SHA-256 tokens), rate_limit, group_order, red_team, weather
    api/               # schemas, REST + SSE routes, optional OAuth 2.0 + PKCE (T3/S1)
    mcp/               # MCPServer (mcp==2.4.1) exposing the exact 8 contract tools
    agent/             # Gemini/Groq adapters + code-controlled turn loop + Hinglish fallback
  migrations/          # Alembic env (uses DATABASE_URL_UNPOOLED for Supabase direct migrations)
  evals/               # 40 dataset intents + 10 adversarial prompts -> latest.json
  tests/               # 32+ pytest unit, integration, isolation, OAuth, MCP & agent tests
frontend/
  src/                 # React 19 + TypeScript + Vite (Newsreader / Mukta / JetBrains Mono)
docs/                  # PRD, AGENT_DESIGN, API_AND_MCP_CONTRACT, RELIABILITY, SECURITY (updated: 8 injections!), TEST_AND_EVAL, UI_SPEC
Dockerfile             # 3-stage non-root build (Node 22 -> uv Python 3.12 -> slim runtime)
docker-compose.yml     # Local Postgres 16 + Twiggy Genie app
render.yaml            # Render Blueprint
MEMORY.md              # Persistent project context from discovery to closeout
PROJECT_DIARY.md       # Step-by-step engineering rationale and tool decisions
FAILURES.md            # Real failures caught & fixed (never hand-edited)
```

## Security & Reliability Highlights
- **8 Poisoned Restaurants Isolated at Load Time:** `CachedRestaurant` deliberately omits `description` (`R007, R023, R041, R058, R077, R096, R111, R118`), making indirect prompt injection physically impossible to leak.
- **No Excessive Agency (OWASP LLM06):** `place_order` is never exposed to the Genie LLM. Confirmation is code-enforced with a 5-min single-use random `confirmation_id`, cart-hash binding, and mandatory second confirmation strictly above Rs 2000.
- **Supabase Postgres Safety:** Runtime uses Supabase Transaction Pooler (port `6543`) with `prepare_threshold=None`, `pool_pre_ping=True`, and auto-applied `sslmode=require`; Alembic migrations use Direct/Session URL (port `5432`); `/health` never touches the DB. Plain `postgres://` / `postgresql://` URLs are auto-normalized to `postgresql+psycopg://`.
- **Clock Safety:** Open hours evaluated in `Asia/Kolkata` (handles overnight `18:00-02:00`); naive DB timestamps normalized strictly to `UTC`.
- **Admin Separation:** `POST /api/lab/red-team` and `GET /api/eval/latest` require `X-Admin-Key` verified with `secrets.compare_digest` (`401` on missing/wrong key). UI isolates them under `/admin` and never stores `ADMIN_KEY` in frontend code or `VITE_*`.
- **Residual Risk (Documented):** Over MCP, an external assistant could pass `confirm_high_value=true` itself because the protocol cannot cryptographically prove a human clicked yes. Future fix: out-of-band push/web approval link.

## Future Roadmap: Multi-Restaurant Checkout (Issue #6)
Kept separate from Round 2 to preserve single-restaurant `place_order` compatibility for automated hidden tests:
- **Data Model:** `checkouts (id, user_id, grand_total, confirmation_id)` → multiple `orders (checkout_id, restaurant_id, subtotal, status, eta_minutes)`.
- **Rules:** Cart grouped per restaurant; preview shows per-restaurant subtotals + grand total; single explicit yes creates all sub-orders atomically inside one DB transaction; allergen/diet checked per item, open status per restaurant, budget & Rs 2,000 guard against combined grand total; cancel per sub-order.
- **Settlement Ledger (integer paise, no real payments in hackathon):**
  `checkout_id | order_id | restaurant_id | gross_paise | commission_paise | payable_paise | status` (reverses only the cancelled sub-order's payable amount).
