import json

import pytest

import shop

PRODUCTS = shop.load_products()
BY_ID = {p["product_id"]: p for p in PRODUCTS}


def test_cart_total_is_correct():
    cart = {"P01": 2, "P05": 1}  # 2 x 450 + 1 x 350
    assert shop.cart_total(cart, PRODUCTS) == 1250


def test_removed_item_is_excluded():
    cart = {"P01": 2, "P05": 0}
    assert shop.cart_total(cart, PRODUCTS) == 900
    assert all(line["product_id"] != "P05" for line in shop.cart_lines(cart, PRODUCTS))


def test_unknown_product_ignored():
    assert shop.cart_total({"NOPE": 3}, PRODUCTS) == 0


def test_no_banned_claims_in_catalog():
    assert shop.banned_words_in(PRODUCTS) == []


def test_no_product_cards_for_blocked_topics():
    for topic in shop.BLOCKED_TOPICS:
        assert shop.related_products(topic, PRODUCTS) == []


def test_related_products_for_allowed_topic():
    cards = shop.related_products("travel", PRODUCTS)
    assert cards and all("travel" in p["topics"] for p in cards)


def test_place_order_writes_file(tmp_path):
    path = tmp_path / "orders.json"
    order = shop.place_order({"P03": 1}, PRODUCTS, "Asha", "asha@example.com", path)
    assert order["total_inr"] == 650
    assert order["status"].startswith("demo")
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert saved[-1]["order_id"] == order["order_id"]


def test_place_order_rejects_bad_input(tmp_path):
    path = tmp_path / "orders.json"
    with pytest.raises(ValueError):
        shop.place_order({"P03": 1}, PRODUCTS, "", "a@b.com", path)
    with pytest.raises(ValueError):
        shop.place_order({"P03": 1}, PRODUCTS, "Asha", "not-an-email", path)
    with pytest.raises(ValueError):
        shop.place_order({}, PRODUCTS, "Asha", "a@b.com", path)
    assert not path.exists()


def test_every_product_has_an_image():
    for p in PRODUCTS:
        assert shop.product_image_uri(p["product_id"]), p["product_id"]
