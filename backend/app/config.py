"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(REPO_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    environment: Literal["development", "test", "production"] = "development"
    port: int = Field(default=8000, ge=1, le=65535)

    # Database — runtime uses Supabase Transaction Pooler (port 6543); migrations use Direct/Session (port 5432).
    database_url: str = "sqlite:///./twiggy_genie_local.db"
    database_url_unpooled: str | None = None

    # Security & tokens
    secret_key: str = "dev-only-secret-change-in-production-32bytes-min"
    admin_key: str = ""  # Required via X-Admin-Key header for /api/lab/* and /api/eval/latest
    token_ttl_hours: int = Field(default=24, ge=1, le=720)
    eval_token_ttl_hours: int = Field(default=24, ge=1, le=168)
    session_cookie_secure: bool = False

    # Hosts, CORS, MCP OAuth
    allowed_hosts: str = "localhost,127.0.0.1,testserver"
    cors_origins: str = "http://localhost:5173,http://localhost:8000"
    mcp_oauth_enabled: bool = True
    public_base_url: str = "http://localhost:8000"

    # LLM providers (optional locally — deterministic fallback works without keys)
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"
    groq_api_key: str = ""
    groq_model: str = "qwen/qwen3.8-27b"
    llm_timeout_seconds: float = Field(default=20.0, gt=0, le=120)

    # Optional weather API (T2/B4)
    openweather_api_key: str = ""

    # Dataset path
    dataset_dir: str = str(REPO_ROOT / "twiggy_genie_v1")

    # Rate limits (requests per minute)
    rate_limit_eval_token_per_min: int = Field(default=60, ge=1)
    rate_limit_mcp_per_min: int = Field(default=180, ge=1)
    rate_limit_chat_per_min: int = Field(default=30, ge=1)
    rate_limit_auth_per_min: int = Field(default=20, ge=1)

    @property
    def allowed_hosts_list(self) -> list[str]:
        hosts = [h.strip() for h in self.allowed_hosts.split(",") if h.strip()]
        return hosts or ["localhost", "127.0.0.1"]

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def resolved_dataset_dir(self) -> Path:
        p = Path(self.dataset_dir)
        if not p.is_absolute():
            p = (REPO_ROOT / p).resolve()
        return p

    @property
    def is_postgres(self) -> bool:
        return self.database_url.startswith(("postgres://", "postgresql://", "postgresql+psycopg://"))


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
