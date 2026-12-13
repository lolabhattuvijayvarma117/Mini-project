"""Tests for Part B1 knowledge base JSONL files and validator script."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import validate_passages  # noqa: E402


def test_optional_passages_dir_validates_cleanly(tmp_path):
    # Without optional owner classical files, validate_directory succeeds cleanly with 0 errors.
    errors = validate_passages.validate_directory(ROOT / "data" / "passages")
    assert errors == []

    # Optional classical passages load cleanly in rag.py only when verified + allowed license + real source
    import rag as rag_mod

    p_file = tmp_path / "bphs.jsonl"
    p_file.write_text(
        json.dumps({
            "id": "C001",
            "type": "classical",
            "topic": "career",
            "planet": "Sun",
            "sign": "Scorpio",
            "house": 10,
            "nakshatra": "",
            "dasha_lord": "",
            "condition": "",
            "text_en": "Sun in the 10th house indicates prominence in public work.",
            "text_hi": "",
            "source_title": "Verified Classic",
            "source_author": "Classical Author",
            "source_locator": "Ch. 1, v. 1",
            "source_url": "",
            "license": "public-domain",
            "license_note": "Public domain translation",
            "verified": True,
        }) + "\n",
        encoding="utf-8",
    )
    loaded = rag_mod.load_verified_classical_passages(tmp_path)
    assert len(loaded) == 1
    assert loaded[0]["id"] == "C001"
    assert rag_mod.search_classical_sources("Sun 10th house career", passages_dir=tmp_path)[0]["id"] == "C001"


def _write_jsonl(dir_path: Path, name: str, items: list[dict]) -> None:
    p = dir_path / name
    p.write_text("\n".join(json.dumps(x) for x in items) + "\n", encoding="utf-8")


def _base_passage(**overrides) -> dict:
    base = {
        "id": "P0001",
        "type": "modern",
        "topic": "career",
        "planet": "Sun",
        "sign": "",
        "house": 10,
        "nakshatra": "",
        "dasha_lord": "",
        "condition": "house:Sun == 10",
        "text_en": "Discipline tends to help public work.",
        "text_hi": "अनुशासन सार्वजनिक कार्य में सहायक हो सकता है।",
        "source_title": "Owner Note",
        "source_author": "Owner",
        "source_locator": "Note 1",
        "source_url": "",
        "license": "owner-written",
        "license_note": "Original",
        "verified": True,
    }
    base.update(overrides)
    return base


def test_validator_rejects_invalid_passages(tmp_path):
    # 1. Missing id / text / license
    d1 = tmp_path / "t1"
    d1.mkdir()
    _write_jsonl(d1, "a.jsonl", [_base_passage(id="", text_en="", license="")])
    errs1 = validate_passages.validate_directory(d1)
    assert any("missing required 'id'" in e for e in errs1)
    assert any("missing required 'text_en'" in e for e in errs1)
    assert any("missing required 'license'" in e for e in errs1)

    # 2. Disallowed license & verified=false with shown=true
    d2 = tmp_path / "t2"
    d2.mkdir()
    _write_jsonl(d2, "a.jsonl", [_base_passage(license="copyrighted", verified=False, shown=True)])
    errs2 = validate_passages.validate_directory(d2)
    assert any("disallowed license" in e for e in errs2)
    assert any("shown=true" in e for e in errs2)

    # 3. Duplicate IDs
    d3 = tmp_path / "t3"
    d3.mkdir()
    _write_jsonl(d3, "a.jsonl", [_base_passage(id="P0001"), _base_passage(id="P0001")])
    assert any("duplicate id" in e for e in validate_passages.validate_directory(d3))

    # 4. Classical missing source_title or source_locator
    d4 = tmp_path / "t4"
    d4.mkdir()
    _write_jsonl(d4, "a.jsonl", [_base_passage(type="classical", source_title="", source_locator="")])
    errs4 = validate_passages.validate_directory(d4)
    assert any("source_title" in e for e in errs4)
    assert any("source_locator" in e for e in errs4)

    # 5. Missing text_hi when eligible in Hindi
    d5 = tmp_path / "t5"
    d5.mkdir()
    _write_jsonl(d5, "a.jsonl", [_base_passage(text_hi="")])
    assert any("missing 'text_hi'" in e for e in validate_passages.validate_directory(d5))

    # 6. Empty text_hi allowed when explicitly eligible_hi=False
    d6 = tmp_path / "t6"
    d6.mkdir()
    _write_jsonl(d6, "a.jsonl", [_base_passage(text_hi="", eligible_hi=False)])
    assert validate_passages.validate_directory(d6) == []
