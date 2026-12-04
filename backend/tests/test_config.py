"""Settings helpers."""

from app.config import Settings, normalize_database_url


def test_neon_url_is_normalized_for_asyncpg():
    url = "postgresql://user:pw@ep-x.eu-central-1.aws.neon.tech/neondb?sslmode=require&channel_binding=require"
    assert (
        normalize_database_url(url) == "postgresql+asyncpg://user:pw@ep-x.eu-central-1.aws.neon.tech/neondb?ssl=require"
    )
    assert normalize_database_url("postgres://u:p@h/db") == "postgresql+asyncpg://u:p@h/db"
    assert normalize_database_url("postgresql://u:p@h/db?application_name=x") == (
        "postgresql+asyncpg://u:p@h/db?application_name=x"
    )
    assert normalize_database_url("sqlite+aiosqlite:///./x.db") == "sqlite+aiosqlite:///./x.db"


def test_cors_origins_are_split():
    settings = Settings(cors_origins="https://a.example, https://b.example,")
    assert settings.cors_origin_list == ["https://a.example", "https://b.example"]
