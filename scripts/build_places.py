#!/usr/bin/env python3
"""Build backend/data/places.sqlite from official GeoNames dump files.

Downloads (with local caching):
  - IN.zip (all populated places in India)
  - cities15000.zip (major cities worldwide, population >= 15,000)
  - admin1CodesASCII.txt
  - admin2Codes.txt
  - countryInfo.txt

Source: https://download.geonames.org/export/dump/ (CC BY 4.0)
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sqlite3
import sys
import urllib.request
import zipfile
from collections import Counter
from pathlib import Path
from zoneinfo import available_timezones

BASE_URL = "https://download.geonames.org/export/dump/"
DUMP_FILES = (
    "IN.zip",
    "cities15000.zip",
    "admin1CodesASCII.txt",
    "admin2Codes.txt",
    "countryInfo.txt",
)

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CACHE_DIR = ROOT / ".cache" / "geonames"
DEFAULT_OUTPUT = ROOT / "backend" / "data" / "places.sqlite"
DEFAULT_FIXTURE = ROOT / "backend" / "data" / "places_fixture.sqlite"

EXCLUDED_FEATURE_CODES = {"PPLH", "PPLQ"}
DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")

# Authoritative 28 States + 8 Union Territories of India mapped to GeoNames IN admin1 codes.
# Verified against current official status (Telangana=40, Ladakh=41, merged DNH&DD=52).
INDIA_ADMIN1_MAP: dict[str, tuple[str, str]] = {
    # 28 States
    "02": ("Andhra Pradesh", "state"),
    "30": ("Arunachal Pradesh", "state"),
    "03": ("Assam", "state"),
    "34": ("Bihar", "state"),
    "37": ("Chhattisgarh", "state"),
    "33": ("Goa", "state"),
    "09": ("Gujarat", "state"),
    "10": ("Haryana", "state"),
    "11": ("Himachal Pradesh", "state"),
    "38": ("Jharkhand", "state"),
    "19": ("Karnataka", "state"),
    "13": ("Kerala", "state"),
    "35": ("Madhya Pradesh", "state"),
    "16": ("Maharashtra", "state"),
    "17": ("Manipur", "state"),
    "18": ("Meghalaya", "state"),
    "31": ("Mizoram", "state"),
    "20": ("Nagaland", "state"),
    "21": ("Odisha", "state"),
    "23": ("Punjab", "state"),
    "24": ("Rajasthan", "state"),
    "29": ("Sikkim", "state"),
    "25": ("Tamil Nadu", "state"),
    "40": ("Telangana", "state"),
    "26": ("Tripura", "state"),
    "36": ("Uttar Pradesh", "state"),
    "39": ("Uttarakhand", "state"),
    "28": ("West Bengal", "state"),
    # 8 Union Territories
    "01": ("Andaman and Nicobar Islands", "ut"),
    "05": ("Chandigarh", "ut"),
    "52": ("Dadra and Nagar Haveli and Daman and Diu", "ut"),
    "07": ("Delhi", "ut"),
    "12": ("Jammu and Kashmir", "ut"),
    "41": ("Ladakh", "ut"),
    "14": ("Lakshadweep", "ut"),
    "22": ("Puducherry", "ut"),
}

# Supplementary Devanagari names for popular Indian cities where GeoNames IN.txt omits Devanagari alternates.
EXTRA_DEVANAGARI_NAMES: dict[int, list[str]] = {
    1268561: ["काकीनाडा", "काकिनाडा"],        # Kakinada
    1253102: ["विशाखापत्तनम", "विशाखापटनम"],  # Visakhapatnam
    1258847: ["राजकोट"],                      # Rajkot
    1254361: ["त्रिशूर"],                      # Thrissur
    1278985: ["अलप्पुझा", "अलेप्पी"],           # Alappuzha
    1267616: ["कासरगोड"],                     # Kasaragod
    1268008: ["कन्याकुमारी"],                   # Kanyakumari
    1269934: ["होसुर", "होसूर"],                # Hosur
    1254390: ["तिरुचेंदूर"],                    # Tiruchendur
    1254365: ["तिरुवन्नामलाई"],                # Tiruvannamalai
    1269920: ["हुबली", "हुब्बल्ली"],             # Hubballi
    1273413: ["दावणगेरे"],                     # Davangere
    1254089: ["तुमकुर", "तुमकूरु"],              # Tumakuru
    1274220: ["चिक्कमगलूरु", "चिकमगलूर"],        # Chikkamagaluru
    1258932: ["राजमुंदरी", "राजमहेंद्रवरम"],      # Rajahmundry
    1267755: ["करीमनगर"],                     # Karimnagar
    1261258: ["निजामाबाद"],                    # Nizamabad
    1264588: ["मडगांव"],                      # Margao
    1253367: ["वास्को द गामा"],                # Vasco da Gama
    1266285: ["कोल्हापुर"],                    # Kolhapur
    1254360: ["तिरुचिरापल्ली"],                  # Tiruchirappalli
    1254368: ["तिरुपति"],                      # Tirupati
    1270668: ["गुंटूर"],                       # Guntur
    1261641: ["नेल्लोर"],                      # Nellore
    1252948: ["वारंगल"],                       # Warangal
    1265014: ["कुर्नूल"],                       # Kurnool
    1278610: ["अनंतपुर"],                      # Anantapur
}


def download_dumps(cache_dir: Path, force: bool = False) -> None:
    cache_dir.mkdir(parents=True, exist_ok=True)
    for fname in DUMP_FILES:
        dest = cache_dir / fname
        if dest.exists() and dest.stat().st_size > 0 and not force:
            continue
        url = BASE_URL + fname
        tmp = dest.with_suffix(dest.suffix + ".part")
        print(f"Downloading {url} -> {dest} ...")
        req = urllib.request.Request(url, headers={"User-Agent": "JyotiPlacesBuilder/1.0"})
        with urllib.request.urlopen(req, timeout=180) as resp, open(tmp, "wb") as out:
            while True:
                chunk = resp.read(1024 * 64)
                if not chunk:
                    break
                out.write(chunk)
        os.replace(tmp, dest)


def load_country_info(path: Path) -> dict[str, str]:
    countries: dict[str, str] = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            if not line.strip() or line.startswith("#"):
                continue
            parts = line.rstrip("\n").split("\t")
            if len(parts) >= 5 and parts[0]:
                countries[parts[0]] = parts[4].strip()
    return countries


def load_admin_codes(path: Path) -> dict[str, str]:
    mapping: dict[str, str] = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            if not line.strip() or line.startswith("#"):
                continue
            parts = line.rstrip("\n").split("\t")
            if len(parts) >= 3 and parts[0]:
                mapping[parts[0]] = (parts[2] or parts[1]).strip()
            elif len(parts) >= 2 and parts[0]:
                mapping[parts[0]] = parts[1].strip()
    return mapping


def iter_geonames_zip(zip_path: Path, inner_name: str):
    with zipfile.ZipFile(zip_path) as zf:
        with zf.open(inner_name) as fh:
            for raw in fh:
                parts = raw.decode("utf-8").rstrip("\n").split("\t")
                if len(parts) >= 19:
                    yield parts[:19]


def load_legacy_cities() -> dict[str, tuple[float, float, str]]:
    app_dir = ROOT / "backend" / "app"
    if str(app_dir) not in sys.path:
        sys.path.insert(0, str(app_dir))
    import cities as legacy_cities

    return legacy_cities.CITIES


def create_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        DROP TABLE IF EXISTS popular_places;
        DROP TABLE IF EXISTS places_fts;
        DROP TABLE IF EXISTS places;
        DROP TABLE IF EXISTS states;
        DROP TABLE IF EXISTS countries;

        CREATE TABLE places (
            id INTEGER PRIMARY KEY,
            geonameid INTEGER NOT NULL UNIQUE,
            name TEXT NOT NULL,
            ascii_name TEXT NOT NULL,
            search_names TEXT NOT NULL,
            state TEXT NOT NULL,
            state_code TEXT NOT NULL,
            district TEXT NOT NULL,
            country_code TEXT NOT NULL,
            country TEXT NOT NULL,
            lat REAL NOT NULL,
            lon REAL NOT NULL,
            tz TEXT NOT NULL,
            population INTEGER NOT NULL
        );

        CREATE TABLE states (
            country_code TEXT NOT NULL,
            code TEXT NOT NULL,
            name TEXT NOT NULL,
            type TEXT NOT NULL,
            PRIMARY KEY (country_code, code)
        );

        CREATE TABLE countries (
            code TEXT PRIMARY KEY,
            name TEXT NOT NULL
        );

        CREATE TABLE popular_places (
            rank INTEGER PRIMARY KEY,
            legacy_name TEXT NOT NULL UNIQUE,
            place_id INTEGER NOT NULL,
            FOREIGN KEY (place_id) REFERENCES places(id)
        );

        CREATE VIRTUAL TABLE places_fts USING fts5(
            name,
            ascii_name,
            search_names,
            content='places',
            content_rowid='id',
            tokenize='unicode61 remove_diacritics 2',
            prefix='2 3'
        );
        """
    )


def create_indexes(conn: sqlite3.Connection) -> None:
    conn.execute("INSERT INTO places_fts(places_fts) VALUES('rebuild')")
    conn.execute("CREATE INDEX idx_places_name ON places(name COLLATE NOCASE, population DESC)")
    conn.execute("CREATE INDEX idx_places_ascii ON places(ascii_name COLLATE NOCASE, population DESC)")
    conn.execute("CREATE INDEX idx_places_state_code ON places(state_code)")
    conn.execute("CREATE INDEX idx_places_country_code ON places(country_code)")


def build_databases(
    cache_dir: Path,
    output_path: Path,
    fixture_path: Path | None = None,
) -> dict:
    valid_tzs = available_timezones()
    countries_map = load_country_info(cache_dir / "countryInfo.txt")
    admin1_ascii = load_admin_codes(cache_dir / "admin1CodesASCII.txt")
    admin2_ascii = load_admin_codes(cache_dir / "admin2Codes.txt")
    legacy_cities = load_legacy_cities()

    seen_ids: set[int] = set()
    rows: list[tuple] = []
    stats = {
        "india_rows": 0,
        "worldwide_non_india_rows": 0,
        "total_rows": 0,
        "dropped_non_p": 0,
        "dropped_historical_abandoned": 0,
        "dropped_invalid_coords": 0,
        "dropped_invalid_tz": 0,
        "repaired_in_tz": 0,
        "missing_india_state_count": 0,
        "missing_india_district_count": 0,
        "missing_worldwide_state_count": 0,
        "missing_worldwide_district_count": 0,
        "unmapped_india_admin1": {},
        "unmapped_worldwide_admin1": 0,
    }
    unmapped_in_counter: Counter[str] = Counter()

    # For fast matching of the 145 legacy cities
    legacy_names_lower = {k.lower(): k for k in legacy_cities}
    candidates_by_legacy: dict[str, list[tuple]] = {k: [] for k in legacy_cities}

    # For state table beyond India (only states actually referenced)
    world_states: dict[tuple[str, str], str] = {}
    referenced_countries: dict[str, str] = {}

    sources = [
        (cache_dir / "IN.zip", "IN.txt"),
        (cache_dir / "cities15000.zip", "cities15000.txt"),
    ]

    for zpath, inner in sources:
        for parts in iter_geonames_zip(zpath, inner):
            gid = int(parts[0])
            if gid in seen_ids:
                continue

            fclass = parts[6]
            fcode = parts[7]
            if fclass != "P":
                stats["dropped_non_p"] += 1
                continue
            if fcode in EXCLUDED_FEATURE_CODES:
                stats["dropped_historical_abandoned"] += 1
                continue

            try:
                lat = float(parts[4])
                lon = float(parts[5])
                if not (-90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0):
                    stats["dropped_invalid_coords"] += 1
                    continue
            except ValueError:
                stats["dropped_invalid_coords"] += 1
                continue

            cc = parts[8].strip().upper()
            tz = parts[17].strip()
            if cc == "IN" and not tz:
                tz = "Asia/Kolkata"
                stats["repaired_in_tz"] += 1
            if not tz or tz not in valid_tzs:
                stats["dropped_invalid_tz"] += 1
                continue

            seen_ids.add(gid)
            name = parts[1].strip()
            ascii_name = (parts[2] or name).strip()
            alts_raw = parts[3]
            alts_list = [a.strip() for a in alts_raw.split(",") if a.strip()]
            a1 = parts[10].strip()
            a2 = parts[11].strip()
            try:
                pop = int(parts[14] or 0)
            except ValueError:
                pop = 0

            country_name = countries_map.get(cc, cc)
            referenced_countries[cc] = country_name

            if cc == "IN":
                stats["india_rows"] += 1
                if a1 in INDIA_ADMIN1_MAP:
                    state_name, _stype = INDIA_ADMIN1_MAP[a1]
                    state_code = a1
                else:
                    unmapped_in_counter[a1 or "<empty>"] += 1
                    stats["missing_india_state_count"] += 1
                    state_name = ""
                    state_code = ""
            else:
                stats["worldwide_non_india_rows"] += 1
                if a1:
                    mapped_a1 = admin1_ascii.get(f"{cc}.{a1}", "")
                    if mapped_a1:
                        state_name = mapped_a1
                        state_code = a1
                        world_states[(cc, a1)] = mapped_a1
                    else:
                        stats["unmapped_worldwide_admin1"] += 1
                        stats["missing_worldwide_state_count"] += 1
                        state_name = ""
                        state_code = ""
                else:
                    stats["missing_worldwide_state_count"] += 1
                    state_name = ""
                    state_code = ""

            district = admin2_ascii.get(f"{cc}.{a1}.{a2}", "") if (a1 and a2) else ""
            if not district:
                if cc == "IN":
                    stats["missing_india_district_count"] += 1
                else:
                    stats["missing_worldwide_district_count"] += 1

            dev_alts = [a for a in alts_list if DEVANAGARI_RE.search(a)]
            extra_devs = EXTRA_DEVANAGARI_NAMES.get(gid, [])

            # Check legacy matches before building search_names
            matched_legacy: list[str] = []
            for key_str in {name.lower(), ascii_name.lower()} | {a.lower() for a in alts_list}:
                if key_str in legacy_names_lower:
                    matched_legacy.append(legacy_names_lower[key_str])

            search_tokens: list[str] = [ascii_name]
            if name and name != ascii_name:
                search_tokens.append(name)
            search_tokens.extend(dev_alts)
            search_tokens.extend(extra_devs)
            for l_name in matched_legacy:
                if l_name not in search_tokens:
                    search_tokens.append(l_name)
            search_names = " ".join(dict.fromkeys(t for t in search_tokens if t))

            row = (
                gid,
                gid,
                name,
                ascii_name,
                search_names,
                state_name,
                state_code,
                district,
                cc,
                country_name,
                lat,
                lon,
                tz,
                pop,
            )
            rows.append(row)

            for l_name in matched_legacy:
                candidates_by_legacy[l_name].append((row, name.lower() == l_name.lower() or ascii_name.lower() == l_name.lower()))

    stats["total_rows"] = len(rows)
    stats["unmapped_india_admin1"] = dict(sorted(unmapped_in_counter.items()))

    # Resolve all 145 legacy cities cleanly by coordinate proximity + exact name + population
    popular_rows: list[tuple[int, str, int]] = []
    unmatched_legacy: list[str] = []
    for rank, (city_name, (lat_ref, lon_ref, _tz)) in enumerate(legacy_cities.items(), start=1):
        cands = candidates_by_legacy.get(city_name, [])
        if not cands:
            unmatched_legacy.append(city_name)
            continue
        best_row, _exact = min(
            cands,
            key=lambda item: (
                (abs(item[0][10] - lat_ref) + abs(item[0][11] - lon_ref)) > 0.6,
                not item[1],
                -item[0][13],
                abs(item[0][10] - lat_ref) + abs(item[0][11] - lon_ref),
            ),
        )
        popular_rows.append((rank, city_name, best_row[0]))

    if unmatched_legacy:
        raise RuntimeError(f"Could not match legacy cities: {unmatched_legacy}")

    state_rows: list[tuple[str, str, str, str]] = [
        ("IN", code, sname, stype) for code, (sname, stype) in INDIA_ADMIN1_MAP.items()
    ]
    for (cc, code), sname in sorted(world_states.items()):
        state_rows.append((cc, code, sname, "admin1"))

    country_rows = sorted(
        [(cc, cname) for cc, cname in referenced_countries.items()],
        key=lambda x: (0 if x[0] == "IN" else 1, x[1]),
    )

    # Write main SQLite database atomically
    output_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_db = output_path.with_suffix(".sqlite.tmp")
    if tmp_db.exists():
        tmp_db.unlink()
    conn = sqlite3.connect(str(tmp_db))
    create_schema(conn)
    conn.executemany("INSERT INTO places VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)", rows)
    conn.executemany("INSERT INTO states VALUES (?,?,?,?)", state_rows)
    conn.executemany("INSERT INTO countries VALUES (?,?)", country_rows)
    conn.executemany("INSERT INTO popular_places VALUES (?,?,?)", popular_rows)
    create_indexes(conn)
    conn.commit()
    conn.close()
    os.replace(tmp_db, output_path)
    stats["db_size_bytes"] = output_path.stat().st_size
    stats["db_size_mb"] = round(stats["db_size_bytes"] / (1024 * 1024), 2)
    stats["popular_matched"] = len(popular_rows)
    stats["india_states_count"] = sum(1 for r in state_rows if r[0] == "IN")

    # Optionally write small committed test fixture
    if fixture_path is not None:
        fixture_ids = {r[2] for r in popular_rows}
        # Include representative duplicate names, Devanagari examples, small towns across states
        row_by_id = {r[0]: r for r in rows}
        extra_gids = [
            1268561,   # Kakinada (AP)
            13353574,  # Kakkodi (KL)
            1268540,   # Kakrala (UP)
            1268567,   # Kakching (MN)
            10849508,  # Kakkalapalle (AP)
            1253102,   # Visakhapatnam (AP)
            1273294,   # Delhi (DL)
            1261481,   # New Delhi (DL)
            1275339,   # Mumbai (MH)
        ]
        # Also include up to 15 Rampur places across multiple states for duplicate-ordering tests
        rampurs = [r for r in rows if r[3].lower() == "rampur"][:15]
        for r in rampurs:
            fixture_ids.add(r[0])
        for gid in extra_gids:
            if gid in row_by_id:
                fixture_ids.add(gid)

        fix_rows = [row_by_id[gid] for gid in sorted(fixture_ids) if gid in row_by_id]
        fix_tmp = fixture_path.with_suffix(".sqlite.tmp")
        if fix_tmp.exists():
            fix_tmp.unlink()
        fconn = sqlite3.connect(str(fix_tmp))
        create_schema(fconn)
        fconn.executemany("INSERT INTO places VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)", fix_rows)
        fconn.executemany("INSERT INTO states VALUES (?,?,?,?)", [("IN", c, n, t) for c, (n, t) in INDIA_ADMIN1_MAP.items()])
        fconn.executemany("INSERT INTO countries VALUES (?,?)", country_rows)
        fconn.executemany("INSERT INTO popular_places VALUES (?,?,?)", popular_rows)
        create_indexes(fconn)
        fconn.commit()
        fconn.close()
        os.replace(fix_tmp, fixture_path)
        stats["fixture_rows"] = len(fix_rows)
        stats["fixture_size_kb"] = round(fixture_path.stat().st_size / 1024, 1)

    return stats


def main() -> int:
    parser = argparse.ArgumentParser(description="Build GeoNames places SQLite database.")
    parser.add_argument("--cache-dir", type=Path, default=DEFAULT_CACHE_DIR)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--fixture-output", type=Path, default=None)
    parser.add_argument("--min-places", type=int, default=0, help="Fail if total built places is below this count.")
    parser.add_argument("--force-download", action="store_true")
    args = parser.parse_args()

    download_dumps(args.cache_dir, force=args.force_download)
    summary = build_databases(args.cache_dir, args.output, fixture_path=args.fixture_output)
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    if args.min_places > 0 and summary.get("total_rows", 0) < args.min_places:
        raise SystemExit(
            f"Built place count ({summary.get('total_rows', 0)}) is below required minimum ({args.min_places})."
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
