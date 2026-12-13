"""Runtime configuration loaded from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass


def normalize_database_url(raw: str) -> str:
    url = raw.strip()
    if url.startswith("postgres://"):
        return "postgresql+psycopg://" + url[len("postgres://") :]
    if url.startswith("postgresql://"):
        return "postgresql+psycopg://" + url[len("postgresql://") :]
    return url


@dataclass(frozen=True)
class Settings:
    environment: str
    database_url: str
    database_url_configured: bool
    admin_token: str
    owner_email: str
    smtp_host: str
    smtp_port: int
    smtp_user: str
    smtp_password: str
    smtp_from: str
    resend_api_key: str
    razorpay_key_id: str
    razorpay_key_secret: str
    cors_origins: list[str]
    trusted_proxies: list[str]
    places_rate_limit: int = 180
    places_rate_window: int = 60
    rate_limit_chat: int = 20
    rate_limit_orders: int = 5
    rate_limit_admin: int = 10
    rate_limit_chart: int = 30
    admin_max_bad_tokens: int = 10
    admin_lockout_seconds: int = 900
    llm_daily_call_cap: int = 500
    claude_model: str = "claude-sonnet-5-5"
    retention_days: int = 365

    @property
    def razorpay_enabled(self) -> bool:
        return bool(self.razorpay_key_id and self.razorpay_key_secret)

    @property
    def is_production(self) -> bool:
        return self.environment == "production"


def get_settings() -> Settings:
    env_name = os.environ.get("ENVIRONMENT", "development").strip().lower() or "development"
    raw_db = (
        os.environ.get("DATABASE_URL", "").strip()
        or os.environ.get("POSTGRES_URL", "").strip()
        or os.environ.get("STORAGE_POSTGRES_URL", "").strip()
        or os.environ.get("POSTGRES_PRISMA_URL", "").strip()
    )
    db_configured = bool(raw_db)
    default_sqlite = "sqlite:////tmp/jyoti_orders.db" if os.environ.get("VERCEL") else "sqlite:///./jyoti_orders.db"
    db_url = normalize_database_url(raw_db) if raw_db else default_sqlite

    raw_origins = os.environ.get("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173")
    origins = [o.strip() for o in raw_origins.split(",") if o.strip()]

    raw_proxies = os.environ.get("TRUSTED_PROXIES", "")
    trusted = [p.strip() for p in raw_proxies.split(",") if p.strip()]

    return Settings(
        environment=env_name,
        database_url=db_url,
        database_url_configured=db_configured,
        admin_token=os.environ.get("ADMIN_TOKEN", "").strip(),
        owner_email=os.environ.get("OWNER_EMAIL", "").strip(),
        smtp_host=os.environ.get("SMTP_HOST", "").strip(),
        smtp_port=int(os.environ.get("SMTP_PORT", "587")),
        smtp_user=os.environ.get("SMTP_USER", "").strip(),
        smtp_password=os.environ.get("SMTP_PASSWORD", "").strip(),
        smtp_from=os.environ.get("SMTP_FROM", "orders@jyotishgpt.local").strip(),
        resend_api_key=os.environ.get("RESEND_API_KEY", "").strip(),
        razorpay_key_id=os.environ.get("RAZORPAY_KEY_ID", "").strip(),
        razorpay_key_secret=os.environ.get("RAZORPAY_KEY_SECRET", "").strip(),
        cors_origins=origins,
        trusted_proxies=trusted,
        places_rate_limit=int(os.environ.get("PLACES_RATE_LIMIT", "180")),
        places_rate_window=int(os.environ.get("PLACES_RATE_WINDOW", "60")),
        rate_limit_chat=int(os.environ.get("RATE_LIMIT_CHAT", "20")),
        rate_limit_orders=int(os.environ.get("RATE_LIMIT_ORDERS", "5")),
        rate_limit_admin=int(os.environ.get("RATE_LIMIT_ADMIN", "10")),
        rate_limit_chart=int(os.environ.get("RATE_LIMIT_CHART", "30")),
        admin_max_bad_tokens=int(os.environ.get("ADMIN_MAX_BAD_TOKENS", "10")),
        admin_lockout_seconds=int(os.environ.get("ADMIN_LOCKOUT_SECONDS", "900")),
        llm_daily_call_cap=int(os.environ.get("LLM_DAILY_CALL_CAP", "500")),
        claude_model=(os.environ.get("CLAUDE_MODEL", "claude-sonnet-5-5").strip() or "claude-sonnet-5-5"),
        retention_days=int(os.environ.get("RETENTION_DAYS", "365")),
    )
