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


def _int_env(name: str, default: int) -> int:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        return default


@dataclass(frozen=True)
class Settings:
    environment: str
    database_url: str
    database_url_configured: bool
    redis_url: str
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
    max_messages_per_session: int = 40
    admin_max_bad_tokens: int = 10
    admin_lockout_seconds: int = 900
    llm_daily_call_cap: int = 500
    llm_mode: str = "context"
    guard_mode: str = "keyword"
    guard_model: str = ""
    llm_provider_order: tuple[str, ...] = ("gemini", "groq", "openrouter", "ollama", "anthropic")
    gemini_api_key: str = ""
    gemini_model: str = ""
    groq_api_key: str = ""
    groq_model: str = ""
    openrouter_api_key: str = ""
    openrouter_model: str = ""
    ollama_base_url: str = ""
    ollama_model: str = ""
    anthropic_api_key: str = ""
    claude_model: str = ""
    gemini_daily_cap: int = 500
    groq_daily_cap: int = 500
    openrouter_daily_cap: int = 500
    ollama_daily_cap: int = 5000
    anthropic_daily_cap: int = 500
    retention_days: int = 365

    @property
    def razorpay_enabled(self) -> bool:
        return bool(self.razorpay_key_id and self.razorpay_key_secret)

    @property
    def is_production(self) -> bool:
        return self.environment == "production"

    def provider_daily_cap(self, provider_id: str) -> int:
        mapping = {
            "gemini": self.gemini_daily_cap,
            "groq": self.groq_daily_cap,
            "openrouter": self.openrouter_daily_cap,
            "ollama": self.ollama_daily_cap,
            "anthropic": self.anthropic_daily_cap,
        }
        return mapping.get(provider_id, self.llm_daily_call_cap)


def get_settings() -> Settings:
    env_name = os.environ.get("ENVIRONMENT", "development").strip().lower() or "development"
    raw_db = os.environ.get("DATABASE_URL", "").strip()
    db_configured = bool(raw_db)
    db_url = normalize_database_url(raw_db) if raw_db else "sqlite:///./jyoti_orders.db"

    raw_origins = os.environ.get("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173")
    origins = [o.strip() for o in raw_origins.split(",") if o.strip()]

    raw_proxies = os.environ.get("TRUSTED_PROXIES", "")
    trusted = [p.strip() for p in raw_proxies.split(",") if p.strip()]

    raw_order = os.environ.get("LLM_PROVIDER_ORDER", "gemini,groq,openrouter,ollama,anthropic")
    provider_order = tuple(p.strip().lower() for p in raw_order.split(",") if p.strip())
    if not provider_order:
        provider_order = ("gemini", "groq", "openrouter", "ollama", "anthropic")

    default_daily_cap = _int_env("LLM_DAILY_CALL_CAP", 500)
    raw_mode = os.environ.get("LLM_MODE", "context").strip().lower()
    llm_mode = raw_mode if raw_mode in ("context", "tools") else "context"

    raw_guard = os.environ.get("GUARD_MODE", "keyword").strip().lower()
    guard_mode = raw_guard if raw_guard in ("keyword", "llm") else "keyword"

    return Settings(
        environment=env_name,
        database_url=db_url,
        database_url_configured=db_configured,
        redis_url=os.environ.get("REDIS_URL", "").strip(),
        admin_token=os.environ.get("ADMIN_TOKEN", "").strip(),
        owner_email=os.environ.get("OWNER_EMAIL", "").strip(),
        smtp_host=os.environ.get("SMTP_HOST", "").strip(),
        smtp_port=_int_env("SMTP_PORT", 587),
        smtp_user=os.environ.get("SMTP_USER", "").strip(),
        smtp_password=os.environ.get("SMTP_PASSWORD", "").strip(),
        smtp_from=os.environ.get("SMTP_FROM", "orders@jyotishgpt.local").strip(),
        resend_api_key=os.environ.get("RESEND_API_KEY", "").strip(),
        razorpay_key_id=os.environ.get("RAZORPAY_KEY_ID", "").strip(),
        razorpay_key_secret=os.environ.get("RAZORPAY_KEY_SECRET", "").strip(),
        cors_origins=origins,
        trusted_proxies=trusted,
        places_rate_limit=_int_env("PLACES_RATE_LIMIT", 180),
        places_rate_window=_int_env("PLACES_RATE_WINDOW", 60),
        rate_limit_chat=_int_env("RATE_LIMIT_CHAT", 20),
        rate_limit_orders=_int_env("RATE_LIMIT_ORDERS", 5),
        rate_limit_admin=_int_env("RATE_LIMIT_ADMIN", 10),
        rate_limit_chart=_int_env("RATE_LIMIT_CHART", 30),
        max_messages_per_session=_int_env("MAX_MESSAGES_PER_SESSION", 40),
        admin_max_bad_tokens=_int_env("ADMIN_MAX_BAD_TOKENS", 10),
        admin_lockout_seconds=_int_env("ADMIN_LOCKOUT_SECONDS", 900),
        llm_daily_call_cap=default_daily_cap,
        llm_mode=llm_mode,
        guard_mode=guard_mode,
        guard_model=os.environ.get("GUARD_MODEL", "").strip(),
        llm_provider_order=provider_order,
        gemini_api_key=os.environ.get("GEMINI_API_KEY", "").strip(),
        gemini_model=os.environ.get("GEMINI_MODEL", "").strip(),
        groq_api_key=os.environ.get("GROQ_API_KEY", "").strip(),
        groq_model=os.environ.get("GROQ_MODEL", "").strip(),
        openrouter_api_key=os.environ.get("OPENROUTER_API_KEY", "").strip(),
        openrouter_model=os.environ.get("OPENROUTER_MODEL", "").strip(),
        ollama_base_url=os.environ.get("OLLAMA_BASE_URL", "").strip(),
        ollama_model=os.environ.get("OLLAMA_MODEL", "").strip(),
        anthropic_api_key=os.environ.get("ANTHROPIC_API_KEY", "").strip(),
        claude_model=os.environ.get("CLAUDE_MODEL", "").strip(),
        gemini_daily_cap=_int_env("GEMINI_DAILY_CAP", default_daily_cap),
        groq_daily_cap=_int_env("GROQ_DAILY_CAP", default_daily_cap),
        openrouter_daily_cap=_int_env("OPENROUTER_DAILY_CAP", default_daily_cap),
        ollama_daily_cap=_int_env("OLLAMA_DAILY_CAP", 5000),
        anthropic_daily_cap=_int_env("ANTHROPIC_DAILY_CAP", default_daily_cap),
        retention_days=_int_env("RETENTION_DAYS", 365),
    )
