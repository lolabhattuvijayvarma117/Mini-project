"""Guard script failing CI if removed e-commerce tokens reappear in the codebase."""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

EXCLUDED_DIRS = {
    ".git",
    "node_modules",
    "dist",
    ".venv",
    "__pycache__",
    ".pytest_cache",
    ".ruff_cache",
    ".cache",
    "playwright-report",
    "test-results",
}

EXCLUDED_FILES = {
    "package-lock.json",
    "scripts/check_no_shop.py",
    "backend/app/migrations.py",  # intentional non-destructive legacy migration history
}

# Intentional legacy route redirects and 404 regression checks (exact file + substring match)
ALLOWED_LINES: dict[str, tuple[str, ...]] = {
    ".github/workflows/ci.yml": ("actions/checkout@", "check_no_shop.py"),
    "README.md": ("scripts/check_no_shop.py",),
    "vercel.json": ('"source": "/shop"',),
    "frontend/src/App.tsx": ('path="/shop"',),
    "frontend/src/pages/TermsPage.tsx": ("VITE_SHOP_OWNER_NAME", "VITE_SHOP_ADDRESS"),
    "frontend/src/vite-env.d.ts": ("VITE_SHOP_OWNER_NAME", "VITE_SHOP_ADDRESS"),
    "frontend/tests/appFeatures.test.ts": ("legacy cart cleanup",),
    "frontend/e2e/app.spec.ts": ("Removed shop/order/admin routes", '"/shop"'),
    "backend/tests/test_hardening.py": (
        '"/api/products"',
        '"/api/orders"',
        '"/api/orders/JY-123"',
        '"razorpay" not in',
        '"/api/payments/razorpay/order"',
        '"/api/payments/razorpay/verify"',
        "shop_removed_tables_left_in_place",
    ),
}

SKIP_SUFFIXES = {".pyc", ".sqlite", ".db", ".zip", ".woff", ".woff2", ".png", ".jpg", ".ico"}

PATTERN = re.compile(
    r"(?:\b(?:shop|cart|checkout|razorpay|product_id|Add to cart|Place order)\b|/api/orders|/api/products)",
    re.IGNORECASE,
)


def main() -> int:
    violations: list[str] = []
    files_checked = 0

    for path in sorted(ROOT.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(ROOT).as_posix()
        if any(part in EXCLUDED_DIRS for part in path.parts):
            continue
        if rel in EXCLUDED_FILES or path.name.endswith(".lock") or path.name.startswith("CHANGELOG"):
            continue
        if path.suffix.lower() in SKIP_SUFFIXES or rel.startswith(".") and rel not in (".env.example", ".github/workflows/ci.yml"):
            continue

        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue

        files_checked += 1
        allowed_snippets = ALLOWED_LINES.get(rel, ())
        for lineno, line in enumerate(text.splitlines(), 1):
            if any(snippet in line for snippet in allowed_snippets):
                continue
            m = PATTERN.search(line)
            if m:
                violations.append(f"{rel}:{lineno}: matched '{m.group(0)}' in: {line.strip()[:120]}")

    if violations:
        print("Shop/commerce leftovers detected:", file=sys.stderr)
        for v in violations:
            print("  " + v, file=sys.stderr)
        return 1

    print(f"No-shop scan passed ({files_checked} files checked, 0 violations).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
