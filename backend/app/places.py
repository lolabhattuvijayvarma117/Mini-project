"""GeoNames SQLite place lookup, state/country filters, and fast prefix search."""

from __future__ import annotations

import os
import re
import sqlite3
import threading
from pathlib import Path
from typing import Any

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")
TOKEN_RE = re.compile(r"[^\s\"*()^:+\-.,;/\\|!?<>\[\]{}]+")

_THREAD_LOCAL = threading.local()
_COUNT_CACHE: dict[str, int] = {}
_CACHE_LOCK = threading.Lock()

# Lightweight Devanagari -> phonetic Latin fallback for queries not listed verbatim in GeoNames alternates.
_DEV_VOWELS = {
    "अ": "a", "आ": "aa", "इ": "i", "ई": "ee", "उ": "u", "ऊ": "oo",
    "ऋ": "ri", "ए": "e", "ऐ": "ai", "ओ": "o", "औ": "au", "अं": "an", "अः": "ah",
}
_DEV_MATRAS = {
    "ा": "a", "ि": "i", "ी": "i", "ु": "u", "ू": "u",
    "ृ": "ri", "े": "e", "ै": "ai", "ो": "o", "ौ": "au",
    "ं": "n", "ँ": "n", "ः": "h", "्": "",
}
_DEV_CONSONANTS = {
    "क": "k", "ख": "kh", "ग": "g", "घ": "gh", "ङ": "n",
    "च": "ch", "छ": "chh", "ज": "j", "झ": "jh", "ञ": "ny",
    "ट": "t", "ठ": "th", "ड": "d", "ढ": "dh", "ण": "n",
    "त": "t", "थ": "th", "द": "d", "ध": "dh", "न": "n",
    "प": "p", "फ": "ph", "ब": "b", "भ": "bh", "म": "m",
    "य": "y", "र": "r", "ल": "l", "व": "v",
    "श": "sh", "ष": "sh", "स": "s", "ह": "h",
    "ळ": "l", "क़": "q", "ख़": "kh", "ग़": "g", "ज़": "z", "ड़": "d", "ढ़": "dh", "फ़": "f",
}


def devanagari_to_latin(text: str) -> str:
    """Approximate phonetic Latin transliteration of a Devanagari place query."""
    out: list[str] = []
    n = len(text)
    i = 0
    while i < n:
        ch = text[i]
        nxt = text[i + 1] if i + 1 < n else ""
        if ch in _DEV_CONSONANTS:
            out.append(_DEV_CONSONANTS[ch])
            if nxt == "्":
                i += 2
                continue
            if nxt in _DEV_MATRAS:
                out.append(_DEV_MATRAS[nxt])
                i += 2
                continue
            # Inherent 'a' if next char is another consonant/vowel (drop trailing schwa)
            if nxt and (nxt in _DEV_CONSONANTS or nxt in _DEV_VOWELS):
                out.append("a")
            i += 1
        elif ch in _DEV_VOWELS:
            out.append(_DEV_VOWELS[ch])
            i += 1
        elif ch in _DEV_MATRAS:
            out.append(_DEV_MATRAS[ch])
            i += 1
        else:
            out.append(ch)
            i += 1
    return "".join(out)


def resolve_db_path() -> Path:
    override = os.environ.get("PLACES_DB_PATH", "").strip()
    if override:
        return Path(override)
    full = DATA_DIR / "places.sqlite"
    if full.exists():
        return full
    fixture = DATA_DIR / "places_fixture.sqlite"
    if fixture.exists():
        return fixture
    return full


def _get_conn() -> sqlite3.Connection:
    db_path = str(resolve_db_path())
    cached_path = getattr(_THREAD_LOCAL, "db_path", None)
    cached_conn = getattr(_THREAD_LOCAL, "conn", None)
    if cached_conn is not None and cached_path == db_path:
        return cached_conn
    if cached_conn is not None:
        try:
            cached_conn.close()
        except Exception:
            pass
    if not Path(db_path).exists():
        raise FileNotFoundError(f"Places database not found at {db_path}")
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA temp_store = MEMORY")
    _THREAD_LOCAL.db_path = db_path
    _THREAD_LOCAL.conn = conn
    return conn


def _escape_like(text: str) -> str:
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def format_label(ascii_name: str, district: str, state: str, country: str) -> str:
    parts = [p.strip() for p in (ascii_name, district, state, country) if p and p.strip()]
    return ", ".join(parts)


def _row_to_dict(row: sqlite3.Row, extra_legacy: str | None = None) -> dict[str, Any]:
    asc = row["ascii_name"] or row["name"]
    out: dict[str, Any] = {
        "id": row["id"],
        "geonameid": row["geonameid"],
        "name": row["name"],
        "ascii_name": asc,
        "label": format_label(asc, row["district"], row["state"], row["country"]),
        "district": row["district"],
        "state": row["state"],
        "state_code": row["state_code"],
        "country_code": row["country_code"],
        "country": row["country"],
        "lat": row["lat"],
        "lon": row["lon"],
        "tz": row["tz"],
        "population": row["population"],
    }
    if extra_legacy is not None:
        out["legacy_name"] = extra_legacy
    return out


def count_places() -> int:
    db_path = str(resolve_db_path())
    with _CACHE_LOCK:
        if db_path in _COUNT_CACHE:
            return _COUNT_CACHE[db_path]
    conn = _get_conn()
    cnt = int(conn.execute("SELECT COUNT(*) FROM places").fetchone()[0])
    with _CACHE_LOCK:
        _COUNT_CACHE[db_path] = cnt
    return cnt


def list_countries() -> list[dict[str, str]]:
    conn = _get_conn()
    rows = conn.execute(
        "SELECT code, name FROM countries ORDER BY CASE WHEN code = 'IN' THEN 0 ELSE 1 END, name ASC"
    ).fetchall()
    return [{"code": r["code"], "name": r["name"]} for r in rows]


def list_states(country: str = "IN") -> list[dict[str, str]]:
    conn = _get_conn()
    cc = (country or "IN").strip().upper()
    rows = conn.execute(
        "SELECT code, name, type FROM states WHERE country_code = ? ORDER BY name ASC",
        (cc,),
    ).fetchall()
    return [{"code": r["code"], "name": r["name"], "type": r["type"]} for r in rows]


def get_place_by_id(place_id: int) -> dict[str, Any] | None:
    conn = _get_conn()
    row = conn.execute("SELECT * FROM places WHERE id = ?", (place_id,)).fetchone()
    return _row_to_dict(row) if row else None


def list_popular(country: str | None = None, limit: int | None = None) -> list[dict[str, Any]]:
    conn = _get_conn()
    params: list[Any] = []
    where = ""
    if country and country.strip().upper() != "ALL":
        where = "WHERE p.country_code = ?"
        params.append(country.strip().upper())
    lim_clause = ""
    if limit is not None and limit > 0:
        lim_clause = "LIMIT ?"
        params.append(limit)
    sql = f"""
        SELECT p.*, pp.legacy_name
        FROM popular_places pp
        JOIN places p ON p.id = pp.place_id
        {where}
        ORDER BY pp.rank ASC
        {lim_clause}
    """
    rows = conn.execute(sql, params).fetchall()
    return [_row_to_dict(r, extra_legacy=r["legacy_name"]) for r in rows]


def resolve_place_by_name(name: str, country: str | None = None) -> dict[str, Any] | None:
    clean = name.strip()
    if not clean:
        return None
    conn = _get_conn()
    row = conn.execute(
        """
        SELECT p.*, pp.legacy_name
        FROM popular_places pp
        JOIN places p ON p.id = pp.place_id
        WHERE lower(pp.legacy_name) = lower(?)
        LIMIT 1
        """,
        (clean,),
    ).fetchone()
    if row:
        return _row_to_dict(row, extra_legacy=row["legacy_name"])

    params: list[Any] = [clean, clean]
    where = "(p.ascii_name = ? COLLATE NOCASE OR p.name = ? COLLATE NOCASE)"
    if country and country.strip().upper() != "ALL":
        where += " AND p.country_code = ?"
        params.append(country.strip().upper())
    row = conn.execute(
        f"""
        SELECT p.*
        FROM places p
        WHERE {where}
        ORDER BY CASE WHEN p.country_code = 'IN' THEN 0 ELSE 1 END ASC, p.population DESC
        LIMIT 1
        """,
        params,
    ).fetchone()
    return _row_to_dict(row) if row else None


def _run_fts_search(
    conn: sqlite3.Connection,
    raw_query: str,
    state: str,
    country: str,
    limit: int,
) -> list[dict[str, Any]]:
    tokens = TOKEN_RE.findall(raw_query)
    if not tokens:
        return []
    fts_expr = " AND ".join(f'"{t.replace(chr(34), "")}"*' for t in tokens if t)
    if not fts_expr:
        return []

    where = ["places_fts MATCH ?"]
    params: list[Any] = [fts_expr]
    cc = (country or "").strip().upper()
    if cc and cc != "ALL":
        where.append("p.country_code = ?")
        params.append(cc)
    st = (state or "").strip()
    if st:
        where.append("p.state_code = ?")
        params.append(st)

    ql = raw_query.strip().lower()
    like_prefix = _escape_like(ql) + "%"
    dev_like = f"%{_escape_like(ql)}%" if DEVANAGARI_RE.search(raw_query) else like_prefix

    sql = f"""
        SELECT p.*
        FROM places_fts f
        JOIN places p ON p.id = f.rowid
        WHERE {' AND '.join(where)}
        ORDER BY
            CASE
                WHEN lower(p.ascii_name) LIKE ? ESCAPE '\\' THEN 0
                WHEN lower(p.name) LIKE ? ESCAPE '\\' THEN 0
                WHEN lower(p.search_names) LIKE ? ESCAPE '\\' THEN 0
                ELSE 1
            END ASC,
            p.population DESC
        LIMIT ?
    """
    rows = conn.execute(sql, params + [like_prefix, like_prefix, dev_like, limit]).fetchall()
    return [_row_to_dict(r) for r in rows]


def search_places(
    q: str,
    state: str = "",
    country: str = "IN",
    limit: int = 15,
) -> list[dict[str, Any]]:
    clean = q.strip()
    if len(clean) < 2:
        raise ValueError("Search query must be at least 2 characters.")
    clamped_limit = max(1, min(int(limit), 50))
    conn = _get_conn()

    results = _run_fts_search(conn, clean, state=state, country=country, limit=clamped_limit)

    if len(results) < clamped_limit and DEVANAGARI_RE.search(clean):
        latin = devanagari_to_latin(clean).strip()
        if len(latin) >= 2:
            seen_ids = {r["id"] for r in results}
            for item in _run_fts_search(conn, latin, state=state, country=country, limit=clamped_limit):
                if item["id"] not in seen_ids:
                    results.append(item)
                    seen_ids.add(item["id"])
                    if len(results) >= clamped_limit:
                        break

    return results[:clamped_limit]
