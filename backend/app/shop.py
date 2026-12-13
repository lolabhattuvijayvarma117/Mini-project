"""Shop logic: catalog, cart, related-item cards and a MOCK checkout.
No payment is taken and no card or address data is collected."""

from __future__ import annotations

import base64
import csv
from functools import lru_cache
import json
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
PRODUCTS_FILE = DATA_DIR / "products.csv"
PRODUCTS_HI_FILE = DATA_DIR / "products_hi.csv"
ORDERS_FILE = DATA_DIR / "orders.json"
ASSET_DIR = DATA_DIR / "assets" / "products"
IMAGE_TYPES = {".svg": "image/svg+xml", ".png": "image/png", ".jpg": "image/jpeg",
               ".jpeg": "image/jpeg", ".webp": "image/webp"}

# Topics where no product card is ever shown (health, money, relationships).
BLOCKED_TOPICS = {"health", "money", "relationships"}

# Words that must never appear in product descriptions (no healing or luck claims).
BANNED_WORDS = ["cure", "guaranteed", "wealth", "miracle", "heal", "lottery", "instant"]

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def load_products(path: Path = PRODUCTS_FILE, lang: str = "en") -> list[dict]:
    with open(path, newline="", encoding="utf-8") as fh:
        rows = []
        for row in csv.DictReader(fh):
            row["price_inr"] = int(row["price_inr"])
            row["topics"] = [t.strip() for t in row["topics"].split(";") if t.strip()]
            rows.append(row)
    if lang == "hi" and PRODUCTS_HI_FILE.exists():
        with open(PRODUCTS_HI_FILE, newline="", encoding="utf-8") as fh:
            hi_by_id = {r["product_id"]: r for r in csv.DictReader(fh)}
        for row in rows:
            hi = hi_by_id.get(row["product_id"])
            if hi:
                row["name"] = hi.get("name") or row["name"]
                row["description"] = hi.get("description") or row["description"]
                row["category_label"] = hi.get("category") or row["category"]
    else:
        for row in rows:
            row["category_label"] = row["category"]
    return rows


@lru_cache(maxsize=None)
def product_image_uri(product_id: str) -> str | None:
    """Data URI for the product photo. Looks for <id>.svg/png/jpg/webp in assets/products."""
    for ext, mime in IMAGE_TYPES.items():
        path = ASSET_DIR / f"{product_id}{ext}"
        if path.exists():
            data = base64.b64encode(path.read_bytes()).decode("ascii")
            return f"data:{mime};base64,{data}"
    return None


def banned_words_in(products: list[dict]) -> list[str]:
    found = []
    for p in products:
        text = (p["name"] + " " + p["description"]).lower()
        for w in BANNED_WORDS:
            if w in text:
                found.append(f"{p['product_id']}: '{w}'")
    return found


def related_products(topic: str | list[str], products: list[dict], limit: int = 2) -> list[dict]:
    topics = [topic] if isinstance(topic, str) else [t for t in topic if t]
    if not topics or any(t in BLOCKED_TOPICS for t in topics):
        return []
    return [p for p in products if any(t in p["topics"] for t in topics)][:limit]


def cart_lines(cart: dict[str, int], products: list[dict]) -> list[dict]:
    by_id = {p["product_id"]: p for p in products}
    lines = []
    for pid, qty in cart.items():
        if pid in by_id and qty > 0:
            p = by_id[pid]
            lines.append({"product_id": pid, "name": p["name"], "qty": qty,
                          "unit_price": p["price_inr"], "line_total": qty * p["price_inr"]})
    return lines


def cart_total(cart: dict[str, int], products: list[dict]) -> int:
    return sum(line["line_total"] for line in cart_lines(cart, products))


def place_order(cart: dict[str, int], products: list[dict], name: str, email: str,
                orders_path: Path = ORDERS_FILE) -> dict:
    """Mock checkout: validates input, appends the order to a local JSON file."""
    name = name.strip()
    email = email.strip()
    if not name:
        raise ValueError("Please enter a name.")
    if not EMAIL_RE.match(email):
        raise ValueError("Please enter a valid email address.")
    lines = cart_lines(cart, products)
    if not lines:
        raise ValueError("The cart is empty.")

    order = {
        "order_id": "DEMO-" + uuid.uuid4().hex[:8].upper(),
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "name": name,
        "email": email,
        "items": lines,
        "total_inr": sum(item["line_total"] for item in lines),
        "status": "demo - no payment taken",
    }
    orders = []
    if orders_path.exists():
        orders = json.loads(orders_path.read_text(encoding="utf-8") or "[]")
    orders.append(order)
    orders_path.parent.mkdir(parents=True, exist_ok=True)
    orders_path.write_text(json.dumps(orders, indent=2, ensure_ascii=False), encoding="utf-8")
    return order


def load_orders(orders_path: Path = ORDERS_FILE) -> list[dict]:
    """Read saved demo orders from local JSON file."""
    if not orders_path.exists():
        return []
    raw = orders_path.read_text(encoding="utf-8").strip()
    if not raw:
        return []
    return json.loads(raw)
