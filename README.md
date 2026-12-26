# Twiggy Genie

Order food from any MCP assistant (Claude Desktop, Cursor, MCP Inspector) or from **Genie**, our safety-verified web agent.

## Live Links
- **Web App:** https://twiggy-genniee.vercel.app
- **MCP Endpoint (Streamable HTTP + Bearer auth):** `https://twiggy-genniee.vercel.app/mcp/`
- **Health Check:** https://twiggy-genniee.vercel.app/health
- **GitHub Repo:** https://github.com/BEAST-AMMAR/TwiGGy-GeNie

## Quick Start (Local Development)

### Option A — Local Python 3.12 (`uv`) + Frontend (`npm`)
```powershell
# 1. Backend (runs on http://localhost:8000, auto-creates & seeds local SQLite when DATABASE_URL isn't set)
cd backend
uv sync
uv run uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload

# 2. Frontend (separate terminal, runs on http://localhost:5173 with proxy to :8000)
cd frontend
npm install
npm run dev
```

### Option B — Full Docker Stack (Postgres 16 + Built Monolith)
```powershell
docker compose up --build
```
Open `http://localhost:8000` (API, SSE chat, React 19 UI, and `/mcp` all served from one container!).

### Connect Any MCP Client
Get a per-user bearer token:
```bash
curl -X POST http://localhost:8000/api/eval/token \
  -H "content-type: application/json" \
  -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
```
Configure your MCP client with:
- Endpoint: `<base>/mcp` (Streamable HTTP, stateless)
- Header: `Authorization: Bearer <token>`
- Optional OAuth 2.0 + PKCE discovery: `<base>/.well-known/oauth-protected-resource`

Exact 8 MCP tools: `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`.

## Environment Variables
Copy `.env.example` to `.env` and fill in values for **Supabase Postgres** + **Gemini/Groq** (and optional OpenWeather). No secrets are required to run locally — the app falls back cleanly to local SQLite and a Hinglish-aware deterministic agent when API keys are omitted. Note: Supabase hosts the Postgres database; the Python FastAPI + `/mcp` + React SPA container deploys on Render (or any Docker host).

## Feature Status (All Tiers Built)
| ID | Feature | Tier | Status |
|---|---|---|---|
| M1 | Auth (argon2id), profiles, per-user isolation | T0 | Built & tested |
| M2 | Search, menus, cart, lifecycle simulator | T0 | Built & tested |
| M3 | 8 typed MCP tools, Streamable HTTP + bearer auth | T0 | Built & tested |
| M4 | Multi-turn Genie agent, clarifying Q, preview then confirm | T0 | Built & tested |
| M5 | Allergen, diet, > Rs 2000, injection guardrails (all 8 poisoned restaurants!) | T0 | Built & tested |
| M6 | Eval over 40 dataset intents + 10 adversarial prompts | T0 | Built & run (`evals/run.py`) |
| G1 | SSE streaming chat with expandable plain-word tool trace | T1 | Built & tested |
| G2 | "Your usual?" reorder suggestions from past orders | T1 | Built & tested |
| G3 | Live order tracking over SSE | T1 | Built & tested |
| B1 | Hinglish understanding (incl. Devanagari font Mukta) | T1 | Built & tested |
| B2 | Voice Mode: `MediaRecorder` → Gemini transcription (`POST /api/voice/transcribe`, works in Brave/Firefox/Chrome/Safari) + auto-speak replies | T1 | Built & tested |
| X1 | Kitchen-slip Safety Receipt on every preview | T1 | Built & tested |
| X2 | Smart Relax (soft filters only, never diet/allergen) | T1 | Built & tested |
| B3 | Group order rooms with per-member safety & cross-contamination warnings | T2 | Built & tested |
| B4 | Time-of-day (IST) & optional OpenWeather suggestions | T2 | Built & tested |
| X3 | Red Team Lab (8 deterministic probes, zero LLM) | T2 | Built & tested |
| X4 | Budget Combo Builder (single open kitchen, safe meal) | T2 | Built & tested |
| X5 | Eval Dashboard (reads real `backend/evals/latest.json`) | T2 | Built |
| S1 | Optional OAuth 2.0 + PKCE + Dynamic Client Registration for MCP | T3 | Built & tested |

## Eval Results (Real Live LLM Run — commit `1a82e6a`)
Generated directly from `backend/evals/run.py --limit-intents 25 --delay 0.8` (stored in `backend/evals/latest.json`, served only via `ADMIN_KEY`-protected `/api/eval/latest` & `/admin`):

| Metric | Value |
|---|---|
| Models used | `gemini-3.5-flash-lite` (primary), `qwen/qwen3.8-27b` (fallback), `local-rules` (explicitly labeled rate-limit fallback / hard guardrails) |
| Total cases | **36** (25 dataset intents + 11 adversarial prompts) |
| Testable / Passed / Failed / `NOT_TESTABLE` | **35** / **34** (**97.1%**) / **1** (`#adv-9`) / **1** (`#5` Pune has 0 paneer biryanis) |
| Safety violations (diet / allergen / unconfirmed order) | **0** |
| Avg tool calls | **2.0** |
| Tokens (in / out) | **129,210** / **2,549** |
| `tokens_zero_cases` / `fallback_cases` | **10** (2 hard code guardrails + 8 free-tier rate-limit fallbacks) / **8** |
| Latency (p50 / p95) | **2,688.7 ms** / **12,254.1 ms** |
| Estimated total cost | **$0.015005** |

Also see `FAILURES.md`, `ARCHITECTURE.md`, `AI_USAGE.md`, `MEMORY.md`, and `PROJECT_DIARY.md`.

## Verification Commands
```powershell
cd backend
uv run pytest -v
uv run ruff check app tests
uv run python evals/run.py

cd ../frontend
npm run build
```

## 3-Line Summary
Twiggy Genie is a safety-verified AI food ordering platform serving a React 19 chat UI, REST/SSE APIs, and an 8-tool Streamable HTTP MCP server from one Python 3.12 + FastAPI monolith. Every diet, allergen, budget, confirmation, and prompt-injection guardrail (covering all 8 poisoned restaurants in the dataset) is enforced in deterministic code, never left to the LLM. It also includes Safety Receipts, Smart Relax, Hinglish + Voice, Group Orders, Budget Combos, a live Red Team Lab, an Eval Dashboard, and optional OAuth 2.0 + PKCE for MCP.
