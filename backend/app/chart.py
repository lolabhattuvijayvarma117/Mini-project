"""Chart engine: sidereal planet positions, Lagna, whole-sign houses and
Vimshottari dasha. Pure calculation, no external data files needed (the
pyswisseph library carries its own Moshier ephemeris)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from functools import lru_cache
import json
from pathlib import Path
from zoneinfo import ZoneInfo

import swisseph as swe

SIGNS = [
    "Aries", "Taurus", "Gemini", "Cancer", "Leo", "Virgo",
    "Libra", "Scorpio", "Sagittarius", "Capricorn", "Aquarius", "Pisces",
]

NAKSHATRAS = [
    "Ashwini", "Bharani", "Krittika", "Rohini", "Mrigashira", "Ardra",
    "Punarvasu", "Pushya", "Ashlesha", "Magha", "Purva Phalguni",
    "Uttara Phalguni", "Hasta", "Chitra", "Swati", "Vishakha", "Anuradha",
    "Jyeshtha", "Mula", "Purva Ashadha", "Uttara Ashadha", "Shravana",
    "Dhanishta", "Shatabhisha", "Purva Bhadrapada", "Uttara Bhadrapada",
    "Revati",
]

# Vimshottari order and years. Full cycle = 120 years.
VIMS_ORDER = ["Ketu", "Venus", "Sun", "Moon", "Mars", "Rahu", "Jupiter", "Saturn", "Mercury"]
VIMS_YEARS = {"Ketu": 7, "Venus": 20, "Sun": 6, "Moon": 10, "Mars": 7,
              "Rahu": 18, "Jupiter": 16, "Saturn": 19, "Mercury": 17}
NAK_SPAN = 360 / 27  # 13 deg 20 min

PLANETS = [
    ("Sun", swe.SUN), ("Moon", swe.MOON), ("Mars", swe.MARS),
    ("Mercury", swe.MERCURY), ("Jupiter", swe.JUPITER), ("Venus", swe.VENUS),
    ("Saturn", swe.SATURN), ("Rahu", swe.MEAN_NODE),
]

SIDEREAL_FLAGS = swe.FLG_SIDEREAL | swe.FLG_MOSEPH | swe.FLG_SPEED
swe.set_sid_mode(swe.SIDM_LAHIRI)


def sign_of(longitude: float) -> str:
    return SIGNS[int(longitude // 30) % 12]


def nakshatra_of(longitude: float) -> tuple[str, int]:
    """Return (nakshatra name, pada 1..4)."""
    idx = int(longitude // NAK_SPAN) % 27
    pada = int((longitude % NAK_SPAN) // (NAK_SPAN / 4)) + 1
    return NAKSHATRAS[idx], pada


def ayanamsha(jd: float) -> float:
    return swe.get_ayanamsa_ut(jd)


def now_in_zone(tz_name: str) -> datetime:
    """Current local time in the birth city's timezone, as a naive datetime.
    Dasha periods are dated in local time, so 'now' must be local too."""
    return datetime.now(ZoneInfo(tz_name)).replace(tzinfo=None)


def to_utc(local_dt: datetime, tz_name: str) -> datetime:
    """Attach the city's timezone and convert to UTC."""
    return local_dt.replace(tzinfo=ZoneInfo(tz_name)).astimezone(timezone.utc)


def planet_longitudes(jd: float) -> dict[str, float]:
    result = {}
    for name, pid in PLANETS:
        values, _ret_flag = swe.calc_ut(jd, pid, SIDEREAL_FLAGS)
        result[name] = values[0] % 360
    result["Ketu"] = (result["Rahu"] + 180) % 360
    return result


def ascendant(jd: float, lat: float, lon: float) -> float:
    _cusps, ascmc = swe.houses_ex(jd, lat, lon, b"P", swe.FLG_SIDEREAL)
    return ascmc[0] % 360


def dasha_timeline(moon_lon: float, birth_utc: datetime) -> list[dict]:
    """Mahadasha list (with antardashas) starting at birth, covering 120 years."""
    idx = int(moon_lon // NAK_SPAN) % 27
    lord = VIMS_ORDER[idx % 9]
    elapsed_fraction = (moon_lon % NAK_SPAN) / NAK_SPAN
    first_remaining = VIMS_YEARS[lord] * (1 - elapsed_fraction)

    periods = []
    start = birth_utc
    current_lord = lord
    years = first_remaining
    total = 0.0
    while total < 120 - 1e-9:
        if total + years > 120:
            years = 120 - total
        end = start + timedelta(days=years * 365.25)
        periods.append({
            "lord": current_lord,
            "years": round(years, 4),
            "start": start,
            "end": end,
            "antardashas": _antardashas(current_lord, years, start),
        })
        total += years
        start = end
        current_lord = VIMS_ORDER[(VIMS_ORDER.index(current_lord) + 1) % 9]
        years = VIMS_YEARS[current_lord]
    return periods


def _antardashas(maha_lord: str, maha_years: float, maha_start: datetime) -> list[dict]:
    subs = []
    start = maha_start
    k = VIMS_ORDER.index(maha_lord)
    for i in range(9):
        sub_lord = VIMS_ORDER[(k + i) % 9]
        sub_years = maha_years * VIMS_YEARS[sub_lord] / 120
        end = start + timedelta(days=sub_years * 365.25)
        subs.append({"lord": sub_lord, "years": round(sub_years, 4), "start": start, "end": end})
        start = end
    return subs


def current_dasha(timeline: list[dict], when: datetime) -> tuple[dict | None, dict | None]:
    for maha in timeline:
        if maha["start"] <= when < maha["end"]:
            for sub in maha["antardashas"]:
                if sub["start"] <= when < sub["end"]:
                    return maha, sub
            return maha, None
    return None, None


def calculate_chart(name: str, local_date: datetime, city: dict,
                    time_known: bool = True) -> dict:
    """Main entry point. Returns a plain dict (JSON-friendly)."""
    if not time_known:
        local_date = local_date.replace(hour=12, minute=0)
    birth_utc = to_utc(local_date, city["tz"])
    hour_ut = birth_utc.hour + birth_utc.minute / 60 + birth_utc.second / 3600
    jd = swe.julday(birth_utc.year, birth_utc.month, birth_utc.day, hour_ut)

    lons = planet_longitudes(jd)
    asc = ascendant(jd, city["lat"], city["lon"])
    lagna_sign_index = int(asc // 30) % 12

    planets = []
    for pname, plon in lons.items():
        psign = sign_of(plon)
        house = (SIGNS.index(psign) - lagna_sign_index) % 12 + 1  # whole-sign
        nak, pada = nakshatra_of(plon)
        planets.append({
            "planet": pname,
            "longitude": round(plon, 2),
            "sign": psign,
            "house": house,
            "nakshatra": nak,
            "pada": pada,
        })

    timeline = dasha_timeline(lons["Moon"], local_date.replace(tzinfo=None))
    maha, sub = current_dasha(timeline, now_in_zone(city["tz"]))

    return {
        "name": name,
        "birth_local": local_date.strftime("%Y-%m-%d %H:%M"),
        "time_known": time_known,
        "city": city["display"],
        "ayanamsha": round(ayanamsha(jd), 4),
        "lagna": sign_of(asc),
        "lagna_degree": round(asc % 30, 2),
        "moon_sign": sign_of(lons["Moon"]),
        "moon_longitude": round(lons["Moon"], 2),
        "sun_sign": sign_of(lons["Sun"]),
        "planets": planets,
        "house_of": {p["planet"]: p["house"] for p in planets},
        "sign_of": {p["planet"]: p["sign"] for p in planets},
        "mahadasha": maha["lord"] if maha else None,
        "antardasha": sub["lord"] if sub else None,
        "dasha_timeline": timeline,
    }


# ---------- Dosha checks (deterministic, non-fear-based) ----------

MANGLIK_HOUSES = {1, 2, 4, 7, 8, 12}
CLASSICAL_PLANETS = ("Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn")


def check_doshas(chart_data: dict, as_of: datetime | None = None) -> list[dict]:
    """Deterministic checks for Manglik, Kaal Sarpa and Sade Sati.
    Every entry records the exact astronomical/house condition checked and a calm,
    plain-language explanation without fear-based claims."""
    mars_house = chart_data["house_of"]["Mars"]
    manglik = mars_house in MANGLIK_HOUSES

    lons = {p["planet"]: p["longitude"] for p in chart_data["planets"]}
    rahu_lon = lons["Rahu"]
    ketu_lon = lons["Ketu"]
    # Arc from Rahu -> Ketu is 180 deg; check if all 7 planets fall strictly inside one half.
    rel_from_rahu = [(lons[p] - rahu_lon) % 360 for p in CLASSICAL_PLANETS]
    ketu_rel = (ketu_lon - rahu_lon) % 360  # ~180.0
    in_rahu_to_ketu = all(0.0 < d < ketu_rel for d in rel_from_rahu)
    in_ketu_to_rahu = all(ketu_rel < d < 360.0 for d in rel_from_rahu)
    kaal_sarpa = in_rahu_to_ketu or in_ketu_to_rahu

    when_utc = (as_of or datetime.now(timezone.utc))
    if when_utc.tzinfo is None:
        when_utc = when_utc.replace(tzinfo=timezone.utc)
    else:
        when_utc = when_utc.astimezone(timezone.utc)
    jd_now = swe.julday(
        when_utc.year, when_utc.month, when_utc.day,
        when_utc.hour + when_utc.minute / 60 + when_utc.second / 3600,
    )
    saturn_now_sign = sign_of(planet_longitudes(jd_now)["Saturn"])
    moon_idx = SIGNS.index(chart_data["moon_sign"])
    sat_idx = SIGNS.index(saturn_now_sign)
    rel_moon = (sat_idx - moon_idx) % 12
    sade_sati_phase = {11: "Rising (12th from Moon)", 0: "Peak (1st from Moon)",
                       1: "Setting (2nd from Moon)"}.get(rel_moon)
    sade_sati = sade_sati_phase is not None

    return [
        {
            "name": "Manglik (Kuja Dosha)",
            "present": manglik,
            "condition": f"Mars in house {mars_house} from Lagna (checked houses: 1, 2, 4, 7, 8, 12)",
            "summary": (
                "Mars sits in one of the houses traditionally checked for strong assertive energy in partnerships. "
                "In practice, many charts show balancing factors and communication habits matter far more than a single placement."
                if manglik else
                "Mars is outside the houses checked for Manglik placement from Lagna."
            ),
        },
        {
            "name": "Kaal Sarpa",
            "present": kaal_sarpa,
            "condition": (
                f"All 7 classical planets between Rahu ({rahu_lon:.1f}°) and Ketu ({ketu_lon:.1f}°)"
                if kaal_sarpa else
                f"Classical planets span both sides of the Rahu ({rahu_lon:.1f}°) – Ketu ({ketu_lon:.1f}°) axis"
            ),
            "summary": (
                "All seven classical planets fall within one half of the Rahu–Ketu axis. "
                "Traditional readings describe this as a focused, single-track period of learning rather than anything harmful."
                if kaal_sarpa else
                "Planets are distributed across both halves of the Rahu–Ketu nodal axis."
            ),
        },
        {
            "name": "Sade Sati",
            "present": sade_sati,
            "condition": (
                f"Transit Saturn in {saturn_now_sign} vs natal Moon in {chart_data['moon_sign']} ({sade_sati_phase})"
                if sade_sati else
                f"Transit Saturn in {saturn_now_sign} vs natal Moon in {chart_data['moon_sign']} (outside 12th/1st/2nd)"
            ),
            "summary": (
                f"Saturn is currently in its {sade_sati_phase.lower()} phase relative to your Moon sign. "
                "Tradition treats this 7.5-year cycle as a time of patient restructuring, maturity and realistic effort."
                if sade_sati else
                "Transit Saturn is not currently in the three signs surrounding your natal Moon."
            ),
        },
    ]


# ---------- Panchang ----------

TITHI_NAMES = [
    "Pratipada", "Dwitiya", "Tritiya", "Chaturthi", "Panchami",
    "Shashthi", "Saptami", "Ashtami", "Navami", "Dashami",
    "Ekadashi", "Dwadashi", "Trayodashi", "Chaturdashi", "Purnima",
    "Pratipada", "Dwitiya", "Tritiya", "Chaturthi", "Panchami",
    "Shashthi", "Saptami", "Ashtami", "Navami", "Dashami",
    "Ekadashi", "Dwadashi", "Trayodashi", "Chaturdashi", "Amavasya",
]

YOGA_NAMES = [
    "Vishkumbha", "Priti", "Ayushman", "Saubhagya", "Shobhana",
    "Atiganda", "Sukarma", "Dhriti", "Shula", "Ganda",
    "Vriddhi", "Dhruva", "Vyaghata", "Harshana", "Vajra",
    "Siddhi", "Vyatipata", "Variyan", "Parigha", "Shiva",
    "Siddha", "Sadhya", "Shubha", "Shukla", "Brahma",
    "Indra", "Vaidhriti",
]

MOVABLE_KARANAS = ["Bava", "Balava", "Kaulava", "Taitila", "Garaja", "Vanija", "Vishti"]
VARA_VEDIC = {
    0: "Somavara (Monday)", 1: "Mangalavara (Tuesday)", 2: "Budhavara (Wednesday)",
    3: "Guruvara (Thursday)", 4: "Shukravara (Friday)", 5: "Shanivara (Saturday)",
    6: "Ravivara (Sunday)",
}


def _karana_name(karana_index_0_to_59: int) -> str:
    if karana_index_0_to_59 == 0:
        return "Kimstughna"
    if karana_index_0_to_59 == 57:
        return "Shakuni"
    if karana_index_0_to_59 == 58:
        return "Chatushpada"
    if karana_index_0_to_59 == 59:
        return "Naga"
    return MOVABLE_KARANAS[(karana_index_0_to_59 - 1) % 7]


LUNAR_MONTHS = [
    "Chaitra", "Vaishakha", "Jyeshtha", "Ashadha",
    "Shravana", "Bhadrapada", "Ashwin", "Kartika",
    "Margashirsha", "Pausha", "Magha", "Phalguna",
]

RITU_NAMES = [
    "Vasanta (Spring)", "Grishma (Summer)", "Varsha (Monsoon)",
    "Sharad (Autumn)", "Hemanta (Pre-winter)", "Shishira (Winter)",
]


def _jd_to_local_str(jd: float, tz_name: str, base_date: datetime | None = None) -> str:
    y, m, d, hr = swe.revjul(jd)
    utc_dt = datetime(y, m, d, tzinfo=timezone.utc) + timedelta(hours=hr)
    loc = utc_dt.astimezone(ZoneInfo(tz_name))
    if base_date is not None and loc.date() > base_date.date():
        return f"Next day {loc.strftime('%H:%M')}"
    return loc.strftime("%H:%M")


def _nakshatra_end_jd(jd_start: float, current_nak_idx: int) -> float:
    """Bisect forward up to 36h to find exact JD when Moon leaves current_nak_idx."""
    target = ((current_nak_idx + 1) * NAK_SPAN) % 360

    def signed_delta(jd_val: float) -> float:
        mlon = planet_longitudes(jd_val)["Moon"]
        return ((mlon - target + 180.0) % 360.0) - 180.0

    lo = jd_start
    hi = jd_start + 1 / 24.0
    for _ in range(40):
        if signed_delta(hi) >= 0:
            break
        lo = hi
        hi += 1 / 24.0
    for _ in range(22):
        mid = (lo + hi) / 2
        if signed_delta(mid) < 0:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def _preceding_new_moon_jd(jd_ref: float) -> float:
    """Find the New Moon JD immediately preceding jd_ref (within ~31 days)."""
    def elong_signed(jd_val: float) -> float:
        lons = planet_longitudes(jd_val)
        return ((lons["Moon"] - lons["Sun"] + 180.0) % 360.0) - 180.0

    # Walk backward by 1-day steps until elongation crosses 0 (Moon behind Sun)
    cur = jd_ref
    cur_e = elong_signed(cur)
    for _ in range(32):
        prev = cur - 1.0
        prev_e = elong_signed(prev)
        if prev_e <= 0.0 <= cur_e and (cur_e - prev_e) < 180.0:
            lo, hi = prev, cur
            for _ in range(22):
                mid = (lo + hi) / 2
                if elong_signed(mid) < 0:
                    lo = mid
                else:
                    hi = mid
            return (lo + hi) / 2
        cur, cur_e = prev, prev_e
    return jd_ref


def _rise_or_set(jd_mid: float, flag: int, city: dict) -> str | None:
    try:
        res, tret = swe.rise_trans(
            jd_mid, swe.SUN, flag | swe.BIT_DISC_CENTER,
            (city["lon"], city["lat"], 0.0), 0.0, 0.0, swe.FLG_MOSEPH,
        )
        if res == 0 and tret[0] > 0:
            return _jd_to_local_str(tret[0], city["tz"])
    except Exception:
        return None
    return None


def calculate_panchang(local_dt: datetime, city: dict) -> dict:
    """Compute traditional Panchang elements for local_dt in city using swisseph."""
    utc_dt = to_utc(local_dt.replace(tzinfo=None), city["tz"])
    hour_ut = utc_dt.hour + utc_dt.minute / 60 + utc_dt.second / 3600
    jd = swe.julday(utc_dt.year, utc_dt.month, utc_dt.day, hour_ut)

    lons = planet_longitudes(jd)
    sun_lon = lons["Sun"]
    moon_lon = lons["Moon"]

    diff = (moon_lon - sun_lon) % 360
    tithi_idx = int(diff // 12)  # 0..29
    paksha = "Shukla" if tithi_idx < 15 else "Krishna"
    tithi = f"{paksha} {TITHI_NAMES[tithi_idx]}"

    nak_idx = int(moon_lon // NAK_SPAN) % 27
    nak_name, pada = nakshatra_of(moon_lon)
    nak_end_jd = _nakshatra_end_jd(jd, nak_idx)
    nakshatra_end_local = _jd_to_local_str(nak_end_jd, city["tz"], base_date=local_dt)

    yoga_idx = int(((sun_lon + moon_lon) % 360) // NAK_SPAN) % 27
    karana_idx = int(diff // 6) % 60

    # Tropical Sun longitude for Ayan (Uttarayana/Dakshinayana) and Ritu (season)
    trop_vals, _ = swe.calc_ut(jd, swe.SUN, swe.FLG_MOSEPH | swe.FLG_SPEED)
    trop_sun = trop_vals[0] % 360
    ayan = "Uttarayana" if (trop_sun >= 270.0 or trop_sun < 90.0) else "Dakshinayana"
    # 330..30 Vasanta (0), 30..90 Grishma (1), 90..150 Varsha (2),
    # 150..210 Sharad (3), 210..270 Hemanta (4), 270..330 Shishira (5)
    ritu_idx = int(((trop_sun + 30.0) % 360.0) // 60.0)
    ritu = RITU_NAMES[ritu_idx]

    # Lunar months (Amanta & Purnimanta) and Samvat years from preceding New Moon
    nm_jd = _preceding_new_moon_jd(jd)
    sun_at_nm = planet_longitudes(nm_jd)["Sun"]
    sun_sign_at_nm = int(sun_at_nm // 30) % 12
    amanta_idx = (sun_sign_at_nm + 1) % 12
    amanta_month = LUNAR_MONTHS[amanta_idx]
    purnimanta_month = amanta_month if paksha == "Shukla" else LUNAR_MONTHS[(amanta_idx + 1) % 12]

    # Shaka and Vikram Samvat (year starts at Chaitra Shukla 1)
    before_chaitra = (local_dt.month <= 4) and (amanta_idx >= 9)
    shaka_samvat = local_dt.year - (79 if before_chaitra else 78)
    vikram_samvat = local_dt.year + (56 if before_chaitra else 57)

    # Local sunrise & sunset via swisseph
    midnight_local = local_dt.replace(hour=0, minute=0, second=0, microsecond=0, tzinfo=None)
    midnight_utc = to_utc(midnight_local, city["tz"])
    jd_mid = swe.julday(
        midnight_utc.year, midnight_utc.month, midnight_utc.day,
        midnight_utc.hour + midnight_utc.minute / 60 + midnight_utc.second / 3600,
    )
    sunrise_local = _rise_or_set(jd_mid, swe.CALC_RISE, city)
    sunset_local = _rise_or_set(jd_mid, swe.CALC_SET, city)

    return {
        "date_local": local_dt.strftime("%Y-%m-%d %H:%M"),
        "city": city["display"],
        "vara": VARA_VEDIC[local_dt.weekday()],
        "tithi": tithi,
        "tithi_number": tithi_idx + 1,
        "paksha": paksha,
        "nakshatra": nak_name,
        "pada": pada,
        "nakshatra_end_local": nakshatra_end_local,
        "yoga": YOGA_NAMES[yoga_idx],
        "karana": _karana_name(karana_idx),
        "ritu": ritu,
        "ayan": ayan,
        "amanta_month": amanta_month,
        "purnimanta_month": purnimanta_month,
        "shaka_samvat": shaka_samvat,
        "vikram_samvat": vikram_samvat,
        "sun_longitude": round(sun_lon, 2),
        "moon_longitude": round(moon_lon, 2),
        "sunrise_local": sunrise_local or "N/A",
        "sunset_local": sunset_local or "N/A",
    }


def transit_moon_sign(local_dt: datetime, city: dict) -> str:
    """Sidereal Moon sign at local_dt in city."""
    utc_dt = to_utc(local_dt.replace(tzinfo=None), city["tz"])
    hour_ut = utc_dt.hour + utc_dt.minute / 60 + utc_dt.second / 3600
    jd = swe.julday(utc_dt.year, utc_dt.month, utc_dt.day, hour_ut)
    return sign_of(planet_longitudes(jd)["Moon"])


def calculate_transits(
    chart_data: dict,
    city: dict,
    when_local: datetime | None = None,
) -> dict:
    """Compute sidereal transit positions of all 9 bodies in the user's timezone."""
    dt_local = (when_local or now_in_zone(city["tz"])).replace(tzinfo=None)
    utc_dt = to_utc(dt_local, city["tz"])
    hour_ut = utc_dt.hour + utc_dt.minute / 60 + utc_dt.second / 3600
    jd = swe.julday(utc_dt.year, utc_dt.month, utc_dt.day, hour_ut)
    lons = planet_longitudes(jd)

    lagna_idx = SIGNS.index(chart_data["lagna"])
    moon_idx = SIGNS.index(chart_data["moon_sign"])

    bodies: list[dict] = []
    for pname, plon in lons.items():
        psign = sign_of(plon)
        s_idx = SIGNS.index(psign)
        nak, pada = nakshatra_of(plon)
        bodies.append({
            "planet": pname,
            "longitude": round(plon, 2),
            "sign": psign,
            "nakshatra": nak,
            "pada": pada,
            "house_from_lagna": ((s_idx - lagna_idx) % 12) + 1,
            "house_from_moon": ((s_idx - moon_idx) % 12) + 1,
        })

    return {
        "date_local": dt_local.strftime("%Y-%m-%d %H:%M"),
        "timezone": city["tz"],
        "planets": bodies,
    }


def upcoming_dasha_transitions(timeline: list[dict], when: datetime, months: int = 12) -> dict:
    """Return active Mahadasha/Antardasha plus any dasha shifts in the next `months` months."""
    maha, sub = current_dasha(timeline, when)
    horizon = when + timedelta(days=int(round(months * 30.4375)))
    changes: list[dict] = []
    for m in timeline:
        if when < m["start"] <= horizon:
            changes.append({
                "level": "Mahadasha",
                "lord": m["lord"],
                "parent_lord": m["lord"],
                "starts_on": m["start"].strftime("%Y-%m-%d"),
            })
        for s in m["antardashas"]:
            if when < s["start"] <= horizon:
                changes.append({
                    "level": "Antardasha",
                    "lord": s["lord"],
                    "parent_lord": m["lord"],
                    "starts_on": s["start"].strftime("%Y-%m-%d"),
                })
    changes.sort(key=lambda c: c["starts_on"])
    return {
        "current_mahadasha": maha["lord"] if maha else None,
        "current_antardasha": sub["lord"] if sub else None,
        "mahadasha_end": maha["end"].strftime("%Y-%m-%d") if maha else None,
        "antardasha_end": sub["end"].strftime("%Y-%m-%d") if sub else None,
        "changes_next_12m": changes,
    }


# ---------- Ashtakoota Kundli Matching (36 points) ----------
# Reference: B.V. Raman, 'Muhurtha (Electional Astrology)' and 'Muhurta Chintamani'.
# Lookup tables stored in data/ashtakoota.json.

ASHTAKOOTA_FILE = Path(__file__).resolve().parent.parent / "data" / "ashtakoota.json"


@lru_cache(maxsize=None)
def _load_ashtakoota_tables(path: Path = ASHTAKOOTA_FILE) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _vashya_group(sign: str, degree_in_sign: float | None = None) -> str:
    if sign in ("Aries", "Taurus"):
        return "Chatushpada"
    if sign in ("Gemini", "Virgo", "Libra", "Aquarius"):
        return "Manava"
    if sign in ("Cancer", "Pisces"):
        return "Jalachara"
    if sign == "Leo":
        return "Vanachara"
    if sign == "Scorpio":
        return "Keeta"
    if sign == "Sagittarius":
        # First half (0-15 deg) Manava, second half (15-30 deg) Chatushpada
        return "Manava" if (degree_in_sign is None or degree_in_sign < 15.0) else "Chatushpada"
    if sign == "Capricorn":
        # First half (0-15 deg) Chatushpada, second half (15-30 deg) Jalachara
        return "Chatushpada" if (degree_in_sign is None or degree_in_sign < 15.0) else "Jalachara"
    raise ValueError(f"Unknown sign: {sign}")


def _moon_details(chart_data: dict) -> tuple[str, str, float | None]:
    moon = next(p for p in chart_data["planets"] if p["planet"] == "Moon")
    deg_in_sign = moon["longitude"] % 30 if "longitude" in moon else None
    return chart_data["moon_sign"], moon["nakshatra"], deg_in_sign


def calculate_ashtakoota(chart_a: dict, chart_b: dict,
                         tables_path: Path = ASHTAKOOTA_FILE) -> dict:
    """Compute all 8 Ashtakoota compatibility scores (total / 36).
    Convention: chart_a = Partner A (Bride position), chart_b = Partner B (Groom position)."""
    tables = _load_ashtakoota_tables(tables_path)
    sign_a, nak_a, deg_a = _moon_details(chart_a)
    sign_b, nak_b, deg_b = _moon_details(chart_b)

    # 1. Varna (max 1)
    varna_a = tables["sign_varna"][sign_a]
    varna_b = tables["sign_varna"][sign_b]
    rank = tables["varna_rank"]
    varna_score = 1.0 if rank[varna_b] >= rank[varna_a] else 0.0

    # 2. Vashya (max 2) -- TODO: see data/ashtakoota.json for regional partial-score variants
    vashya_a = _vashya_group(sign_a, deg_a)
    vashya_b = _vashya_group(sign_b, deg_b)
    vashya_score = float(tables["vashya_matrix"][vashya_a][vashya_b])

    # 3. Tara (max 3) -- 3, 5, 7 are inauspicious; 1, 2, 4, 6, 8, 9 auspicious
    idx_a = NAKSHATRAS.index(nak_a)
    idx_b = NAKSHATRAS.index(nak_b)
    tara_ab = (((idx_b - idx_a) % 27) + 1) % 9 or 9
    tara_ba = (((idx_a - idx_b) % 27) + 1) % 9 or 9
    bad_taras = {3, 5, 7}
    good_ab = tara_ab not in bad_taras
    good_ba = tara_ba not in bad_taras
    if good_ab and good_ba:
        tara_score = 3.0
    elif good_ab or good_ba:
        tara_score = 1.5
    else:
        tara_score = 0.0

    # 4. Yoni (max 4)
    yoni_a = tables["nakshatra_yoni"][nak_a]
    yoni_b = tables["nakshatra_yoni"][nak_b]
    enemies = {frozenset(pair) for pair in tables["yoni_enemies"]}
    friendly = {frozenset(pair) for pair in tables["yoni_friendly"]}
    pair_yoni = frozenset([yoni_a, yoni_b])
    if yoni_a == yoni_b:
        yoni_score = 4.0
    elif pair_yoni in enemies:
        yoni_score = 0.0
    elif pair_yoni in friendly:
        yoni_score = 3.0
    else:
        yoni_score = 2.0

    # 5. Graha Maitri (max 5)
    lord_a = tables["sign_lord"][sign_a]
    lord_b = tables["sign_lord"][sign_b]
    pf = tables["planetary_friendship"]

    def _rel(l1: str, l2: str) -> str:
        if l1 == l2 or l2 in pf[l1]["friends"]:
            return "friend"
        if l2 in pf[l1]["neutral"]:
            return "neutral"
        return "enemy"

    rel_pair = frozenset([_rel(lord_a, lord_b), _rel(lord_b, lord_a)])
    if lord_a == lord_b or rel_pair == {"friend"}:
        maitri_score = 5.0
    elif rel_pair == {"friend", "neutral"}:
        maitri_score = 4.0
    elif rel_pair == {"neutral"} or rel_pair == {"friend", "enemy"}:
        maitri_score = 3.0 if rel_pair == {"neutral"} else 1.0
    elif rel_pair == {"neutral", "enemy"}:
        maitri_score = 0.5
    else:
        maitri_score = 0.0

    # 6. Gana (max 6) -- TODO: see data/ashtakoota.json for Deva/Manushya directional variant
    gana_a = tables["nakshatra_gana"][nak_a]
    gana_b = tables["nakshatra_gana"][nak_b]
    gana_score = float(tables["gana_matrix"][gana_a][gana_b])

    # 7. Bhakoot (max 7) -- 2/12, 5/9, 6/8 score 0; 1/1, 1/7, 3/11, 4/10 score 7
    s_a = SIGNS.index(sign_a)
    s_b = SIGNS.index(sign_b)
    diff_ab = ((s_b - s_a) % 12) + 1
    bhakoot_bad = {2, 5, 6, 8, 9, 12}
    bhakoot_score = 0.0 if diff_ab in bhakoot_bad else 7.0

    # 8. Nadi (max 8)
    nadi_a = tables["nakshatra_nadi"][nak_a]
    nadi_b = tables["nakshatra_nadi"][nak_b]
    nadi_score = 8.0 if nadi_a != nadi_b else 0.0

    kootas = [
        {"koota": "Varna", "partner_a": varna_a, "partner_b": varna_b,
         "score": varna_score, "max": 1, "note": "Temperament & work approach"},
        {"koota": "Vashya", "partner_a": vashya_a, "partner_b": vashya_b,
         "score": vashya_score, "max": 2, "note": "Mutual adaptability"},
        {"koota": "Tara", "partner_a": f"{nak_a} (T{tara_ab})", "partner_b": f"{nak_b} (T{tara_ba})",
         "score": tara_score, "max": 3, "note": "Star rhythm compatibility"},
        {"koota": "Yoni", "partner_a": yoni_a, "partner_b": yoni_b,
         "score": yoni_score, "max": 4, "note": "Instinctive rapport"},
        {"koota": "Graha Maitri", "partner_a": lord_a, "partner_b": lord_b,
         "score": maitri_score, "max": 5, "note": "Mental & Moon-lord harmony"},
        {"koota": "Gana", "partner_a": gana_a, "partner_b": gana_b,
         "score": gana_score, "max": 6, "note": "Core nature alignment"},
        {"koota": "Bhakoot", "partner_a": sign_a, "partner_b": sign_b,
         "score": bhakoot_score, "max": 7, "note": f"Relative Moon distance ({diff_ab})"},
        {"koota": "Nadi", "partner_a": nadi_a, "partner_b": nadi_b,
         "score": nadi_score, "max": 8, "note": "Vitality & constitution"},
    ]
    total = round(sum(k["score"] for k in kootas), 2)
    return {
        "kootas": kootas,
        "total": total,
        "max_total": 36,
        "reference": tables["_comment"],
    }
