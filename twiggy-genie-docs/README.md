# Twiggy Genie
Order food from any MCP assistant or from Genie, our web agent. **Status: planning. No application code yet.**

## Live links
- Web app: _TBD_  |  MCP endpoint: `<base>/mcp`

## Get a test token
```bash
curl -X POST <base>/api/eval/token -H "content-type: application/json" \
  -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
```
Use the returned token as `Authorization: Bearer <token>` on `/mcp`.

## Setup
_To be written and verified from a clean clone._ Env vars go in `.env.example`.

## Test logins
_TBD (demo accounts only, never real credentials)._

## Feature status
| ID | Feature | Type | Status on live |
|---|---|---|---|
| M1-M6 | See docs/PRD.md | Mandatory | Not started |
| G1-G3 | Trace, memory, live tracking | Good to have | Not started |
| B1-B4 | Hinglish, voice, group order, time/weather | Bonus | Not started |
| X1-X5 | Safety Receipt, Smart Relax, Red Team Lab, Combo Builder, Eval Dashboard | Our ideas | Not started |

## Eval results
_Filled only from a real `evals/run.py` run._

## AI usage
See AI_USAGE.md.
