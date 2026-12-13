"""API and feature tests for the Jyoti FastAPI backend."""

from __future__ import annotations

import re

import pytest
from fastapi.testclient import TestClient

import chart
import db as db_mod
import main as main_mod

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
    db_path = tmp_path / "test_state.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_path}")
    monkeypatch.setenv("ADMIN_TOKEN", "test-secret-token")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    db_mod.init_db(f"sqlite:///{db_path}")
    app = main_mod.create_app()
    return TestClient(app)


def test_stats_and_forbidden_words_absent(client):
    stats = client.get("/api/stats").json()
    assert stats["cities"] == main_mod.places_mod.count_places()
    assert stats["cities"] > 145
    assert "rules" not in stats
    assert "products" not in stats
    assert stats["topics"] == 12

    for url in ["/api/stats", "/api/places/popular", "/api/topics?lang=en",
                "/api/topics?lang=hi",
                "/api/panchang?date=2025-01-01&city=Delhi",
                "/api/horoscope?moon_sign=Pisces&day=today&city=Delhi&lang=en",
                "/api/horoscope?moon_sign=Pisces&day=tomorrow&city=Delhi&lang=hi"]:
        resp = client.get(url)
        assert resp.status_code == 200, url
        for s in _collect_strings(resp.json()):
            assert not FORBIDDEN_RE.search(s), f"Forbidden word in {url}: {s}"


def test_chart_chat_referral_and_plain_summary_fallback(client):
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
    assert ref.json()["chips"] == []

    # Without configured providers, /api/chat returns calm unavailable notice + factual chart summary + chips
    rt = client.post("/api/chat", json={"birth": SAMPLE_BIRTH, "message": "Is this the right time to switch jobs?", "lang": "en"})
    assert rt.status_code == 200
    body = rt.json()
    assert body["is_referral"] is False
    assert "related" not in body
    assert "please try again shortly" in body["content"].lower()
    assert "Mahadasha" in body["content"]
    assert len(body["chips"]) >= 3
    for s in _collect_strings(body):
        assert not FORBIDDEN_RE.search(s), f"Forbidden word in chat: {s}"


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

