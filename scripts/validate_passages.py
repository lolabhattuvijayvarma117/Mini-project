#!/usr/bin/env python3
"""Validate all knowledge base JSONL files in data/passages/."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_PASSAGES_DIR = ROOT / "data" / "passages"

ALLOWED_TYPES = {"rule", "classical", "modern"}
ALLOWED_LICENSES = {"public-domain", "cc-by", "owner-written", "licensed"}
VALID_CONDITION_KEYS = {"lagna", "moon_sign", "sun_sign", "mahadasha", "antardasha"}


def _validate_condition(cond: str) -> str | None:
    for clause in cond.split(" AND "):
        if "==" not in clause:
            return f"Invalid condition clause '{clause}' (missing '==')"
        left, right = [p.strip() for p in clause.split("==", 1)]
        if not left or not right:
            return f"Empty operand in condition '{clause}'"
        if left not in VALID_CONDITION_KEYS and not left.startswith(("house:", "sign:")):
            return f"Unknown condition key '{left}'"
    return None


def validate_directory(passages_dir: Path) -> list[str]:
    errors: list[str] = []
    if not passages_dir.exists():
        return [f"Passages directory not found: {passages_dir}"]

    files = sorted(passages_dir.glob("*.jsonl"))
    if not files:
        return [f"No .jsonl files found in {passages_dir}"]

    seen_ids: dict[str, str] = {}
    total = 0

    for path in files:
        rel = path.name
        with open(path, encoding="utf-8") as fh:
            for line_no, raw in enumerate(fh, start=1):
                line = raw.strip()
                if not line:
                    continue
                total += 1
                loc = f"{rel}:{line_no}"
                try:
                    item = json.loads(line)
                except json.JSONDecodeError as exc:
                    errors.append(f"{loc}: invalid JSON ({exc})")
                    continue
                if not isinstance(item, dict):
                    errors.append(f"{loc}: entry must be a JSON object")
                    continue

                pid = str(item.get("id") or "").strip()
                if not pid:
                    errors.append(f"{loc}: missing required 'id'")
                elif pid in seen_ids:
                    errors.append(f"{loc}: duplicate id '{pid}' (first seen in {seen_ids[pid]})")
                else:
                    seen_ids[pid] = loc

                ptype = str(item.get("type") or "").strip()
                if ptype not in ALLOWED_TYPES:
                    errors.append(f"{loc} ({pid}): invalid type '{ptype}' (must be one of {sorted(ALLOWED_TYPES)})")

                lic = str(item.get("license") or "").strip()
                if not lic:
                    errors.append(f"{loc} ({pid}): missing required 'license'")
                elif lic not in ALLOWED_LICENSES:
                    errors.append(f"{loc} ({pid}): disallowed license '{lic}' (allowed: {sorted(ALLOWED_LICENSES)})")

                text_en = str(item.get("text_en") or "").strip()
                text_hi = str(item.get("text_hi") or "").strip()
                if not text_en:
                    errors.append(f"{loc} ({pid}): missing required 'text_en'")

                # Check Hindi eligibility
                if "eligible_hi" in item:
                    hi_required = bool(item["eligible_hi"])
                elif isinstance(item.get("languages"), list):
                    hi_required = "hi" in item["languages"]
                else:
                    hi_required = True
                if hi_required and not text_hi:
                    errors.append(f"{loc} ({pid}): missing 'text_hi' for Hindi-eligible entry")

                verified = item.get("verified")
                if not isinstance(verified, bool):
                    errors.append(f"{loc} ({pid}): 'verified' must be a boolean")
                elif verified is False and item.get("shown") is True:
                    errors.append(f"{loc} ({pid}): verified=false entry must never be marked as shown=true")

                if ptype == "classical":
                    st = str(item.get("source_title") or "").strip()
                    sl = str(item.get("source_locator") or "").strip()
                    if not st:
                        errors.append(f"{loc} ({pid}): classical passage has empty 'source_title'")
                    if not sl:
                        errors.append(f"{loc} ({pid}): classical passage has empty 'source_locator'")
                    for placeholder in ("author to cite", "placeholder"):
                        if placeholder in st.lower() or placeholder in sl.lower():
                            errors.append(f"{loc} ({pid}): classical source contains placeholder text")

                cond = str(item.get("condition") or "").strip()
                if cond:
                    cond_err = _validate_condition(cond)
                    if cond_err:
                        errors.append(f"{loc} ({pid}): {cond_err}")

    if not errors:
        print(f"Passages validation passed ({len(files)} files, {total} entries).")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate data/passages JSONL knowledge base.")
    parser.add_argument("--dir", type=Path, default=DEFAULT_PASSAGES_DIR)
    args = parser.parse_args()

    errors = validate_directory(args.dir)
    if errors:
        print("Passage validation failed:", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
