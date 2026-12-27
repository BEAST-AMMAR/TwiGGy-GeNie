"""FastAPI monolith entrypoint serving REST API, SSE streams, MCP /mcp, and React SPA."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import func, select

from app.api.oauth import router as oauth_router
from app.api.routes import router as api_router
from app.config import REPO_ROOT, get_settings
from app.db.models import Restaurant
from app.db.seed import catalog_cache, seed_database
from app.db.session import init_db, session_scope
from app.domain.exceptions import DomainError
from app.mcp.server import build_mcp_asgi_app, build_mcp_server

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger("twiggy.app")


def create_app(*, database_url: str | None = None, auto_seed: bool = True) -> FastAPI:
    settings = get_settings()
    mcp_server = build_mcp_server()
    mcp_app = build_mcp_asgi_app(mcp_server)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        # Create tables cleanly on SQLite/local dev if Alembic wasn't run yet;
        # in Postgres production, Alembic manages schema migrations.
        url = database_url or settings.database_url
        create_tables = url.startswith("sqlite") or settings.environment == "development"
        init_db(url, create_tables=create_tables)
        try:
            with session_scope() as db:
                rest_count = db.scalar(select(func.count(Restaurant.id))) or 0
                if auto_seed and rest_count == 0:
                    r_cnt, d_cnt = seed_database(db)
                    logger.info("seeded catalog restaurants=%d dishes=%d", r_cnt, d_cnt)
                else:
                    catalog_cache.load_from_db(db)
                    logger.info(
                        "loaded catalog cache restaurants=%d dishes=%d",
                        len(catalog_cache.restaurants),
                        len(catalog_cache.dishes),
                    )
        except Exception as exc:
            # Keep /health alive even if a serverless cold start cannot reach the DB yet;
            # services._ensure_catalog(db) retries loading on the first DB-backed request.
            logger.warning("startup_catalog_load_deferred err=%s", type(exc).__name__)
        # Enter MCP session manager lifespan when mounted in FastAPI.
        async with mcp_server.session_manager.run():
            yield

    app = FastAPI(
        title="Twiggy Genie API",
        version="1.0.0",
        max_body_size=5 * 1024 * 1024,  # 5 MiB cap (allows short voice clips + JSON requests)
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def cache_and_security_headers(request: Request, call_next: Any) -> Any:
        response = await call_next(request)
        if request.url.path.startswith("/api/") or request.url.path.startswith("/mcp"):
            response.headers["Cache-Control"] = "no-store"
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        return response

    @app.exception_handler(DomainError)
    async def handle_domain_error(_request: Request, exc: DomainError) -> JSONResponse:
        headers = {}
        if exc.code == "RATE_LIMITED" and "retry_after" in exc.details:
            headers["Retry-After"] = str(exc.details["retry_after"])
        return JSONResponse(status_code=exc.status_code, content=exc.to_dict(), headers=headers)

    app.include_router(api_router)
    if settings.mcp_oauth_enabled:
        app.include_router(oauth_router)

    # Serve /mcp directly: rewrite it to the mounted "/mcp/" instead of a 307 redirect.
    @app.middleware("http")
    async def mcp_without_slash(request: Request, call_next: Any) -> Any:
        if request.scope["path"] == "/mcp":
            request.scope["path"] = "/mcp/"
        return await call_next(request)

    # Mount Streamable HTTP MCP endpoint at /mcp
    app.mount("/mcp", mcp_app)

    # Serve built React 19 SPA when frontend/dist exists (monolith deploy).
    frontend_dist = REPO_ROOT / "frontend" / "dist"
    if not frontend_dist.exists():
        frontend_dist = Path("/app/frontend/dist")
    if frontend_dist.exists() and hasattr(app, "frontend"):
        app.frontend("/", directory=str(frontend_dist))

    return app


app = create_app()
