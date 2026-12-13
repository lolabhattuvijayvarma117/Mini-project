"""Property tests for the chart engine. No reference dataset is needed:
these check facts that must always hold."""

from datetime import datetime

import pytest
import swisseph as swe

import chart
from cities import city_info

DELHI = city_info("Delhi")


def test_sidereal_longitudes_in_range():
    jd = swe.julday(1995, 8, 15, 5.0)
    lons = chart.planet_longitudes(jd)
    assert all(0 <= v < 360 for v in lons.values())


def test_sun_moves_about_one_degree_per_day():
    jd = swe.julday(2024, 3, 1, 6.0)
    d1 = chart.planet_longitudes(jd)["Sun"]
    d2 = chart.planet_longitudes(jd + 1)["Sun"]
    daily = (d2 - d1) % 360
    assert 0.9 < daily < 1.1


def test_ayanamsha_in_expected_range_2020s():
    jd = swe.julday(2025, 1, 1, 0.0)
    assert 24.0 < chart.ayanamsha(jd) < 24.5


def test_ketu_is_opposite_rahu():
    chart_data = chart.calculate_chart("t", datetime(2000, 1, 1, 12, 0), DELHI)
    lons = {p["planet"]: p["longitude"] for p in chart_data["planets"]}
    assert abs(((lons["Ketu"] - lons["Rahu"]) % 360) - 180) < 0.01


def test_nakshatra_count_and_span():
    assert len(chart.NAKSHATRAS) == 27
    assert chart.NAK_SPAN == pytest.approx(13 + 1 / 3)
    assert chart.nakshatra_of(0.0) == ("Ashwini", 1)
    assert chart.nakshatra_of(359.9)[0] == "Revati"


def test_vimshottari_years_sum_to_120():
    assert sum(chart.VIMS_YEARS.values()) == 120


def test_dasha_timeline_covers_120_years():
    tl = chart.dasha_timeline(45.0, datetime(1990, 1, 1))
    assert sum(p["years"] for p in tl) == pytest.approx(120, abs=1e-3)
    for p in tl:
        assert sum(s["years"] for s in p["antardashas"]) == pytest.approx(p["years"], abs=1e-3)


def test_dasha_starts_at_moon_nakshatra_lord():
    # 0 degrees = Ashwini, lord Ketu; the first mahadasha must be Ketu.
    tl = chart.dasha_timeline(0.0, datetime(1990, 1, 1))
    assert tl[0]["lord"] == "Ketu"
    assert tl[0]["years"] == pytest.approx(7.0, abs=1e-6)


def test_unknown_time_uses_noon_and_is_flagged():
    data = chart.calculate_chart("t", datetime(1995, 8, 15, 3, 0), DELHI, time_known=False)
    assert data["time_known"] is False
    assert data["birth_local"].endswith("12:00")


def test_whole_sign_house_of_lagna_sign_is_one():
    data = chart.calculate_chart("t", datetime(1995, 8, 15, 10, 30), DELHI)
    lagna = data["lagna"]
    lagna_planet_houses = [p["house"] for p in data["planets"] if p["sign"] == lagna]
    assert all(h == 1 for h in lagna_planet_houses)


def test_now_uses_birth_city_timezone():
    from zoneinfo import ZoneInfo
    from datetime import datetime as dt
    local = chart.now_in_zone("Asia/Kolkata")
    expected = dt.now(ZoneInfo("Asia/Kolkata")).replace(tzinfo=None)
    assert local.tzinfo is None
    assert abs((local - expected).total_seconds()) < 5


def test_calculate_transits_all_nine_bodies_and_houses():
    natal = chart.calculate_chart("Asha", datetime(1995, 8, 15, 10, 30), DELHI)
    tokyo = city_info("Tokyo")
    when = datetime(2026, 12, 13, 9, 0)
    tr = chart.calculate_transits(natal, tokyo, when_local=when)
    assert tr["timezone"] == "Asia/Tokyo"
    assert tr["date_local"] == "2026-12-13 09:00"
    assert len(tr["planets"]) == 9
    names = [p["planet"] for p in tr["planets"]]
    assert set(names) == {"Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn", "Rahu", "Ketu"}
    by_name = {p["planet"]: p for p in tr["planets"]}
    assert abs(((by_name["Ketu"]["longitude"] - by_name["Rahu"]["longitude"]) % 360) - 180) < 0.05
    lagna_idx = chart.SIGNS.index(natal["lagna"])
    moon_idx = chart.SIGNS.index(natal["moon_sign"])
    for p in tr["planets"]:
        assert 1 <= p["house_from_lagna"] <= 12
        assert 1 <= p["house_from_moon"] <= 12
        s_idx = chart.SIGNS.index(p["sign"])
        assert p["house_from_lagna"] == ((s_idx - lagna_idx) % 12) + 1
        assert p["house_from_moon"] == ((s_idx - moon_idx) % 12) + 1
