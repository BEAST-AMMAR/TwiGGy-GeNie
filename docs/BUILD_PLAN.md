# Build plan
Each step ends with: tests pass, commit, short explanation, 2-3 questions for Ammar to answer.
| # | Step | Gate |
|---|---|---|
| 0 | New public repo, docs, .gitignore, .env.example | no secrets |
| 1 | MCP spike + hello deploy (Render + Neon) | Inspector calls a tool on live URL |
| 2 | Schema, seed, domain rules | row counts 120 / 3000; unit tests |
| 3 | Auth, profile, eval token | isolation test |
| 4 | Commerce API + simulator | full order lifecycle |
| 5 | All 8 MCP tools | full flow on live from Inspector |
| 6 | Guardrail red-team tests | all pass |
| 7 | Agent + provider adapter | multi-turn flows |
| 8 | UI | order from phone, incognito |
| 9 | Evals, fix failures, rerun | report committed |
| 10 | T1, then T2 if stable | gate per feature |
| 11 | README, ARCHITECTURE update, secret scan, clean-clone test | checklist |

Feature freeze tonight (26 Dec); 27 Dec morning is for testing and walkthrough practice. Hard deadline 27 Dec 11:59 PM IST.
If behind, cut T3, then T2, then T1. Never cut M items or tests for M5.

## Submission checklist
Public repo created after 21 Dec; live link works in incognito and stays up till 31 Jan; no secrets in history; README (setup, .env.example, test logins, feature status, AI usage); ARCHITECTURE.md; exact tool names; 3-line summary (max 600 characters).
