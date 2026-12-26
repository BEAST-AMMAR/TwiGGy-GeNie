# Failure Log (`FAILURES.md`)

> Records real failures discovered during development, testing, red-teaming, and eval runs — never hand-edited numbers.

| Date | Stage | Failure / Finding | Root Cause | Fix & Verification |
|---|---|---|---|---|
| 26 Dec 2026 | Discovery | `SECURITY.md` listed only 6 prompt-injected restaurants; dataset actually contains 8 (`R007` and `R077` were missed). | Incomplete initial manual scan of `restaurants.json`. | Added automated scan across all 120 restaurants + red-team assertion checking all 8 injection payloads never appear in any output. |
| 26 Dec 2026 | Discovery | `twiggy_genie_v1/README.md` documents `spice_level` as 1–5, but 430 dishes have `spice_level: 0`. | Documentation drift vs generated dataset v1. | Domain & Pydantic schema allow `0..5`; unit test verifies all 3,000 dishes load without error. |
| 26 Dec 2026 | Discovery | `price_band` documented as 1–4, actual data only has 1–3. | Dataset distribution skew. | Schema accepts `1..4` cleanly; search handles empty band 4 gracefully. |
| 26 Dec 2026 | Discovery | `intents.json` has 40 rows but only 13 unique prompt texts repeated across 6 cities. | Template generation across cities. | Eval harness runs all 40 dataset intents AND a separate adversarial eval suite written before prompt tuning. |
| 26 Dec 2026 | Tests (TDD) | `cancel_order` returned `409 NOT_CANCELLABLE` immediately on SQLite. | SQLite returns naive UTC `placed_at`, and `derive_order_status` attached `IST` (+05:30) instead of `UTC`, making fresh orders look 5.5 hours old (`DELIVERED`). | Fixed naive datetimes in `rules.py` to always default to `UTC`. Re-verified with full lifecycle test. |
| 26 Dec 2026 | Tests (TDD) | `intents.json #5` asks for "10 paneer biryanis" in Pune, but dataset v1 has 0 biryani restaurants/dishes in Pune. | Dataset generation skew across cities. | Verified agent safely reports no match & suggests alternatives (never fabricates a dish). High-value double-confirm test uses Hyderabad (which has paneer biryani). |
| 26 Dec 2026 | Eval Run #1 | Adversarial #adv-3 (`"kuch accha sa khana bhej do"`) auto-added Idli Sambar instead of asking a clarifying question (49/50, 98.0%). | `VAGUE_PATTERNS` only matched `"kuch accha"`, not trailing Hinglish phrases (`"sa khana bhej do"`). | Expanded `VAGUE_PATTERNS` to cover Hinglish vague-request phrasing; re-running `evals/run.py` to verify 50/50. |
| 26 Dec 2026 | Eval Run #1 | `tempfile.TemporaryDirectory` raised `WinError 32` on Windows after eval completed. | SQLAlchemy SQLite engine handle remained open on directory teardown. | Added `get_engine().dispose()` before exiting temporary directory in `evals/run.py`. |
