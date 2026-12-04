"""Application settings, read from environment variables (or a local .env file)."""

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

APP_DIR = Path(__file__).resolve().parent


def normalize_database_url(url: str) -> str:
    """Turn a plain Postgres URL (as hosting providers give it) into an asyncpg URL.

    Neon and most hosts hand out ``postgresql://...?sslmode=require&channel_binding=require``.
    SQLAlchemy needs the ``postgresql+asyncpg://`` scheme, and asyncpg expects ``ssl=require``
    instead of libpq's ``sslmode`` / ``channel_binding`` options.
    """
    if url.startswith("postgres://"):
        url = "postgresql://" + url.removeprefix("postgres://")
    if url.startswith("postgresql://"):
        url = "postgresql+asyncpg://" + url.removeprefix("postgresql://")

    if url.startswith("postgresql+asyncpg://") and "?" in url:
        base, query = url.split("?", 1)
        params = [p for p in query.split("&") if not p.startswith(("sslmode=", "channel_binding="))]
        if "sslmode=require" in query:
            params.append("ssl=require")
        url = base + ("?" + "&".join(params) if params else "")
    return url


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # SQLite works out of the box for local dev; PostgreSQL in Docker, CI and production.
    database_url: str = "sqlite+aiosqlite:///./idp.db"
    db_pool: bool = True  # tests switch pooling off because every test gets a fresh event loop

    jwt_secret: str = "dev-only-secret-change-me-in-production"
    jwt_expire_minutes: int = 8 * 60
    bcrypt_rounds: int = 12

    cors_origins: str = "http://localhost:3000"
    cors_origin_regex: str = ""  # e.g. Vercel preview deployments

    # Local dev convenience: create tables and demo data on start. Production runs Alembic + seed in CI.
    auto_create_tables: bool = False
    seed_demo_data: bool = False

    # Optional live models. Without keys the app replays recorded responses (demo mode).
    gemini_api_key: str = ""
    openai_api_key: str = ""
    openai_base_url: str = "https://openrouter.ai/api/v1"
    live_daily_limit: int = 60  # protects a free-tier key on the public demo
    llm_timeout_seconds: float = 60.0

    recordings_dir: Path = APP_DIR / "recordings"
    samples_dir: Path = APP_DIR / "samples"
    max_upload_bytes: int = 4 * 1024 * 1024  # 4 MB, the same limit Camunda IDP uses

    @property
    def async_database_url(self) -> str:
        return normalize_database_url(self.database_url)

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


settings = Settings()
