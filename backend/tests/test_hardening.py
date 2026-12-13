"""Tests for Part A1-A4: payments, order privacy, abuse protection, and database hardening."""

from __future__ import annotations

import hashlib
import hmac
import json
import sys
from datetime import datetime, timedelta, timezone

import httpx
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


@pytest.fixture()
def client(tmp_path, monkeypatch):
    db_path = tmp_path / "hardening.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_path}")
    monkeypatch.setenv("ENVIRONMENT", "development")
    monkeypatch.setenv("ADMIN_TOKEN", "secret-admin-tok")
    monkeypatch.setenv("RATE_LIMIT_CHAT", "20")
    monkeypatch.setenv("RATE_LIMIT_ORDERS", "20")
    monkeypatch.setenv("RATE_LIMIT_ADMIN", "50")
    monkeypatch.setenv("RATE_LIMIT_CHART", "30")
    monkeypatch.setenv("ADMIN_MAX_BAD_TOKENS", "10")
    monkeypatch.setenv("ADMIN_LOCKOUT_SECONDS", "900")
    monkeypatch.delenv("RAZORPAY_KEY_ID", raising=False)
    monkeypatch.delenv("RAZORPAY_KEY_SECRET", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    security.reset_global_llm_quota()
    db_mod.init_db(f"sqlite:///{db_path}")
    return TestClient(main_mod.create_app())


def _sample_birth():
    return {
        "name": "Asha",
        "birth_date": "1995-08-15",
        "birth_time": "10:30:00",
        "time_known": True,
        "city": "Delhi",
    }


def _sign_razorpay(order_id: str, payment_id: str, secret: str) -> str:
    return hmac.new(
        secret.encode("utf-8"),
        f"{order_id}|{payment_id}".encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


# ---------------- A1: Payments ----------------

def test_razorpay_pending_stored_tampered_cart_ignored_replay_idempotent_and_wrong_amount(tmp_path, monkeypatch):
    db_path = tmp_path / "rzp.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_path}")
    monkeypatch.setenv("RAZORPAY_KEY_ID", "rzp_test_key")
    monkeypatch.setenv("RAZORPAY_KEY_SECRET", "rzp_test_secret")
    monkeypatch.setenv("ADMIN_TOKEN", "admin-tok")
    monkeypatch.setenv("RATE_LIMIT_ORDERS", "50")
    db_mod.init_db(f"sqlite:///{db_path}")
    c = TestClient(main_mod.create_app())

    captured_payloads = []
    mock_payment_response = {"status_code": 200, "json": {}}

    class _FakeResp:
        def __init__(self, status_code: int, payload: dict):
            self.status_code = status_code
            self._payload = payload

        def raise_for_status(self):
            if self.status_code >= 400:
                raise httpx.HTTPStatusError("err", request=None, response=None)

        def json(self):
            return self._payload

    def fake_post(url, auth=None, json=None, timeout=10.0):
        captured_payloads.append(json)
        return _FakeResp(200, {"id": "order_rzp_123", "amount": json["amount"], "currency": "INR"})

    def fake_get(url, auth=None, timeout=10.0):
        return _FakeResp(mock_payment_response["status_code"], mock_payment_response["json"])

    monkeypatch.setattr(httpx, "post", fake_post)
    monkeypatch.setattr(httpx, "get", fake_get)

    # Bad cart rejected
    bad = c.post("/api/payments/razorpay/order", json={
        "items": [{"product_id": "NOPE", "qty": 1}],
        "name": "Asha Rao",
        "phone": "+91 9876543210",
        "email": "asha@example.com",
        "address": "12 MG Road, Bengaluru",
        "language": "en",
    })
    assert bad.status_code == 400

    # Valid order for P05 (350 INR)
    rp_req = {
        "items": [{"product_id": "P05", "qty": 1}],
        "name": "Asha Rao",
        "phone": "+91 9876543210",
        "email": "asha@example.com",
        "address": "12 MG Road, Bengaluru",
        "language": "en",
    }
    rp_res = c.post("/api/payments/razorpay/order", json=rp_req)
    assert rp_res.status_code == 200
    assert rp_res.json()["total"] == 350
    assert captured_payloads[0]["amount"] == 35000

    # Wrong amount rejected (Razorpay reports 10000 paise instead of 35000)
    sig_bad_amt = _sign_razorpay("order_rzp_123", "pay_wrong_amt", "rzp_test_secret")
    mock_payment_response["json"] = {"id": "pay_wrong_amt", "order_id": "order_rzp_123", "status": "captured", "amount": 10000, "currency": "INR"}
    res_wrong_amt = c.post("/api/payments/razorpay/verify", json={
        "razorpay_order_id": "order_rzp_123",
        "razorpay_payment_id": "pay_wrong_amt",
        "razorpay_signature": sig_bad_amt,
    })
    assert res_wrong_amt.status_code == 400

    # Tampered client items during /verify must NOT change stored cart or total
    sig_ok = _sign_razorpay("order_rzp_123", "pay_ok_1", "rzp_test_secret")
    mock_payment_response["json"] = {"id": "pay_ok_1", "order_id": "order_rzp_123", "status": "captured", "amount": 35000, "currency": "INR"}
    res_ok = c.post("/api/payments/razorpay/verify", json={
        "razorpay_order_id": "order_rzp_123",
        "razorpay_payment_id": "pay_ok_1",
        "razorpay_signature": sig_ok,
        "items": [{"product_id": "P03", "qty": 9}],
        "name": "Attacker",
    })
    assert res_ok.status_code == 200
    created = res_ok.json()
    assert created["total"] == 350
    assert len(created["items"]) == 1 and created["items"][0]["qty"] == 1

    # Replay with same razorpay_payment_id returns the SAME order, never creates a second one
    res_replay = c.post("/api/payments/razorpay/verify", json={
        "razorpay_order_id": "order_rzp_123",
        "razorpay_payment_id": "pay_ok_1",
        "razorpay_signature": sig_ok,
    })
    assert res_replay.status_code == 200
    assert res_replay.json()["id"] == created["id"]

    adm = c.get("/api/admin/orders", headers={"X-Admin-Token": "admin-tok"}).json()
    assert len(adm["orders"]) == 1
    assert adm["orders"][0]["name"] == "Asha Rao"


# ---------------- A2: Order Privacy ----------------

def test_order_id_entropy_and_public_privacy(client):
    res = client.post("/api/orders", json={
        "items": [{"product_id": "P01", "qty": 2}],
        "name": "Asha Rao",
        "phone": "+91 9876543210",
        "email": "asha@example.com",
        "address": "12 MG Road, Bengaluru 560001",
        "language": "en",
    })
    assert res.status_code == 200
    order = res.json()
    assert len(order["id"]) >= 24

    pub = client.get(f"/api/orders/{order['id']}")
    assert pub.status_code == 200
    pub_json = pub.json()
    assert set(pub_json.keys()) == {"id", "status", "total", "items", "created_at"}
    for it in pub_json["items"]:
        assert set(it.keys()) == {"name", "qty"}
    for pii in ("Asha Rao", "9876543210", "asha@example.com", "MG Road"):
        assert pii not in json.dumps(pub_json)

    # Admin still sees full details + human reference
    adm = client.get("/api/admin/orders", headers={"X-Admin-Token": "secret-admin-tok"}).json()
    assert adm["orders"][0]["email"] == "asha@example.com"
    assert adm["orders"][0]["reference"].startswith("JY-")


# ---------------- A3: Abuse Protection ----------------

def test_rate_limits_admin_lockout_validation_and_body_size(tmp_path, monkeypatch):
    db_path = tmp_path / "limits.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_path}")
    monkeypatch.setenv("ADMIN_TOKEN", "top-secret")
    monkeypatch.setenv("RATE_LIMIT_CHAT", "2")
    monkeypatch.setenv("RATE_LIMIT_ORDERS", "2")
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

    # Orders rate limit (2/min)
    ord_payload = {
        "items": [{"product_id": "P01", "qty": 1}],
        "name": "Asha Rao",
        "phone": "+91 9876543210",
        "email": "asha@example.com",
        "address": "12 MG Road, Bengaluru",
        "language": "en",
    }
    assert c.post("/api/orders", json=ord_payload).status_code == 200
    assert c.post("/api/orders", json=ord_payload).status_code == 200
    assert c.post("/api/orders", json=ord_payload).status_code == 429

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

    # Admin brute-force throttle: 10 bad tokens -> 11th locked with 429
    for _ in range(10):
        r = c.get("/api/admin/orders", headers={"X-Admin-Token": "wrong-token"})
        assert r.status_code == 401
    locked = c.get("/api/admin/orders", headers={"X-Admin-Token": "top-secret"})
    assert locked.status_code == 429

    # Admin rate limit check in a fresh DB (clears previous bad-attempt & lockout state)
    admin_db = tmp_path / "admin_rl.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{admin_db}")
    db_mod.init_db(f"sqlite:///{admin_db}")
    monkeypatch.setenv("RATE_LIMIT_ADMIN", "2")
    c2 = TestClient(main_mod.create_app())
    assert c2.get("/api/admin/orders", headers={"X-Admin-Token": "top-secret"}).status_code == 200
    assert c2.get("/api/admin/orders", headers={"X-Admin-Token": "top-secret"}).status_code == 200
    assert c2.get("/api/admin/orders", headers={"X-Admin-Token": "top-secret"}).status_code == 429


def test_trusted_proxy_ip_extraction():
    class _FakeReq:
        def __init__(self, host: str, xff: str):
            self.client = type("C", (), {"host": host})()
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

    # First 2 distinct questions hit AI using CLAUDE_MODEL; 3rd hits cap and falls back cleanly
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

    # RETENTION_DAYS cleanup deletes only older orders
    SessionLocal = db_mod.get_session_factory()
    now_utc = datetime(2026, 12, 13, 12, 0, tzinfo=timezone.utc)
    with SessionLocal() as session:
        session.add(db_mod.Order(
            id="old-order", reference="JY-OLD", items=[], total=100,
            name="Old", phone="9999999999", email="o@example.com", address="Addr",
            language="en", status="new", created_at=now_utc - timedelta(days=400),
        ))
        session.add(db_mod.Order(
            id="fresh-order", reference="JY-NEW", items=[], total=100,
            name="New", phone="9999999999", email="n@example.com", address="Addr",
            language="en", status="new", created_at=now_utc - timedelta(days=5),
        ))
        session.commit()
    deleted = db_mod.cleanup_expired_orders(retention_days=365, now_utc=now_utc)
    assert deleted == 1
    with SessionLocal() as session:
        assert session.get(db_mod.Order, "old-order") is None
        assert session.get(db_mod.Order, "fresh-order") is not None


# ---------------- A4: Database & Migrations ----------------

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

    # Migrations apply cleanly and idempotently, even upgrading a v1 schema missing reference
    mig_db = tmp_path / "mig_test.db"
    eng = create_engine(f"sqlite:///{mig_db}", future=True)
    with eng.begin() as conn:
        conn.execute(text(
            "CREATE TABLE orders (id VARCHAR(32) PRIMARY KEY, items TEXT, total INTEGER, "
            "name VARCHAR(120), phone VARCHAR(32), email VARCHAR(160), address TEXT, "
            "language VARCHAR(8), status VARCHAR(24), razorpay_order_id VARCHAR(64), "
            "razorpay_payment_id VARCHAR(64), created_at DATETIME)"
        ))
        conn.execute(text(
            "CREATE TABLE schema_migrations (version INTEGER PRIMARY KEY, name VARCHAR(128) NOT NULL, applied_at VARCHAR(64) NOT NULL)"
        ))
        conn.execute(text("INSERT INTO schema_migrations VALUES (1, 'v1', '2026-01-01')"))

    applied = mig_mod.run_migrations(eng, db_mod.Base.metadata)
    assert applied == [2, 3]
    cols = {c["name"] for c in inspect(eng).get_columns("orders")}
    assert "reference" in cols
    assert mig_mod.run_migrations(eng, db_mod.Base.metadata) == []


# ---------------- A5-A7: Emails, Headers, Unknown /api 404, Removed leftovers ----------------

def test_email_composition_and_background_dispatch(tmp_path, monkeypatch):
    import emailer

    req_sub, req_body, cust_req_sub, cust_req_body = emailer.compose_order_emails({
        "id": "JY-secret-id",
        "reference": "JY-A1B2C3D4",
        "status": "new",
        "total": 450,
        "language": "en",
        "name": "Asha",
        "phone": "+91 9876543210",
        "email": "asha@example.com",
        "address": "12 MG Road, Bengaluru",
        "items": [{"name": "Rudraksha", "qty": 1, "line_total": 450}],
    })
    assert "No payment is taken online" in cust_req_body
    assert "JY-A1B2C3D4" in cust_req_sub

    paid_sub, paid_body, cust_paid_sub, cust_paid_body = emailer.compose_order_emails({
        "id": "JY-secret-id-2",
        "reference": "JY-DEAD1234",
        "status": "confirmed",
        "total": 650,
        "language": "en",
        "razorpay_payment_id": "pay_999",
        "name": "Asha",
        "phone": "+91 9876543210",
        "email": "asha@example.com",
        "address": "12 MG Road, Bengaluru",
        "items": [{"name": "Brass Diya", "qty": 1, "line_total": 650}],
    })
    assert "Payment received" in cust_paid_body
    assert "pay_999" in cust_paid_body

    # Background task dispatches email after POST /api/orders
    db_path = tmp_path / "bg_mail.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_path}")
    monkeypatch.setenv("RATE_LIMIT_ORDERS", "20")
    dispatched = []
    monkeypatch.setattr(emailer, "send_order_emails", lambda payload, cfg: dispatched.append(payload) or True)
    db_mod.init_db(f"sqlite:///{db_path}")
    c = TestClient(main_mod.create_app())
    res = c.post("/api/orders", json={
        "items": [{"product_id": "P01", "qty": 1}],
        "name": "Asha Rao",
        "phone": "+91 9876543210",
        "email": "asha@example.com",
        "address": "12 MG Road, Bengaluru",
        "language": "en",
    })
    assert res.status_code == 200
    assert len(dispatched) == 1
    assert dispatched[0]["id"] == res.json()["id"]


def test_security_headers_csp_gzip_and_unknown_api_404(tmp_path, monkeypatch):
    db_path = tmp_path / "hdr.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_path}")
    monkeypatch.setenv("ENVIRONMENT", "development")
    monkeypatch.delenv("RAZORPAY_KEY_ID", raising=False)
    monkeypatch.delenv("RAZORPAY_KEY_SECRET", raising=False)
    db_mod.init_db(f"sqlite:///{db_path}")
    c = TestClient(main_mod.create_app())

    r = c.get("/api/health")
    assert r.status_code == 200
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"
    assert r.headers["referrer-policy"] == "strict-origin-when-cross-origin"
    assert "camera=()" in r.headers["permissions-policy"]
    assert "checkout.razorpay.com" not in r.headers["content-security-policy"]
    assert "strict-transport-security" not in r.headers

    # Unknown /api/* routes must return JSON 404 (not SPA HTML), and /api/cities is removed
    for bad_path in ("/api/does-not-exist", "/api/cities"):
        not_found = c.get(bad_path)
        assert not_found.status_code == 404
        assert "detail" in not_found.json()

    # With Razorpay enabled, CSP permits checkout.razorpay.com script & frames
    monkeypatch.setenv("RAZORPAY_KEY_ID", "rzp_test")
    monkeypatch.setenv("RAZORPAY_KEY_SECRET", "rzp_sec")
    r2 = c.get("/api/health")
    assert "https://checkout.razorpay.com" in r2.headers["content-security-policy"]

