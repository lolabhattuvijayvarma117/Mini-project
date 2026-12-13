"""Simple versioned schema migrations for SQLite and PostgreSQL."""

from __future__ import annotations

from datetime import datetime, timezone
import sys
from pathlib import Path

from sqlalchemy import Engine, MetaData, inspect, text


MIGRATIONS: list[tuple[int, str]] = [
    (1, "initial_orders_and_pending_payments"),
    (2, "order_reference_and_unique_payment_id"),
    (3, "shared_counters_and_provider_usage"),
]


def _ensure_migrations_table(conn) -> None:
    conn.execute(
        text(
            """
            CREATE TABLE IF NOT EXISTS schema_migrations (
                version INTEGER PRIMARY KEY,
                name VARCHAR(128) NOT NULL,
                applied_at VARCHAR(64) NOT NULL
            )
            """
        )
    )


def _apply_v2(engine: Engine, conn) -> None:
    inspector = inspect(engine)
    if not inspector.has_table("orders"):
        return
    cols = {c["name"] for c in inspector.get_columns("orders")}
    if "reference" not in cols:
        conn.execute(text("ALTER TABLE orders ADD COLUMN reference VARCHAR(24) NOT NULL DEFAULT ''"))
    # Ensure a unique index exists on razorpay_payment_id (supports NULLs in both SQLite and Postgres).
    indexes = {idx["name"] for idx in inspector.get_indexes("orders")}
    uniques = {uc["name"] for uc in inspector.get_unique_constraints("orders")}
    if "uq_orders_razorpay_payment_id" not in indexes and "uq_orders_razorpay_payment_id" not in uniques:
        conn.execute(
            text(
                "CREATE UNIQUE INDEX IF NOT EXISTS uq_orders_razorpay_payment_id "
                "ON orders (razorpay_payment_id)"
            )
        )


def run_migrations(engine: Engine, metadata: MetaData) -> list[int]:
    """Run any unapplied schema migrations in version order and return newly applied versions."""
    applied_now: list[int] = []
    with engine.begin() as conn:
        _ensure_migrations_table(conn)
        rows = conn.execute(text("SELECT version FROM schema_migrations")).fetchall()
        done = {int(r[0]) for r in rows}

        if 1 not in done:
            metadata.create_all(bind=conn)
            conn.execute(
                text("INSERT INTO schema_migrations (version, name, applied_at) VALUES (:v, :n, :t)"),
                {"v": 1, "n": MIGRATIONS[0][1], "t": datetime.now(timezone.utc).isoformat()},
            )
            applied_now.append(1)

        if 2 not in done:
            _apply_v2(engine, conn)
            conn.execute(
                text("INSERT INTO schema_migrations (version, name, applied_at) VALUES (:v, :n, :t)"),
                {"v": 2, "n": MIGRATIONS[1][1], "t": datetime.now(timezone.utc).isoformat()},
            )
            applied_now.append(2)

        if 3 not in done:
            metadata.create_all(bind=conn)
            conn.execute(
                text("INSERT INTO schema_migrations (version, name, applied_at) VALUES (:v, :n, :t)"),
                {"v": 3, "n": MIGRATIONS[2][1], "t": datetime.now(timezone.utc).isoformat()},
            )
            applied_now.append(3)

    return applied_now


def main() -> int:
    app_dir = Path(__file__).resolve().parent
    if str(app_dir) not in sys.path:
        sys.path.insert(0, str(app_dir))
    import db as db_mod
    from config import get_settings, normalize_database_url
    from sqlalchemy import create_engine

    cfg = get_settings()
    url = normalize_database_url(cfg.database_url)
    connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
    engine = create_engine(url, connect_args=connect_args, future=True)
    applied = run_migrations(engine, db_mod.Base.metadata)
    print(f"Migrations complete. Newly applied versions: {applied}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
