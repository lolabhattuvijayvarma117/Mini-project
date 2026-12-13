"""Scan frontend/src, index.html, and source CSS files for hardcoded colors outside design_tokens.json."""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FRONTEND = ROOT / "frontend"

HEX_RE = re.compile(r"(?<![a-zA-Z0-9_-])#(?:[0-9a-fA-F]{3,4}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})(?![0-9a-fA-F_-])")
FUNC_RE = re.compile(r"\b(?:rgba?|hsla?)\s*\(", re.IGNORECASE)

EXCLUDED_DIRS = {"node_modules", "dist", ".venv", "__pycache__", ".git"}


def should_skip(path: Path) -> bool:
    return any(part in EXCLUDED_DIRS for part in path.parts)


def collect_targets() -> list[Path]:
    targets: set[Path] = set()
    index_html = FRONTEND / "index.html"
    if index_html.exists():
        targets.add(index_html)
    src_dir = FRONTEND / "src"
    if src_dir.exists():
        for p in src_dir.rglob("*"):
            if p.is_file() and not should_skip(p) and p.suffix in {".ts", ".tsx", ".js", ".jsx", ".css", ".html", ".svg"}:
                targets.add(p)
    for p in ROOT.rglob("*.css"):
        if p.is_file() and not should_skip(p):
            targets.add(p)
    return sorted(targets)


def main() -> int:
    violations: list[str] = []
    files = collect_targets()
    for path in files:
        text = path.read_text(encoding="utf-8", errors="ignore")
        for line_no, line in enumerate(text.splitlines(), start=1):
            for match in HEX_RE.finditer(line):
                violations.append(f"{path.relative_to(ROOT)}:{line_no}: hardcoded hex {match.group(0)}")
            for match in FUNC_RE.finditer(line):
                violations.append(f"{path.relative_to(ROOT)}:{line_no}: hardcoded color function {match.group(0)}")

    if violations:
        print("Hardcoded colors found outside design_tokens.json:", file=sys.stderr)
        for v in violations:
            print(f"  {v}", file=sys.stderr)
        return 1

    print(f"Color scan passed ({len(files)} files checked, 0 hardcoded colors outside design_tokens.json).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
