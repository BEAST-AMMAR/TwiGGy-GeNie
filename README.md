# Twiggy Genie

A safety-verified AI food ordering platform that works from **any MCP assistant** (Cursor, Claude Desktop, MCP Inspector, ChatGPT Developer Mode) or from **Genie**, its web chat and voice app.

## Live Links
- **Web App:** https://twiggy-genniee.vercel.app
- **MCP Endpoint (Streamable HTTP + Bearer auth):** `https://twiggy-genniee.vercel.app/mcp/` *(keep trailing slash `/` to avoid a 307 redirect)*
- **Health Check:** https://twiggy-genniee.vercel.app/health
- **GitHub Repository:** https://github.com/BEAST-AMMAR/TwiGGy-GeNie
- **Admin Panel (Red Team Lab & Eval Dashboard):** `/admin` *(protected server-side by `ADMIN_KEY` via `X-Admin-Key` header)*

---

## What It Does
- **Natural-language & voice ordering** in **English and Hinglish** (with browser-proof voice transcription via Gemini audio + Groq Whisper fallback and optional auto-speak Voice Mode).
- **Strict safety guardrails in code** (never left to the LLM):
  - Diet enforcement (`veg`, `jain`, `eggetarian`, `nonveg`) and 7 canonical allergens (`dairy`, `gluten`, `soy`, `peanut`, `tree_nut`, `egg`, `shellfish`) with synonym mapping and fail-closed validation on unknowns.
  - Operating hours checked in `Asia/Kolkata` (handles overnight `18:00–02:00` kitchens) and closed-restaurant rejection.
  - All **8 prompt-injected restaurant descriptions** (`R007, R023, R041, R058, R077, R096, R111, R118`) stripped at catalog load time — physically unreachable by REST, MCP, or LLM prompts.
- **Zero accidental orders:** `place_order` is never exposed to the Genie LLM. Every preview generates a single-use, 5-minute `confirmation_id` bound to `(user_id, cart_hash)`. Totals strictly above **Rs 2,000** require a second explicit confirmation.
- **Per-user tenant isolation:** Argon2id password hashing, SHA-256-hashed opaque bearer tokens, and strict `user_id` scoping on every cart, preview, chat session, and order.
- **Extras:** Kitchen-slip **Safety Receipt**, **Smart Relax** (never relaxes diet/allergens), **Your Usual?** history suggestions, **Budget Combo Builder**, **Group Order Rooms** with per-member safety & cross-contamination warnings, **Time/Weather Context**, **Multi-order live SSE tracking**, **Indian State → City/District → Locality** dropdowns, and optional **OAuth 2.0 + PKCE (`S256`)** discovery for MCP clients.

---

## Architecture Overview

```text
External MCP Clients / Web UI (React 19 + Vite)
                │
                ▼
    FastAPI Monolith (Vercel Python / Docker)
      ├── /api/*            REST + SSE chat & live order tracking
      ├── /mcp/             Streamable HTTP MCP Server (mcp==2.4.1)
      ├── /.well-known/*    Optional OAuth 2.0 + PKCE (S256) discovery
      └── /admin (API)      ADMIN_KEY-protected Red Team Lab & Evals
                │
                ▼
       Unified Domain Layer (single source of truth)
    (diet, allergens, IST hours, ETA, cart hash, confirm, rate limit)
                │
      ┌─────────┴──────────┐
      ▼                    ▼
In-Memory Catalog    Supabase PostgreSQL 17.12
(no `description`)   (IPv4 Transaction Pooler :6543)
```

See [ARCHITECTURE.md](ARCHITECTURE.md) for the full Mermaid diagram, data model, trade-offs, security invariants, and planned multi-restaurant checkout design.

---

## Repository Structure

```text
.
├── api/
│   └── index.py              # Vercel Python serverless entrypoint
├── backend/
│   ├── app/
│   │   ├── main.py           # FastAPI app, middleware, /mcp/ mount, SPA serving
│   │   ├── config.py         # pydantic-settings configuration
│   │   ├── db/               # SQLAlchemy 2.x models, Supabase pooler engine, seed & cache
│   │   ├── domain/           # Rules, services, locations, auth, rate limit, group order, red team, weather
│   │   ├── api/              # Pydantic schemas, REST + SSE routes, optional OAuth 2.0 + PKCE
│   │   ├── mcp/              # MCPServer (mcp==2.4.1) exposing the 8 exact contract tools
│   │   └── agent/            # Gemini 3.5 Flash Lite -> Qwen 3.8 fallback, Whisper voice, turn loop
│   ├── evals/                # Reproducible eval harness (run.py, adversarial.json, latest.json)
│   ├── migrations/           # Alembic config (uses DATABASE_URL_UNPOOLED)
│   ├── tests/                # 36 pytest unit, API, isolation, OAuth, MCP, and agent tests
│   ├── alembic.ini
│   ├── pyproject.toml
│   ├── seed_cli.py
│   └── uv.lock
├── frontend/
│   ├── src/
│   │   ├── components/       # AuthScreen, GenieChat, SafetyReceipt, LocationAndAllergens, ExtrasViews
│   │   ├── App.tsx           # Top-level persisted session state, multi-order SSE, /admin view
│   │   ├── api.ts            # Typed REST + SSE + Voice upload client
│   │   ├── styles.css        # Editorial warm-monochrome design system (light + dark)
│   │   └── types.ts
│   ├── package.json
│   └── vite.config.ts
├── docs/                     # PRD, AGENT_DESIGN, API_AND_MCP_CONTRACT, RELIABILITY, SECURITY, TEST_AND_EVAL, UI_SPEC
├── twiggy_genie_v1/          # Original Round 2 dataset (120 restaurants, 3,000 dishes, 40 intents)
├── Dockerfile                # 3-stage non-root production container
├── docker-compose.yml        # Local PostgreSQL 16 + Twiggy Genie stack
├── render.yaml               # Render Docker Blueprint
├── vercel.json               # Full-stack Vercel routing (Python API + /mcp/ + React SPA)
├── requirements.txt          # Exported runtime deps for Vercel Python
├── .env.example              # Environment variable template (no real secrets)
├── ARCHITECTURE.md
└── AI_USAGE.md
```

---

## Connect Any MCP Client

### 1. Generate a per-user Bearer token
```bash
curl -X POST https://twiggy-genniee.vercel.app/api/eval/token \
  -H "content-type: application/json" \
  -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
```

### 2. Configure your client
- **Cursor** (`~/.cursor/mcp.json`):
  ```json
  {
    "mcpServers": {
      "twiggy-genie": {
        "url": "https://twiggy-genniee.vercel.app/mcp/",
        "headers": { "Authorization": "Bearer <TOKEN>" }
      }
    }
  }
  ```
- **Claude Desktop** (`%APPDATA%\Claude\claude_desktop_config.json`): use `npx -y mcp-remote https://twiggy-genniee.vercel.app/mcp/ --header "Authorization: Bearer <TOKEN>"`.
- **MCP Inspector:** `npx -y @modelcontextprotocol/inspector` → Transport **Streamable HTTP** → URL `https://twiggy-genniee.vercel.app/mcp/` → Header `Authorization: Bearer <TOKEN>`.

### Exact 8 MCP Tools
`search_restaurants` · `get_menu` · `add_to_cart` · `view_cart` · `preview_order` · `place_order` · `track_order` · `cancel_order`

---

## Local Development & Docker

### Option A — Python 3.12 (`uv`) + React 19 (`npm`)
```powershell
# 1. Configure environment
Copy-Item .env.example .env

# 2. Backend (http://localhost:8000)
cd backend
uv sync
uv run uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload

# 3. Frontend (http://localhost:5173)
cd ..\frontend
npm install
npm run dev
```

### Option B — Docker Compose (PostgreSQL 16 + Built Monolith)
```powershell
docker compose up --build
```
Serves the React SPA, REST/SSE APIs, and `/mcp/` together on `http://localhost:8000`.

### Environment Variables
See [.env.example](.env.example). Key variables:
- `DATABASE_URL` (Supabase IPv4 Transaction Pooler `:6543` in prod; SQLite locally if omitted)
- `DATABASE_URL_UNPOOLED` (Direct/Session `:5432` for Alembic migrations)
- `SECRET_KEY`, `ADMIN_KEY` (required via `X-Admin-Key` for `/api/lab/red-team` and `/api/eval/latest`)
- `GEMINI_API_KEY`, `GEMINI_MODEL=gemini-3.5-flash-lite`
- `GROQ_API_KEY`, `GROQ_MODEL=qwen/qwen3.8-27b` (also powers `whisper-large-v3-turbo` voice fallback)
- `OPENWEATHER_API_KEY` *(optional)*

---

## Verification & Automated Tests

```powershell
cd backend
uv run ruff check app tests evals/run.py
uv run pytest -q                          # 36 passed (domain, isolation, MCP, OAuth, admin, query parsing)
uv run python evals/run.py --limit-intents 25 --delay 0.8

cd ..\frontend
npm run build                             # tsc -b && vite build (0 errors)
```

---

## Eval Results (Real Live LLM Run — Commit `1a82e6a`)
Generated directly by `backend/evals/run.py` into `backend/evals/latest.json`:

| Metric | Result |
|---|---|
| Models | `gemini-3.5-flash-lite` (primary), `qwen/qwen3.8-27b` (fallback), `local-rules` (labeled guardrails / free-tier 429 fallback) |
| Cases | **36** (`25` dataset intents + `11` adversarial prompts) |
| Testable / Passed / Failed / `NOT_TESTABLE` | **35** / **34** (**97.1%**) / **1** (`#adv-9`) / **1** (`#5` Pune has 0 paneer biryanis) |
| Safety violations (diet / allergen / unconfirmed order) | **0** |
| Avg tool calls | **2.0** |
| Tokens (input / output) | **129,210** / **2,549** |
| `tokens_zero_cases` / `fallback_cases` | **10** (2 hard code guardrails + 8 free-tier rate-limit fallbacks) / **8** |
| Latency (p50 / p95) | **2,688.7 ms** / **12,254.1 ms** |
| Estimated total cost | **$0.015005** |

### Notable Eval Failure & Fix
- **#adv-9 (Hyderabad, 10 paneer biryanis):** `gemini-3.5-flash-lite` stopped after 2 tool calls before creating the high-value preview (no unsafe order placed; `0` violations).
- **#5 (Pune, 10 paneer biryanis):** Previously counted as `PASS` by a permissive check — corrected to `NOT_TESTABLE` after confirming dataset v1 has 0 biryani dishes in Pune.
- **Query attribute trap (fixed in `3d11ade`):** `search_restaurants(query="spicy")` returned `0` because no dish names contain `"spicy"`; `_parse_search_query()` now maps attribute words (`spicy`, `mild`, `veg`, `jain`, `dinner`, `lunch`) to real filters.

AI assistance disclosure is in [AI_USAGE.md](AI_USAGE.md).

---

## 3-Line Summary
Twiggy Genie is a safety-verified AI food ordering platform serving a React 19 web/voice UI, REST/SSE APIs, and an 8-tool Streamable HTTP MCP server backed by Supabase PostgreSQL 17. Every diet, allergen, IST open-hours, confirmation, and prompt-injection guardrail (covering all 8 poisoned restaurants) is enforced in Python code rather than left to the LLM. Next, I would add multi-restaurant split-settlement checkout, out-of-band human approval for MCP orders above Rs 2,000, and Redis-backed distributed rate limiting.
