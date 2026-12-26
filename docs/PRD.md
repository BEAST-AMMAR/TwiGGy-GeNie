# Product requirements

**User:** someone ordering food by chat, possibly with allergies or diet limits.
**Promise:** understand the request, never break a safety rule, never order without confirmation.

## Mandatory (counts only if working on the live link)
| ID | Requirement | Done when |
|---|---|---|
| M1 | Sign up, log in, profile (address, diet, allergens, budget) | two users cannot see each other's cart or order |
| M2 | Search (cuisine, veg, price, rating, ETA), menus, cart, lifecycle | closed restaurant rejected; ETA = prep + travel |
| M3 | 8 typed MCP tools, per-user bearer auth | full flow works in MCP Inspector and one assistant on live URL |
| M4 | Multi-turn agent, one clarifying question, preview then yes | "make it two" and "swap for less spicy" work |
| M5 | Allergen, diet, above Rs 2000, injection guardrails in code | red-team tests pass with the LLM removed |
| M6 | Eval over at least 25 intents | success, violations, tool calls, latency, cost in README |

## Good to have / Bonus / Our ideas
| ID | Feature | Source |
|---|---|---|
| G1 | Streaming reply with tool trace (UI architecture also requires it) | brief |
| G2 | "Your usual?" from past orders | brief |
| G3 | Live tracking in chat over SSE | brief |
| B1 | Hinglish | brief bonus |
| B2 | Voice in and out (browser Web Speech API; support varies by browser) | brief bonus |
| B3 | Group order by shared link, each member's diet and allergens checked | brief bonus |
| B4 | Time-of-day / weather suggestions | brief bonus |
| X1 | Safety Receipt on every preview | our idea |
| X2 | Smart Relax: which one of budget, time, cuisine to loosen (never diet/allergen) | our idea |
| X3 | Red Team Lab page | our idea |
| X4 | Budget combo builder | our idea |
| X5 | Eval dashboard | our idea |
| S1 | OAuth for MCP | stretch |

The brief shows "Bonus +30". We read it as one total, not per feature.

## Tiers and gates
T0 = M1-M6 + submission files. T1 = G1-G3, B1, B2, X1, X2. T2 = B3, B4, X3-X5. T3 = S1.
A tier starts only when the previous one passes on the live URL. A broken extra is removed or labelled, never left half working.

## Dataset edge cases that must behave well
- No "Spice House 7" exists: say so, suggest real options.
- No soy-free veg dish in Chinese restaurants: say so, offer another cuisine. Never relax the allergen.
- "make it two" with empty cart: ask what.
- "something nice": ask one question.
