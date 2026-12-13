"""Optional, lazily-loaded verified classical passage lookup (no ML/ONNX dependencies)."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

APP_DIR = Path(__file__).resolve().parent
BACKEND_DIR = APP_DIR.parent
REPO_ROOT = BACKEND_DIR.parent
DEFAULT_PASSAGES_DIR = REPO_ROOT / "data" / "passages"

ALLOWED_LICENSES = {"public-domain", "cc-by", "owner-written", "licensed"}
_TOKEN_RE = re.compile(r"[a-zA-Z0-9\u0900-\u097F]{2,}")


def is_placeholder_source(value: str | None) -> bool:
    if not value:
        return True
    low = value.strip().lower()
    return not low or "author to cite" in low or "placeholder" in low


def load_verified_classical_passages(passages_dir: Path = DEFAULT_PASSAGES_DIR) -> list[dict[str, Any]]:
    """Lazily read ONLY verified classical passages with allowed license and real source metadata."""
    if not passages_dir.exists():
        return []
    out: list[dict[str, Any]] = []
    for path in sorted(passages_dir.glob("*.jsonl")):
        with open(path, encoding="utf-8") as fh:
            for raw in fh:
                line = raw.strip()
                if not line:
                    continue
                try:
                    row = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if (
                    row.get("type") == "classical"
                    and row.get("verified") is True
                    and row.get("license") in ALLOWED_LICENSES
                    and not is_placeholder_source(row.get("source_title"))
                    and not is_placeholder_source(row.get("source_locator"))
                ):
                    out.append(row)
    return out


def has_verified_classical_passages(passages_dir: Path = DEFAULT_PASSAGES_DIR) -> bool:
    return len(load_verified_classical_passages(passages_dir)) > 0


def search_classical_sources(
    query: str,
    top_k: int = 3,
    passages_dir: Path = DEFAULT_PASSAGES_DIR,
) -> list[dict[str, Any]]:
    """Lightweight keyword search over verified classical passages; returns [] when none exist."""
    passages = load_verified_classical_passages(passages_dir)
    if not passages:
        return []
    q_tokens = {t.lower() for t in _TOKEN_RE.findall(query)}
    if not q_tokens:
        return []
    scored: list[tuple[int, dict[str, Any]]] = []
    for p in passages:
        blob = " ".join(
            str(p.get(k) or "")
            for k in ("topic", "planet", "sign", "text_en", "text_hi", "source_title", "source_locator")
        ).lower()
        p_tokens = set(_TOKEN_RE.findall(blob))
        overlap = len(q_tokens & p_tokens)
        if overlap > 0:
            scored.append((overlap, p))
    scored.sort(key=lambda x: -x[0])
    return [p for _, p in scored[:top_k]]
