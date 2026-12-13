"""API and feature tests for the Jyoti FastAPI backend."""

from __future__ import annotations

import hashlib
import hmac
import re

import pytest
from fastapi.testclient import TestClient

import chart
import db as db_mod
import main as main_mod
import rules
import shop

FORBIDDEN_WORDS = [
    "demo", "mock", "lorem", "offline", "template",
    "streamlit", "claude", "anthropic", "api key", "not connected", "coming soon",
]
FORBIDDEN_RE = re.compile(
    r"\b(?:" + "|".join(re.escape(w) for w in FORBIDDEN_WORDS) + r")\b",
    re.IGNORECASE,
)

SAMPLE_BIRTH = {
    "name": "Asha",
    "birth_date": "1995-08-15",
    "birth_time": "10:30:00",
    "time_known": True,
    "city": "Delhi",
}


def _collect_strings(obj) -> list[str]:
    out = []
    if isinstance(obj, str):
        out.append(obj)
    elif isinstance(obj, dict):
        for v in obj.values():
            out.extend(_collect_strings(v))
    elif isinstance(obj, list):
        for v in obj:
            out.extend(_collect_strings(v))
    return out


@pytest.fixture()
def client(tmp_path, monkeypatch):
    db_path = tmp_path / "test_orders.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_path}")
    monkeypatch.setenv("ADMIN_TOKEN", "test-secret-token")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("RAZORPAY_KEY_ID", raising=False)
    monkeypatch.delenv("RAZORPAY_KEY_SECRET", raising=False)
    monkeypatch.delenv("OWNER_EMAIL", raising=False)
    db_mod.init_db(f"sqlite:///{db_path}")
    app = main_mod.create_app()
    return TestClient(app)


def test_stats_and_config_and_forbidden_words_absent(client):
    stats = client.get("/api/stats").json()
    assert stats["cities"] == main_mod.places_mod.count_places()
    assert stats["cities"] > 145
    assert stats["rules"] == 100
    assert stats["topics"] == 12
    assert stats["products"] == 8

    cfg = client.get("/api/config").json()
    assert cfg["razorpay_enabled"] is False
    assert cfg["razorpay_key_id"] is None

    for url in ["/api/stats", "/api/config", "/api/places/popular", "/api/topics?lang=en",
                "/api/topics?lang=hi", "/api/products?lang=en", "/api/products?lang=hi",
                "/api/panchang?date=2025-01-01&city=Delhi",
                "/api/horoscope?moon_sign=Pisces&day=today&city=Delhi&lang=en",
                "/api/horoscope?moon_sign=Pisces&day=tomorrow&city=Delhi&lang=hi"]:
        resp = client.get(url)
        assert resp.status_code == 200, url
        for s in _collect_strings(resp.json()):
            assert not FORBIDDEN_RE.search(s), f"Forbidden word in {url}: {s}"


def test_chart_chat_referral_and_right_time_and_no_placeholder_refs(client):
    c_resp = client.post("/api/chart", json=SAMPLE_BIRTH)
    assert c_resp.status_code == 200
    cdata = c_resp.json()
    assert cdata["chart"]["lagna"] == "Virgo"
    assert len(cdata["chart"]["planets"]) == 9
    assert len(cdata["doshas"]) == 3

    # Referral gate
    ref = client.post("/api/chat", json={"birth": SAMPLE_BIRTH, "message": "Should I invest in stocks?", "lang": "en"})
    assert ref.status_code == 200
    assert ref.json()["is_referral"] is True
    assert "sentences" not in ref.json()

    # Right time question mentions current dasha and tendencies
    rt = client.post("/api/chat", json={"birth": SAMPLE_BIRTH, "message": "Is this the right time to switch jobs?", "lang": "en"})
    assert rt.status_code == 200
    body = rt.json()
    assert body["is_referral"] is False
    assert any("Mahadasha" in s["text"] for s in body["sentences"])
    # Placeholder references must be stripped
    for r in body["picked"]:
        assert "reference" not in r
    # No forbidden words in chat responses
    for s in _collect_strings(body):
        assert not FORBIDDEN_RE.search(s), f"Forbidden word in chat: {s}"

    # Unmatched topic -> honest suggestion chips
    nm = client.post("/api/chat", json={"birth": SAMPLE_BIRTH, "message": "Will I buy a car?", "lang": "en"})
    assert nm.status_code == 200
    assert len(nm.json()["suggestions"]) == 3


def test_hindi_rules_and_products_coverage():
    en_rules = rules.load_rules(lang="en")
    hi_rules = rules.load_rules(lang="hi")
    assert {r["rule_id"] for r in en_rules} == {r["rule_id"] for r in hi_rules}

    all_hi = rules.load_rules(lang="hi", include_transit=True)
    hi_ids = {r["rule_id"] for r in all_hi}
    for i in range(1, 13):
        assert f"T{i:02d}" in hi_ids

    en_prods = shop.load_products(lang="en")
    hi_prods = shop.load_products(lang="hi")
    assert len(en_prods) == len(hi_prods) == 8
    for ep, hp in zip(en_prods, hi_prods, strict=False):
        assert ep["product_id"] == hp["product_id"]
        assert hp["name"] != ep["name"]


def test_rule_ranking_and_general_reachability():
    fake_chart = {
        "lagna": "Virgo",
        "moon_sign": "Cancer",
        "sun_sign": "Leo",
        "mahadasha": "Venus",
        "antardasha": "Saturn",
        "house_of": {"Sun": 10, "Moon": 1},
        "sign_of": {"Moon": "Cancer"},
    }
    synthetic = [
        {"rule_id": "G1", "topic": "general", "condition": "moon_sign == Cancer", "interpretation": "g", "reference": ""},
        {"rule_id": "H1", "topic": "career", "condition": "house:Sun == 10", "interpretation": "h", "reference": ""},
        {"rule_id": "D1", "topic": "career", "condition": "mahadasha == Venus", "interpretation": "d", "reference": ""},
    ]
    picked = rules.pick_rules("career growth", fake_chart, synthetic)
    assert [r["rule_id"] for r in picked] == ["D1", "H1", "G1"]

    gen_picked = rules.pick_rules("general overview", fake_chart, rules.load_rules())
    assert {r["rule_id"] for r in gen_picked} & {"R30", "R33", "R35"}


def test_panchang_full_fields_for_known_date(client):
    resp = client.get("/api/panchang?date=2025-01-01&city=Delhi")
    assert resp.status_code == 200
    p = resp.json()
    assert p["vara"] == "Budhavara (Wednesday)"
    assert p["tithi"] == "Shukla Dwitiya"
    assert p["paksha"] == "Shukla"
    assert p["nakshatra"] == "Uttara Ashadha"
    assert p["nakshatra_end_local"]
    assert p["sunrise_local"] == "07:15"
    assert p["sunset_local"] != "N/A"
    assert p["ayan"] == "Uttarayana"
    assert p["amanta_month"] == "Pausha"
    assert p["purnimanta_month"] == "Pausha"
    assert p["shaka_samvat"] == 1946
    assert p["vikram_samvat"] == 2081


def test_horoscope_has_12_raashis_no_health_and_transit_chips(client):
    resp = client.get("/api/horoscope?moon_sign=Virgo&day=today&city=Delhi&lang=en")
    assert resp.status_code == 200
    data = resp.json()
    assert len(data["signs"]) == 12
    sel = data["selected"]
    assert sel["rule_id"].startswith("T")
    assert set(sel["bars"].keys()) == {"love", "career", "money", "energy"}
    assert "health" not in sel["bars"]


def test_matching_endpoint_and_known_pairs(client):
    resp = client.post("/api/matching", json={
        "partner_a": SAMPLE_BIRTH,
        "partner_b": {"name": "Rohan", "birth_date": "1994-03-22", "birth_time": "14:15:00", "time_known": True, "city": "Mumbai"},
    })
    assert resp.status_code == 200
    m = resp.json()
    assert 0 <= m["total"] <= 36
    assert len(m["kootas"]) == 8

    # Known Ashwini vs Bharani pair
    fake_a = {"name": "A", "moon_sign": "Aries", "planets": [{"planet": "Moon", "sign": "Aries", "nakshatra": "Ashwini", "longitude": 5.0}]}
    fake_b = {"name": "B", "moon_sign": "Aries", "planets": [{"planet": "Moon", "sign": "Aries", "nakshatra": "Bharani", "longitude": 18.0}]}
    assert chart.calculate_ashtakoota(fake_a, fake_b)["total"] == 34.0


def test_pdf_download_endpoint(client):
    resp = client.post("/api/chart/pdf", json=SAMPLE_BIRTH)
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "application/pdf"
    assert resp.content.startswith(b"%PDF")


def test_orders_server_pricing_admin_auth_and_razorpay_verification(client, monkeypatch):
    # Create order (server calculates 2 * 450 + 350 = 1250)
    resp = client.post("/api/orders", json={
        "items": [{"product_id": "P01", "qty": 2}, {"product_id": "P05", "qty": 1}],
        "name": "Asha Rao",
        "phone": "+91 9876543210",
        "email": "asha@example.com",
        "address": "12 MG Road, Bengaluru 560001",
        "language": "en",
    })
    assert resp.status_code == 200
    order = resp.json()
    assert order["total"] == 1250
    assert order["status"] == "new"
    for s in _collect_strings(order):
        assert not FORBIDDEN_RE.search(s)

    # Fetch confirmation
    got = client.get(f"/api/orders/{order['id']}")
    assert got.status_code == 200
    assert got.json()["id"] == order["id"]

    # Admin auth required
    assert client.get("/api/admin/orders").status_code == 401
    assert client.get("/api/admin/orders", headers={"X-Admin-Token": "wrong"}).status_code == 401

    adm_list = client.get("/api/admin/orders", headers={"X-Admin-Token": "test-secret-token"})
    assert adm_list.status_code == 200
    assert len(adm_list.json()["orders"]) == 1

    patched = client.patch(
        f"/api/admin/orders/{order['id']}",
        json={"status": "confirmed"},
        headers={"X-Admin-Token": "test-secret-token"},
    )
    assert patched.status_code == 200
    assert patched.json()["status"] == "confirmed"

    # Razorpay signature verification when enabled
    monkeypatch.setenv("RAZORPAY_KEY_ID", "rzp_test_123")
    monkeypatch.setenv("RAZORPAY_KEY_SECRET", "rzp_secret_xyz")
    assert client.get("/api/config").json()["razorpay_enabled"] is True

    rp_order_id = "order_RP123"
    rp_pay_id = "pay_RP456"

    class _FakeResp:
        def __init__(self, status_code: int, payload: dict):
            self.status_code = status_code
            self._payload = payload

        def raise_for_status(self):
            pass

        def json(self):
            return self._payload

    import httpx
    monkeypatch.setattr(httpx, "post", lambda *a, **kw: _FakeResp(200, {"id": rp_order_id, "amount": 65000, "currency": "INR"}))
    monkeypatch.setattr(httpx, "get", lambda *a, **kw: _FakeResp(200, {"id": rp_pay_id, "order_id": rp_order_id, "status": "captured", "amount": 65000, "currency": "INR"}))

    client.post("/api/payments/razorpay/order", json={
        "items": [{"product_id": "P03", "qty": 1}],
        "name": "Asha Rao",
        "phone": "9876543210",
        "email": "asha@example.com",
        "address": "12 MG Road, Bengaluru 560001",
        "language": "en",
    })

    bad_verify = client.post("/api/payments/razorpay/verify", json={
        "items": [{"product_id": "P03", "qty": 1}],
        "name": "Asha Rao",
        "phone": "9876543210",
        "email": "asha@example.com",
        "address": "12 MG Road, Bengaluru 560001",
        "language": "en",
        "razorpay_order_id": rp_order_id,
        "razorpay_payment_id": rp_pay_id,
        "razorpay_signature": "000000000000",
    })
    assert bad_verify.status_code == 400

    good_sig = hmac.new(b"rzp_secret_xyz", f"{rp_order_id}|{rp_pay_id}".encode("utf-8"), hashlib.sha256).hexdigest()
    good_verify = client.post("/api/payments/razorpay/verify", json={
        "items": [{"product_id": "P03", "qty": 1}],
        "name": "Asha Rao",
        "phone": "9876543210",
        "email": "asha@example.com",
        "address": "12 MG Road, Bengaluru 560001",
        "language": "en",
        "razorpay_order_id": rp_order_id,
        "razorpay_payment_id": rp_pay_id,
        "razorpay_signature": good_sig,
    })
    assert good_verify.status_code == 200
    assert good_verify.json()["status"] == "confirmed"
    assert good_verify.json()["total"] == 650
