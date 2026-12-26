"""Standalone idempotent CLI to seed restaurants and dishes into the configured DB."""

from __future__ import annotations

from app.db.seed import seed_database
from app.db.session import init_db, session_scope


def main() -> None:
    init_db(create_tables=True)
    with session_scope() as db:
        r_cnt, d_cnt = seed_database(db)
    print(f"Seeded {r_cnt} restaurants and {d_cnt} dishes.")


if __name__ == "__main__":
    main()
