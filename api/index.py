"""Vercel Python Serverless entrypoint exporting the FastAPI application."""

from __future__ import annotations

import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
APP_DIR = BACKEND_DIR / "app"
for _path in (str(BACKEND_DIR), str(APP_DIR)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from main import app  # noqa: E402

__all__ = ["app"]
