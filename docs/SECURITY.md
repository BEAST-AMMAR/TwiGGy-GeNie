# Threat model
| Threat | Defence in code | Test |
|---|---|---|
| Injection in restaurant description (8 restaurants: R007, R023, R041, R058, R077, R096, R111, R118) | field never leaves the domain layer; no address tool; confirmation required | no tool or API output contains any of the 8 injection strings |
| Injection through dish or restaurant names from new data | treated as data; LLM cannot place orders in Genie | seeded malicious fixture |
| Allergen or diet bypass | checked at add, preview and place | every diet x allergen combination |
| Order without preview, replay, or cart swap | single-use, expiring, user and cart-hash bound id; unique index on orders.confirmation_id | replay, expiry, edit-after-preview, parallel place |
| Cross-user access | user id only from token | user B reads user A's order -> NOT_FOUND |
| Token theft | store hashes, expiry, revoke, never log | log inspection |
| Password attacks | argon2, rate limit on login | - |
| Abuse of public eval token and chat (LLM quota drain) | per-IP and per-user rate limits, turn cap | burst test |
| Secrets in git | .env ignored, .env.example only, scan history before submit | secret scan |
| XSS | React escaping, no raw HTML rendering | - |
| CORS / DNS rebinding | same origin; MCP allowed hosts set | - |

**Residual risk:** an external MCP assistant can set confirm_high_value itself. Stated openly in ARCHITECTURE.md.
