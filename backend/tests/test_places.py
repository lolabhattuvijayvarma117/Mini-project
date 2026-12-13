"""Backend tests for the GeoNames places database, search API, timezone conversions, and endpoints."""

from __future__ import annotations

import sqlite3
import time
from datetime import datetime, timezone
from zoneinfo import available_timezones

import pytest
from fastapi.testclient import TestClient

import chart
import db as db_mod
import main as main_mod
import places as places_mod


@pytest.fixture()
def client(tmp_path, monkeypatch):
    db_path = tmp_path / "test_places_orders.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_path}")
    monkeypatch.setenv("PLACES_RATE_LIMIT", "500")
    db_mod.init_db(f"sqlite:///{db_path}")
    app = main_mod.create_app()
    return TestClient(app)


def test_india_states_returns_exactly_36_sorted(client):
    resp = client.get("/api/places/states?country=IN")
    assert resp.status_code == 200
    states = resp.json()
    assert len(states) == 36
    names = [s["name"] for s in states]
    assert names == sorted(names)
    assert sum(1 for s in states if s["type"] == "state") == 28
    assert sum(1 for s in states if s["type"] == "ut") == 8
    by_code = {s["code"]: s for s in states}
    assert by_code["40"]["name"] == "Telangana"
    assert by_code["41"]["name"] == "Ladakh"
    assert by_code["52"]["name"] == "Dadra and Nagar Haveli and Daman and Diu"


def test_search_kakinada_english_devanagari_state_and_duplicates(client):
    # "Kak" -> Kakinada in Andhra Pradesh with Asia/Kolkata
    res = client.get("/api/places/search?q=Kak&country=IN&limit=10")
    assert res.status_code == 200
    items = res.json()
    assert len(items) > 0
    first = items[0]
    assert "Kakinada" in first["label"]
    assert first["state"] == "Andhra Pradesh"
    assert first["tz"] == "Asia/Kolkata"

    # Devanagari name for Kakinada finds it
    hi_res = client.get("/api/places/search", params={"q": "काकीनाडा", "country": "IN", "limit": 5})
    assert hi_res.status_code == 200
    hi_items = hi_res.json()
    assert len(hi_items) > 0
    assert hi_items[0]["id"] == 1268561
    assert hi_items[0]["tz"] == "Asia/Kolkata"

    # State filter works (13 = Kerala)
    kl_res = client.get("/api/places/search?q=Kak&state=13&country=IN&limit=10")
    assert kl_res.status_code == 200
    kl_items = kl_res.json()
    assert len(kl_items) > 0
    assert all(p["state_code"] == "13" and p["state"] == "Kerala" for p in kl_items)

    # Duplicates are ordered by population descending (among names starting with query)
    dup_res = client.get("/api/places/search?q=Rampur&country=IN&limit=15")
    assert dup_res.status_code == 200
    dups = dup_res.json()
    assert len(dups) >= 3
    prefix_dups = [p for p in dups if p["ascii_name"].lower().startswith("rampur")]
    pops = [p["population"] for p in prefix_dups]
    assert pops == sorted(pops, reverse=True)


def test_search_validation_escaping_and_rate_limit(tmp_path, monkeypatch):
    db_path = tmp_path / "rl_orders.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_path}")
    monkeypatch.setenv("PLACES_RATE_LIMIT", "5")
    monkeypatch.setenv("PLACES_RATE_WINDOW", "60")
    db_mod.init_db(f"sqlite:///{db_path}")
    rl_client = TestClient(main_mod.create_app())

    # Minimum 2 characters
    assert rl_client.get("/api/places/search?q=").status_code == 400
    assert rl_client.get("/api/places/search?q=a").status_code == 400
    assert rl_client.get("/api/places/search?q=%20a%20").status_code == 400

    # Escaping weird FTS/SQL characters does not raise 500
    r_weird = rl_client.get("/api/places/search", params={"q": 'Del"*; DROP TABLE places;--', "country": "IN"})
    assert r_weird.status_code == 200

    # Remaining requests up to limit=5 succeed, 6th returns 429
    # Wait: minimum-length 400s happen after _check_search_rate_limit, so 4 requests already recorded -> 5th ok, 6th 429
    r5 = rl_client.get("/api/places/search?q=Del")
    assert r5.status_code == 200
    r6 = rl_client.get("/api/places/search?q=Mum")
    assert r6.status_code == 429


def test_popular_detail_and_all_rows_valid_coords_and_tz(client):
    pop_resp = client.get("/api/places/popular")
    assert pop_resp.status_code == 200
    pop = pop_resp.json()
    assert len(pop) == 145
    assert all(isinstance(p["id"], int) and p["lat"] is not None for p in pop)

    detail = client.get("/api/places/1268561")
    assert detail.status_code == 200
    assert detail.json()["ascii_name"] == "Kakinada"
    assert client.get("/api/places/999999999").status_code == 404

    # Validate every row in the active SQLite database has valid lat, lon, and IANA tz
    valid_tzs = available_timezones()
    db_file = places_mod.resolve_db_path()
    conn = sqlite3.connect(f"file:{db_file}?mode=ro", uri=True)
    bad = 0
    count = 0
    for lat, lon, tz in conn.execute("SELECT lat, lon, tz FROM places"):
        count += 1
        if not (-90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0 and tz in valid_tzs):
            bad += 1
    conn.close()
    assert count >= 165
    assert bad == 0


def test_100_search_queries_p95_under_50ms():
    sample_queries = [
        ("ka", ""), ("kak", ""), ("del", ""), ("mum", ""), ("ben", ""),
        ("che", ""), ("kol", ""), ("hyd", ""), ("pun", ""), ("jai", ""),
        ("tir", "25"), ("ram", "36"), ("pur", ""), ("bad", ""), ("nag", "16"),
        ("vi", "02"), ("ko", "13"), ("ma", ""), ("ra", ""), ("sa", ""),
        ("दिल्ली", ""), ("मुंबई", ""), ("काकीनाडा", ""), ("लखनऊ", ""), ("कोलकाता", ""),
    ]
    # Warm up SQLite mmap/page cache with 1 query
    places_mod.search_places("Delhi", country="IN", limit=5)

    timings_ms = []
    for i in range(100):
        q, st = sample_queries[i % len(sample_queries)]
        t0 = time.perf_counter()
        places_mod.search_places(q, state=st, country="IN", limit=15)
        timings_ms.append((time.perf_counter() - t0) * 1000.0)

    timings_ms.sort()
    p95 = timings_ms[94]  # 95th percentile (0-indexed 94/99)
    assert p95 < 50.0, f"p95 latency {p95:.2f}ms exceeded 50ms threshold (max={timings_ms[-1]:.2f}ms)"


def test_timezones_and_place_id_endpoints(client):
    # 1. Kakinada on 2004-11-23 10:30 local -> 05:00 UTC
    kak = places_mod.get_place_by_id(1268561)
    assert kak is not None
    utc_kak = chart.to_utc(datetime(2004, 11, 23, 10, 30), kak["tz"])
    assert utc_kak == datetime(2004, 11, 23, 5, 0, tzinfo=timezone.utc)

    # 2. Pre-1970 India birth uses ZoneInfo historical offset (1943-06-01 War Time = UTC+6:30 -> 04:00 UTC)
    utc_1943 = chart.to_utc(datetime(1943, 6, 1, 10, 30), "Asia/Kolkata")
    assert utc_1943 == datetime(1943, 6, 1, 4, 0, tzinfo=timezone.utc)

    # 3. Overseas place (New York City, 5128581, America/New_York DST UTC-4 in July -> 14:30 UTC)
    nyc = places_mod.get_place_by_id(5128581)
    assert nyc is not None
    assert nyc["tz"] == "America/New_York"
    utc_nyc = chart.to_utc(datetime(2000, 7, 15, 10, 30), nyc["tz"])
    assert utc_nyc == datetime(2000, 7, 15, 14, 30, tzinfo=timezone.utc)

    # Endpoints accept place_id cleanly
    birth_kak = {
        "name": "Kiran",
        "birth_date": "2004-11-23",
        "birth_time": "10:30:00",
        "time_known": True,
        "place_id": 1268561,
    }
    assert client.post("/api/chart", json=birth_kak).status_code == 200
    assert client.post("/api/report", json=birth_kak).status_code == 200
    assert client.post("/api/match", json={"partner_a": birth_kak, "partner_b": {**birth_kak, "place_id": 5128581}}).status_code == 200
    assert client.get("/api/panchang?date=2004-11-23&place_id=1268561").status_code == 200
    assert client.get("/api/horoscope?moon_sign=Aries&day=today&place_id=1268561&lang=en").status_code == 200

    # Manual coordinates snapshot works when place_id is null
    manual_birth = {
        "name": "Manual",
        "birth_date": "1995-08-15",
        "birth_time": "10:30:00",
        "time_known": True,
        "city": "Custom Spot",
        "place_id": None,
        "lat": 16.5,
        "lon": 81.2,
        "tz": "Asia/Kolkata",
    }
    m_res = client.post("/api/chart", json=manual_birth)
    assert m_res.status_code == 200
    assert m_res.json()["chart"]["city"] == "Custom Spot"
