"""Simple versioned schema migrations for SQLite and PostgreSQL."""

from __future__ import annotations

from datetime import datetime, timezone
import sys
from pathlib import Path

from sqlalchemy import Engine, MetaData, text


MIGRATIONS: list[tuple[int, str]] = [
    (1, "initial_orders_and_pending_payments"),
    (2, "order_reference_and_unique_payment_id"),
    (3, "shared_counters_and_provider_usage"),
    (4, "shop_removed_tables_left_in_place"),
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


def run_migrations(engine: Engine, metadata: MetaData) -> list[int]:
    """Run any unapplied schema migrations in version order and return newly applied versions.

    Versions 1 and 2 remain in history as safe no-ops on fresh databases.
    Version 4 records shop removal non-destructively while leaving any legacy tables untouched.
    """
    applied_now: list[int] = []
    with engine.begin() as conn:
        _ensure_migrations_table(conn)
        rows = conn.execute(text("SELECT version FROM schema_migrations")).fetchall()
        done = {int(r[0]) for r in rows}

        if 1 not in done:
            conn.execute(
                text("INSERT INTO schema_migrations (version, name, applied_at) VALUES (:v, :n, :t)"),
                {"v": 1, "n": MIGRATIONS[0][1], "t": datetime.now(timezone.utc).isoformat()},
            )
            applied_now.append(1)

        if 2 not in done:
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

        if 4 not in done:
            # Non-destructive marker: legacy order tables (if present in production) are left untouched.
            conn.execute(
                text("INSERT INTO schema_migrations (version, name, applied_at) VALUES (:v, :n, :t)"),
                {"v": 4, "n": MIGRATIONS[3][1], "t": datetime.now(timezone.utc).isoformat()},
            )
            applied_now.append(4)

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
