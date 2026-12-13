"""SQLAlchemy database engine, models, cleanup job, and Postgres/SQLite checks."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Generator

from sqlalchemy import JSON, DateTime, Float, Integer, String, Text, create_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

from config import get_settings, normalize_database_url
from migrations import run_migrations


class Base(DeclarativeBase):
    pass


class Order(Base):
    __tablename__ = "orders"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    reference: Mapped[str] = mapped_column(String(24), nullable=False, default="")
    items: Mapped[list[dict]] = mapped_column(JSON, nullable=False)
    total: Mapped[int] = mapped_column(Integer, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    phone: Mapped[str] = mapped_column(String(32), nullable=False)
    email: Mapped[str] = mapped_column(String(160), nullable=False)
    address: Mapped[str] = mapped_column(Text, nullable=False)
    language: Mapped[str] = mapped_column(String(8), nullable=False, default="en")
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="new")
    razorpay_order_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    razorpay_payment_id: Mapped[str | None] = mapped_column(String(64), nullable=True, unique=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )


class PendingPayment(Base):
    __tablename__ = "pending_payments"

    razorpay_order_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    reference: Mapped[str] = mapped_column(String(24), nullable=False, default="")
    items: Mapped[list[dict]] = mapped_column(JSON, nullable=False)
    total: Mapped[int] = mapped_column(Integer, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    phone: Mapped[str] = mapped_column(String(32), nullable=False)
    email: Mapped[str] = mapped_column(String(160), nullable=False)
    address: Mapped[str] = mapped_column(Text, nullable=False)
    language: Mapped[str] = mapped_column(String(8), nullable=False, default="en")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )


class ProviderUsage(Base):
    __tablename__ = "provider_usage"

    id: Mapped[str] = mapped_column(String(96), primary_key=True)  # "{provider}:{YYYY-MM-DD}" or "{provider}:cooldown"
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    day: Mapped[str] = mapped_column(String(16), nullable=False, default="")
    count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    cooldown_until: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    last_error: Mapped[str] = mapped_column(String(120), nullable=False, default="")


class RateCounter(Base):
    __tablename__ = "rate_counters"

    key: Mapped[str] = mapped_column(String(192), primary_key=True)
    count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    window_start: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    expires_at: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)


_engines: dict[str, tuple] = {}


def validate_database_for_environment(environment: str, database_url: str, configured: bool) -> None:
    if environment == "production":
        if not configured or not database_url.strip():
            raise RuntimeError(
                "ENVIRONMENT=production requires DATABASE_URL to be set to a PostgreSQL URL."
            )
        if normalize_database_url(database_url).startswith("sqlite"):
            raise RuntimeError(
                "ENVIRONMENT=production refuses to run on SQLite. Provide a PostgreSQL DATABASE_URL."
            )


def get_session_factory(database_url: str | None = None) -> sessionmaker:
    cfg = get_settings()
    if database_url is None:
        validate_database_for_environment(cfg.environment, cfg.database_url, cfg.database_url_configured)
    url = normalize_database_url(database_url or cfg.database_url)
    if url not in _engines:
        connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
        engine = create_engine(url, connect_args=connect_args, pool_pre_ping=True, future=True)
        run_migrations(engine, Base.metadata)
        factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
        _engines[url] = (engine, factory)
    return _engines[url][1]


def init_db(database_url: str | None = None) -> None:
    get_session_factory(database_url)


def get_db() -> Generator[Session, None, None]:
    SessionLocal = get_session_factory()
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def cleanup_expired_orders(
    retention_days: int,
    database_url: str | None = None,
    now_utc: datetime | None = None,
) -> int:
    """Delete orders and stale pending payments older than retention_days."""
    if retention_days <= 0:
        return 0
    cutoff = (now_utc or datetime.now(timezone.utc)) - timedelta(days=retention_days)
    pending_cutoff = (now_utc or datetime.now(timezone.utc)) - timedelta(days=min(retention_days, 7))
    SessionLocal = get_session_factory(database_url)
    removed = 0
    with SessionLocal() as session:
        removed += session.query(Order).filter(Order.created_at < cutoff).delete(synchronize_session=False)
        removed += (
            session.query(PendingPayment)
            .filter(PendingPayment.created_at < pending_cutoff)
            .delete(synchronize_session=False)
        )
        session.commit()
    return removed
