# Reliability, failure and scaling register
Context: one app instance, free tiers, live until 31 Jan, 120 restaurants, 3000 dishes.
**NOW** = build before submission. **LATER** = document only; building it now adds risk without benefit.

## Database
| ID | Failure | Solution | When |
|---|---|---|---|
| D1 | Cold start: Neon suspends after 5 min idle | connect timeout 10s, pool_pre_ping, one retry for reads | NOW |
| D2 | Connection exhaustion or stale connections | pooled (-pooler) URL, small pool (5 + 5), pool_recycle, sessions closed per request; check driver prepared-statement settings with the pooler | NOW |
| D3 | Free compute used up (100 CU-hours per month per project) | no background DB polling; /health never touches the DB | NOW |
| D4 | DB connection held while waiting for the LLM | never keep a transaction open across LLM or network calls | NOW |
| D5 | Two place_order calls at once | one transaction, lock the confirmation row, unique orders.confirmation_id | NOW |
| D6 | Lost cart updates from app and MCP together | lock cart row, bump version; preview bound to cart hash | NOW |
| D7 | Slow queries, N+1 | indexes (city, cuisine, restaurant_id, user_id); join or batch loads | NOW |
| D8 | Half-run seed or migration | idempotent upsert seed in a transaction; Alembic; additive changes only | NOW |
| D9 | Data loss | catalogue reseeds from files; user data relies on Neon restore | LATER |

## Caching
| ID | Issue | Solution | When |
|---|---|---|---|
| C1 | Repeated catalogue reads | load the static catalogue into memory at startup, restart after reseed | NOW |
| C2 | Stale cache causing unsafe orders | never cache carts, confirmations, profiles; safety checks use current user data | NOW |
| C3 | One user's response served to another | Cache-Control: no-store on user APIs; long cache only on hashed frontend assets | NOW |
| C4 | Shared cache across instances | Redis | LATER |

## Load, overload and traffic
| ID | Issue | Solution | When |
|---|---|---|---|
| L1 | Request or LLM quota flood | per-token and per-IP rate limits, 429 + Retry-After; take client IP from the proxy header only as Render documents it | NOW |
| L2 | Rate limit blocks the evaluator | generous limits on eval token and MCP; strict limits on chat | NOW |
| L3 | Huge payloads | body limit, max message length, limit <= 20 results, qty cap 20, paginate menus | NOW |
| L4 | Slow upstream piles up requests | timeouts everywhere, cap concurrent LLM calls, fail fast with a clear message; no blocking calls inside async handlers | NOW |
| L5 | App asleep | ping /health every 10 min; UI shows "server waking" | NOW |
| L6 | Load balancing, multiple instances, failover, CDN | stateless app first, then platform load balancer; simulator already derives state from time; rate limits move to Redis | LATER |

## MCP
| ID | Failure | Solution | When |
|---|---|---|---|
| M1 | Sessions lost on restart or across instances | stateless_http=True | NOW |
| M2 | Deployed host rejected | set transport security allowed hosts; test on live URL first | NOW |
| M3 | Missing or bad token | 401 before any tool runs | NOW |
| M4 | LLM sends bad arguments | typed schemas, bounds, clear error naming the field and valid values | NOW |
| M5 | Stack trace leaks | catch all, return error code + message + request id | NOW |
| M6 | Client retries after timeout | place_order with an already used confirmation returns the same order; add_to_cart sets the quantity | NOW |
| M7 | Invented restaurant or dish ids | NOT_FOUND with a hint to search | NOW |
| M8 | SDK behaviour differs from expectation (2.x is new) | pin version, spike first, contract tests | NOW |

## API, agent and LLM
| ID | Failure | Solution | When |
|---|---|---|---|
| A1 | Invalid input, wrong types | Pydantic strict bounds, 422 with field errors | NOW |
| A2 | LLM 429, 5xx, timeout | backoff with jitter once, then fallback provider, then honest message | NOW |
| A3 | Tool loop or malformed tool call | max 6 calls, validate arguments, one repair attempt | NOW |
| A4 | Model claims an order that does not exist | order card rendered from the API result, not from model text | NOW |
| A5 | Long chats blow up tokens | keep last turns plus cart and profile state | NOW |
| A6 | SSE drops or is buffered | heartbeat, no-buffer headers, reconnect then fetch current state | NOW |
| A7 | Double click on Confirm | disable button; D5 protects the server | NOW |

## Logic traps
| ID | Trap | Rule | When |
|---|---|---|---|
| B1 | Server clock is UTC | convert to Asia/Kolkata for open hours | NOW |
| B2 | 18:00-02:00 crosses midnight | open if now >= start OR now < end | NOW |
| B3 | Restaurant closes or profile changes after preview | recheck everything at placement | NOW |
| B4 | Unknown allergen ("nuts", "lactose") | map known synonyms; otherwise reject and ask. Never ignore | NOW |
| B5 | Exactly Rs 2000 | confirmation needed only above 2000 | NOW |
| B6 | Cancel races the simulator | compute status inside the cancel transaction | NOW |

## Operations
| ID | Issue | Solution | When |
|---|---|---|---|
| O1 | Cannot debug live | structured logs: request id, tool, latency, error code; no tokens or passwords | NOW |
| O2 | Bad deploy | deploy from main only after tests; redeploy previous commit to roll back | NOW |
| O3 | Missing env var | fail at startup with its name | NOW |
| O4 | Outage goes unnoticed until 31 Jan | external uptime monitor with email alert | NOW |
| O5 | Eval users pile up | delete expired eval users and their data | LATER |

## Proof before submitting
Parallel place_order gives one order; retry returns it; expired and edited previews fail; 429 appears under a burst; app recovers after 10 idle minutes; LLM key removed still allows button ordering; bad MCP arguments give readable errors.
