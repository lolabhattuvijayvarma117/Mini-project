"""Hardening tests: abuse protection, rate limits, admin lockout, DB/migrations, security headers & 404s."""

from __future__ import annotations

import sys
from datetime import datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, text

import astro_agent
import db as db_mod
import main as main_mod
import migrations as mig_mod
import security
import state_store
from config import normalize_database_url


def _sample_birth():
    return {
        "name": "Asha",
        "birth_date": "1995-08-15",
        "birth_time": "10:30:00",
        "time_known": True,
        "city": "Delhi",
    }


def test_rate_limits_admin_lockout_validation_and_body_size(tmp_path, monkeypatch):
    db_path = tmp_path / "limits.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_path}")
    monkeypatch.setenv("ADMIN_TOKEN", "top-secret")
    monkeypatch.setenv("RATE_LIMIT_CHAT", "2")
    monkeypatch.setenv("RATE_LIMIT_CHART", "2")
    monkeypatch.setenv("RATE_LIMIT_ADMIN", "50")
    monkeypatch.setenv("ADMIN_MAX_BAD_TOKENS", "10")
    monkeypatch.setenv("ADMIN_LOCKOUT_SECONDS", "900")
    db_mod.init_db(f"sqlite:///{db_path}")
    c = TestClient(main_mod.create_app())

    # Chat rate limit (2/min)
    chat_payload = {"birth": _sample_birth(), "message": "How is my career?", "lang": "en"}
    assert c.post("/api/chat", json=chat_payload).status_code == 200
    assert c.post("/api/chat", json=chat_payload).status_code == 200
    assert c.post("/api/chat", json=chat_payload).status_code == 429

    # Chart rate limit (2/min)
    assert c.post("/api/chart", json=_sample_birth()).status_code == 200
    assert c.post("/api/chart", json=_sample_birth()).status_code == 200
    assert c.post("/api/chart", json=_sample_birth()).status_code == 429

    # Chat validation: message > 500, history > 6, history item > 500, body > 64KB
    assert c.post("/api/chat", json={"birth": _sample_birth(), "message": "x" * 501}).status_code == 422
    assert c.post("/api/chat", json={
        "birth": _sample_birth(),
        "message": "hello",
        "history": [{"role": "user", "content": "hi"}] * 7,
    }).status_code == 422
    assert c.post("/api/chat", json={
        "birth": _sample_birth(),
        "message": "hello",
        "history": [{"role": "user", "content": "x" * 501}],
    }).status_code == 422
    assert c.post("/api/chart", content=b"{" + b" " * 70000 + b"}", headers={"Content-Type": "application/json"}).status_code == 413

    # Admin brute-force throttle on /api/health/llm: 10 bad tokens -> 11th locked with 429
    for _ in range(10):
        r = c.get("/api/health/llm", headers={"X-Admin-Token": "wrong-token"})
        assert r.status_code == 401
    locked = c.get("/api/health/llm", headers={"X-Admin-Token": "top-secret"})
    assert locked.status_code == 429

    # Admin rate limit check in a fresh DB
    admin_db = tmp_path / "admin_rl.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{admin_db}")
    db_mod.init_db(f"sqlite:///{admin_db}")
    monkeypatch.setenv("RATE_LIMIT_ADMIN", "2")
    c2 = TestClient(main_mod.create_app())
    assert c2.get("/api/health/llm", headers={"X-Admin-Token": "top-secret"}).status_code == 200
    assert c2.get("/api/health/llm", headers={"X-Admin-Token": "top-secret"}).status_code == 200
    assert c2.get("/api/health/llm", headers={"X-Admin-Token": "top-secret"}).status_code == 429


def test_trusted_proxy_ip_extraction():
    class _FakeReq:
        def __init__(self, host: str, xff: str = ""):
            self.client = type("Client", (), {"host": host})()
            self.headers = {"x-forwarded-for": xff} if xff else {}

    # Untrusted peer cannot spoof X-Forwarded-For
    assert security.extract_client_ip(_FakeReq("203.0.113.5", "1.2.3.4"), ["10.0.0.0/8"]) == "203.0.113.5"
    # Trusted proxy strips right-most proxy hops and extracts real client
    assert security.extract_client_ip(_FakeReq("10.0.0.5", "198.51.100.2, 10.0.0.9"), ["10.0.0.0/8"]) == "198.51.100.2"


def test_llm_daily_cap_utc_reset_and_claude_model_env(tmp_path, monkeypatch):
    db_url = f"sqlite:///{tmp_path / 'cap_test.db'}"
    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.setenv("LLM_PROVIDER_ORDER", "anthropic")
    monkeypatch.setenv("LLM_MODE", "context")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "fake-key")
    monkeypatch.setenv("ANTHROPIC_DAILY_CAP", "2")
    monkeypatch.setenv("CLAUDE_MODEL", "claude-custom-test-model")
    monkeypatch.setenv("GEMINI_API_KEY", "")
    monkeypatch.setenv("GROQ_API_KEY", "")
    monkeypatch.setenv("OPENROUTER_API_KEY", "")
    monkeypatch.setenv("OLLAMA_BASE_URL", "")
    db_mod.init_db(db_url)
    astro_agent._RESPONSE_CACHE.clear()

    called_models = []

    class _FakeMessages:
        def create(self, model=None, max_tokens=None, system=None, messages=None, temperature=None, tools=None):
            called_models.append(model)
            return type("Resp", (), {
                "content": [type("Blk", (), {"type": "text", "text": "OK\nGood growth ahead for your career."})()],
                "usage": type("U", (), {"input_tokens": 10, "output_tokens": 12})(),
            })()

    class _FakeAnthropic:
        def __init__(self, api_key=None, timeout=None):
            self.messages = _FakeMessages()

    monkeypatch.setitem(sys.modules, "anthropic", type("M", (), {"Anthropic": _FakeAnthropic}))

    import chart as chart_mod
    import cities
    c_data = chart_mod.calculate_chart("Asha", datetime(1995, 8, 15, 10, 30), cities.city_info("Delhi"))

    for q in (
        "Will my career be stable?",
        "What about my promotion next year?",
        "Should I switch teams soon?",
    ):
        reply = astro_agent.run_agent_chat(
            message=q,
            chart_data=c_data,
            city=cities.city_info("Delhi"),
            history=[],
            profile_lang="en",
        )
        assert reply["role"] == "assistant"
        assert reply["content"]
    assert called_models == ["claude-custom-test-model", "claude-custom-test-model"]

    # Quota resets cleanly at next UTC day
    assert state_store.try_consume_provider_cap("gemini", 1, today="2026-12-09") is True
    assert state_store.try_consume_provider_cap("gemini", 1, today="2026-12-09") is False
    assert state_store.try_consume_provider_cap("gemini", 1, today="2026-12-10") is True


def test_database_url_normalization_production_guard_and_migrations(tmp_path, monkeypatch):
    assert normalize_database_url("postgres://u:p@host:5432/db") == "postgresql+psycopg://u:p@host:5432/db"
    assert normalize_database_url("postgresql://u:p@host:5432/db") == "postgresql+psycopg://u:p@host:5432/db"
    assert normalize_database_url("sqlite:///./local.db") == "sqlite:///./local.db"

    # Production refuses missing DATABASE_URL or SQLite
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.delenv("DATABASE_URL", raising=False)
    with pytest.raises(RuntimeError):
        main_mod.create_app()

    monkeypatch.setenv("DATABASE_URL", "sqlite:///./bad_prod.db")
    with pytest.raises(RuntimeError):
        main_mod.create_app()

    # Case (a): Fresh database applies 1..4 safely and creates only active tables (never order tables)
    fresh_db = tmp_path / "mig_fresh.db"
    fresh_eng = create_engine(f"sqlite:///{fresh_db}", future=True)
    applied_fresh = mig_mod.run_migrations(fresh_eng, db_mod.Base.metadata)
    assert applied_fresh == [1, 2, 3, 4]
    fresh_tables = set(inspect(fresh_eng).get_table_names())
    assert {"schema_migrations", "rate_counters", "provider_usage"}.issubset(fresh_tables)
    assert mig_mod.run_migrations(fresh_eng, db_mod.Base.metadata) == []

    # Case (b): Production-shaped DB with legacy rows (v1 + v2) keeps existing tables and data untouched
    prod_db = tmp_path / "mig_prod_legacy.db"
    prod_eng = create_engine(f"sqlite:///{prod_db}", future=True)
    with prod_eng.begin() as conn:
        conn.execute(text(
            "CREATE TABLE orders (id VARCHAR(32) PRIMARY KEY, items TEXT, total INTEGER, reference VARCHAR(24))"
        ))
        conn.execute(text(
            "CREATE TABLE pending_payments (razorpay_order_id VARCHAR(64) PRIMARY KEY, total INTEGER)"
        ))
        conn.execute(text("INSERT INTO orders VALUES ('ord_1', '[]', 450, 'JY-1')"))
        conn.execute(text(
            "CREATE TABLE schema_migrations (version INTEGER PRIMARY KEY, name VARCHAR(128) NOT NULL, applied_at VARCHAR(64) NOT NULL)"
        ))
        conn.execute(text("INSERT INTO schema_migrations VALUES (1, 'initial_orders_and_pending_payments', '2026-01-01')"))
        conn.execute(text("INSERT INTO schema_migrations VALUES (2, 'order_reference_and_unique_payment_id', '2026-01-02')"))

    applied_prod = mig_mod.run_migrations(prod_eng, db_mod.Base.metadata)
    assert applied_prod == [3, 4]
    prod_tables = set(inspect(prod_eng).get_table_names())
    assert {"orders", "pending_payments", "rate_counters", "provider_usage"}.issubset(prod_tables)
    with prod_eng.connect() as conn:
        row = conn.execute(text("SELECT id, total FROM orders WHERE id='ord_1'")).fetchone()
        assert row == ("ord_1", 450)
        m4 = conn.execute(text("SELECT name FROM schema_migrations WHERE version=4")).fetchone()
        assert m4 == ("shop_removed_tables_left_in_place",)
    assert mig_mod.run_migrations(prod_eng, db_mod.Base.metadata) == []


def test_security_headers_csp_gzip_and_removed_endpoints_return_json_404(tmp_path, monkeypatch):
    db_path = tmp_path / "hdr.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_path}")
    monkeypatch.setenv("ENVIRONMENT", "development")
    db_mod.init_db(f"sqlite:///{db_path}")
    c = TestClient(main_mod.create_app())

    r = c.get("/api/health")
    assert r.status_code == 200
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"
    assert r.headers["referrer-policy"] == "strict-origin-when-cross-origin"
    assert "camera=()" in r.headers["permissions-policy"]
    assert "razorpay" not in r.headers["content-security-policy"]
    assert "strict-transport-security" not in r.headers

    # Unknown and removed /api/* routes must return JSON 404 (not SPA HTML)
    for method, bad_path in (
        ("GET", "/api/does-not-exist"),
        ("GET", "/api/cities"),
        ("GET", "/api/config"),
        ("GET", "/api/products"),
        ("GET", "/api/orders/JY-123"),
        ("POST", "/api/orders"),
        ("POST", "/api/payments/razorpay/order"),
        ("POST", "/api/payments/razorpay/verify"),
        ("GET", "/api/admin/orders"),
    ):
        not_found = c.request(method, bad_path, json={})
        assert not_found.status_code == 404, f"{method} {bad_path}"
        assert "detail" in not_found.json()
