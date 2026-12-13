"""Horoscope transit and daily reflection tables (transit_rules.csv, daily.csv)."""

from __future__ import annotations

import csv
from pathlib import Path

from guards import needs_referral, referral_message  # noqa: F401

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
TRANSIT_FILE = DATA_DIR / "transit_rules.csv"
DAILY_FILE = DATA_DIR / "daily.csv"


def load_transit_rules(lang: str = "en") -> dict[int, dict]:
    """Load T01..T12 Moon-transit-relative-to-natal-Moon cards keyed by house_from_moon (1..12)."""
    with open(TRANSIT_FILE, newline="", encoding="utf-8") as fh:
        rows = [dict(row) for row in csv.DictReader(fh)]
    out: dict[int, dict] = {}
    for row in rows:
        house = int(row["house_from_moon"])
        out[house] = {
            "rule_id": row["rule_id"],
            "house_from_moon": house,
            "mood": row["mood_hi"] if lang == "hi" else row["mood_en"],
            "outlook": row["outlook_hi"] if lang == "hi" else row["outlook_en"],
            "love": int(row["love_score"]),
            "career": int(row["career_score"]),
            "money": int(row["money_score"]),
            "energy": int(row["energy_score"]),
            "lucky_number": int(row["lucky_number"]),
            "lucky_colour": row["lucky_colour_hi"] if lang == "hi" else row["lucky_colour_en"],
            "lucky_colour_hex": row["lucky_colour_hex"],
        }
    return out


def load_daily(path: Path = DAILY_FILE) -> dict[str, dict]:
    with open(path, newline="", encoding="utf-8") as fh:
        return {row["moon_sign"]: dict(row) for row in csv.DictReader(fh)}


def daily_for_moon_sign(moon_sign: str, path: Path = DAILY_FILE) -> dict | None:
    return load_daily(path).get(moon_sign)
