"""Deals, price strip, shop statistics and the basket data file."""

from __future__ import annotations

import json

from pokearb import render
from pokearb.config import SHOPS_BY_KEY
from pokearb.models import CanonicalProduct, Language, Offer, ProductType


def _offer(shop: str, total: float, in_stock: bool = True) -> Offer:
    offer = Offer(
        shop_key=shop, shop_name=shop, country="DK", currency="DKK",
        amount=total, in_stock=in_stock, title="t", url=f"https://{shop}.example/p", captured_at="2026-09-24",
    )
    offer.amount_dkk = total
    offer.shipping_dkk = 0.0
    offer.shipping_verified = True
    return offer


def _product(set_id: str, *offers: Offer) -> CanonicalProduct:
    return CanonicalProduct(
        set_id=set_id, set_name=f"Set {set_id}", set_release_date=None, set_matched=True,
        product_type=ProductType.ETB, language=Language.EN, offers=list(offers),
    )


def test_deals_need_a_real_discount_and_are_sorted():
    big = _product("a", _offer("x", 800), _offer("y", 1000), _offer("z", 1050))     # 20 % under
    small = _product("b", _offer("x", 980), _offer("y", 1000), _offer("z", 1010))   # 2 % under
    mid = _product("c", _offer("x", 900), _offer("y", 1000), _offer("z", 1100))     # 10 % under
    two = _product("d", _offer("x", 500), _offer("y", 1000))                        # no market
    assert [p.set_id for p in render.deals([big, small, mid, two])] == ["a", "c"]


def test_price_strip_positions():
    p = _product("a", _offer("x", 800), _offer("y", 1000), _offer("z", 1200))
    strip = render.price_strip(p)
    assert strip["lo"] == 800 and strip["hi"] == 1200
    assert strip["market_pos"] == 50.0
    assert strip["ticks"] == [0.0, 50.0, 100.0]
    assert render.price_strip(_product("b", _offer("x", 800), _offer("y", 900))) is None


def test_shop_stats_counts_only_contested_wins():
    contested = _product("a", _offer("x", 800), _offer("y", 1000), _offer("z", 1200))
    alone = _product("b", _offer("y", 500))
    stats = render.shop_stats([contested, alone])
    assert stats["x"]["wins"] == 1 and stats["x"]["contested"] == 1
    assert stats["y"]["wins"] == 0 and stats["y"]["contested"] == 1  # alone does not count
    assert stats["y"]["in_stock"] == 2
    assert stats["x"]["index"] is None  # fewer than three priced products


def test_offers_data_converts_shipping_rules_to_dkk():
    fx = {"EUR": 1.0, "DKK": 7.46, "SEK": 11.25}
    product = _product("a", _offer("matraws", 700), _offer("gone", 650, in_stock=False))
    data = render.offers_data([product], {"generated_at": "2026-09-24"}, fx)
    assert data["products"][product.key]["o"] == [["matraws", 700, "https://matraws.example/p"]]

    for key, shop in SHOPS_BY_KEY.items():
        entry = data["shops"][key]
        if shop.shipping.verified and shop.shipping.amount is not None:
            assert entry["ship"] is not None
            if shop.currency == "DKK":
                assert entry["ship"] == shop.shipping.amount
        else:
            assert entry["ship"] is None and entry["free_over"] is None

    lich = SHOPS_BY_KEY["lichcards"]
    assert lich.currency == "EUR"
    assert data["shops"]["lichcards"]["free_over"] == round(lich.shipping.free_over * 7.46, 2)


# --- the redesign of 10-12-2026: box drawings, set colours, language filter ---


def _typed(set_name: str, kind: ProductType, lang: Language, released: str | None, *offers: Offer,
           matched: bool = True) -> CanonicalProduct:
    return CanonicalProduct(
        set_id=set_name.lower() if matched else None, set_name=set_name, set_release_date=released,
        set_matched=matched, product_type=kind, language=lang, offers=list(offers),
    )


def test_only_english_and_japanese_are_shown():
    products = [
        _typed("A", ProductType.ETB, Language.EN, "2026-01-01", _offer("x", 400)),
        _typed("A", ProductType.BOOSTER_BOX, Language.JA, "2026-01-01", _offer("x", 600)),
        _typed("A", ProductType.ETB, Language.DE, "2026-01-01", _offer("x", 380)),
        _typed("A", ProductType.BOOSTER_BOX, Language.ZH, "2026-01-01", _offer("x", 200)),
        _typed("A", ProductType.BOOSTER_BOX, Language.KO, "2026-01-01", _offer("x", 250)),
    ]
    assert [p.language.value for p in render.shown_products(products)] == ["en", "ja"]


def test_a_set_keeps_one_colour_and_neighbours_differ():
    sets = [("Old", "2024-01-01"), ("Middle", "2025-01-01"), ("New", "2026-01-01")]
    products = [_typed(n, k, Language.EN, d, _offer("x", 400))
                for n, d in sets for k in (ProductType.ETB, ProductType.BOOSTER_BOX)]
    render.assign_hues(products)
    try:
        by_set = {n: {render.box_art(p)["hue"] for p in products if p.set_name == n} for n, _ in sets}
        assert all(len(hues) == 1 for hues in by_set.values())           # every product of a set shares it
        assert len({next(iter(h)) for h in by_set.values()}) == 3        # sets released in a row differ
        before = dict(render._SET_HUES)
        newer = _typed("Newest", ProductType.ETB, Language.EN, "2026-06-01", _offer("x", 400))
        render.assign_hues(products + [newer])
        assert {n: render._SET_HUES[n] for n in before} == before        # a new set moves nobody
    finally:
        render._SET_HUES.clear()


def test_box_art_names_the_shape_language_and_text_size():
    etb = _typed("Surging Sparks", ProductType.ETB, Language.EN, "2024-11-08", _offer("x", 400))
    jp = _typed("Miracle Twin Soleil Lune Special", ProductType.BOOSTER_BOX, Language.JA, None, _offer("x", 400),
                matched=False)
    assert render.box_art(etb) == {"shape": "etb", "hue": render.set_hue("Surging Sparks"), "lang": "EN", "size": ""}
    assert render.box_art(jp)["shape"] == "booster_box" and render.box_art(jp)["lang"] == "JP"
    assert render.name_size("151") == ""
    assert render.name_size("Prismatic Evolutions") == "s"
    assert render.name_size("Miracle Twin Soleil Lune Special") == "xs"
    assert 0 <= render.set_hue("Anything At All") < render.BOX_HUES


def test_search_index_carries_what_the_catalogue_draws():
    deal = _typed("Set A", ProductType.ETB, Language.EN, "2026-01-01",
                  _offer("x", 800), _offer("y", 1000), _offer("z", 1050))
    gone = _typed("Set B", ProductType.BOOSTER_BOX, Language.JA, None, _offer("x", 500, in_stock=False), matched=False)
    rows = {row["k"]: row for row in render.search_index([deal, gone])}
    a, b = rows[deal.key], rows[gone.key]
    assert a["tot"] == 800 and a["d"] == 20.0 and a["n"] == 3 and a["m"] is True and a["r"] == "2026-01-01"
    assert a["stock"] is True and a["ty"] == "etb" and a["lg"] == "en"
    assert b["stock"] is False and b["d"] is None and b["m"] is False and b["tot"] == 500
    assert a["h"] == render.set_hue("Set A") and "z" in a


def test_site_renders_small_front_page_and_new_pages(tmp_path, monkeypatch):
    """The front page used to carry every product (3 MB). It must stay a summary."""
    monkeypatch.setattr(render, "SITE_DIR", tmp_path)
    monkeypatch.setattr(render.history, "load_all", lambda: {})
    products = []
    for i in range(40):
        products.append(_typed(f"Set {i:02d}", ProductType.ETB, Language.EN, f"2025-{1 + i % 12:02d}-01",
                               _offer("matraws", 400 + i), _offer("tcgviert", 450 + i), _offer("godofcards", 470 + i)))
        products.append(_typed(f"Set {i:02d}", ProductType.BOOSTER_BOX, Language.DE, f"2025-{1 + i % 12:02d}-01",
                               _offer("matraws", 900 + i)))
    payload = {"generated_at": "2026-12-10", "fx": {"as_of": "2026-12-10", "rates": {"EUR": 1.0, "DKK": 7.46}},
               "shops": [{"shop": "matraws", "name": "Matraws", "status": "ok", "count": 80, "captured_at": "2026-12-10"}],
               "stats": {}}
    try:
        render.render_site(payload, products)
    finally:
        render._SET_HUES.clear()
    index = (tmp_path / "index.html").read_text("utf-8")
    assert len(index) < 120_000
    assert 0 < index.count('<li class="card') <= 30             # a shelf of deals and 12 sets, not the catalogue
    for page in ("priser.html", "saet.html", "besparelser.html", "butikker.html", "liste.html"):
        assert (tmp_path / page).exists(), page
    assert len(list((tmp_path / "produkt").glob("*.html"))) == 40        # the German boxes are not on the site
    assert "-de-" not in "".join(p.name for p in (tmp_path / "produkt").iterdir())
    one = next((tmp_path / "produkt").iterdir()).read_text("utf-8")
    assert 'href="#box-etb"' in one and "data-hero-total" in one


# --- shop pictures, added 11-12-2026 ------------------------------------------


def test_picture_addresses_are_checked_before_they_reach_a_page():
    from pokearb.adapters.base import picture_url

    assert picture_url("https://cdn.shopify.com/s/files/1/x/box.jpg?v=3") == "https://cdn.shopify.com/s/files/1/x/box.jpg?v=3&width=480"
    assert picture_url("//shop.example/cdn/shop/files/box.png") == "https://shop.example/cdn/shop/files/box.png?width=480"
    assert picture_url("https://shop.example/wp-content/uploads/box-300x300.jpg") == "https://shop.example/wp-content/uploads/box-300x300.jpg"
    for bad in (None, "", 7, "http://shop.example/box.jpg", "javascript:alert(1)", 'https://shop.example/a"onerror="x.jpg',
                "https://shop.example/a b.jpg", "https://shop.example/<b>.jpg", "https://shop.example/" + "a" * 700):
        assert picture_url(bad) is None, bad


def test_shop_readers_keep_the_picture_from_the_feed():
    from pokearb.adapters.shopify import ShopifyAdapter
    from pokearb.adapters.woocommerce import WooCommerceAdapter
    from pokearb.config import SHOPS

    class Quiet:
        def set_host_delay(self, *args):
            pass

    shopify = ShopifyAdapter(next(s for s in SHOPS if s.adapter == "shopify"), Quiet())
    offers = shopify._offers_from_products([
        {"handle": "etb", "title": "Set A Elite Trainer Box", "images": [{"src": "https://cdn.shopify.com/a.jpg?v=1"}],
         "variants": [{"price": "400.00", "available": True, "title": "Default Title"}]},
        {"handle": "bb", "title": "Set A Booster Box", "images": [{"src": "https://cdn.shopify.com/b.jpg?v=1"}],
         "variants": [{"price": "900.00", "available": True, "title": "Default Title",
                       "featured_image": {"src": "https://cdn.shopify.com/variant.jpg?v=2"}}]},
        {"handle": "bare", "title": "Set A Booster Bundle", "images": [], "variants": [{"price": "200.00", "available": False}]},
    ])
    assert [o.image for o in offers] == [
        "https://cdn.shopify.com/a.jpg?v=1&width=480", "https://cdn.shopify.com/variant.jpg?v=2&width=480", None]

    woo = WooCommerceAdapter(next(s for s in SHOPS if s.adapter == "woocommerce"), Quiet())
    base = {"name": "Set A ETB", "permalink": "https://shop.example/etb", "is_in_stock": True,
            "prices": {"price": "40000", "currency_minor_unit": 2, "currency_code": "DKK"}}
    with_thumb = woo._offer_from_product({**base, "images": [{"src": "https://shop.example/full.jpg", "thumbnail": "https://shop.example/thumb.jpg"}]})
    without = woo._offer_from_product({**base, "images": []})
    assert with_thumb.image == "https://shop.example/thumb.jpg" and without.image is None


def test_old_price_files_without_pictures_still_load():
    raw = _offer("x", 400).to_dict()
    raw.pop("image")
    assert Offer.from_dict(raw).image is None


def test_product_picture_comes_from_the_shop_the_reader_is_sent_to():
    cheap, dear, gone = _offer("a", 400), _offer("b", 500), _offer("c", 300, in_stock=False)
    product = _typed("Set A", ProductType.ETB, Language.EN, "2026-01-01", dear, cheap, gone)
    assert product.image is None
    dear.image = "https://b.example/box.jpg"
    assert product.image == "https://b.example/box.jpg"          # cheapest has none: next best shop
    gone.image = "https://c.example/box.jpg"
    assert product.image == "https://b.example/box.jpg"          # a sold-out shop does not win over one in stock
    cheap.image = "https://a.example/box.jpg"
    assert product.image == "https://a.example/box.jpg"          # the cheapest shop's own picture when it has one


def test_pictures_show_on_the_site_and_can_be_switched_off(tmp_path, monkeypatch):
    monkeypatch.setattr(render, "SITE_DIR", tmp_path)
    monkeypatch.setattr(render.history, "load_all", lambda: {})
    pictured = _offer("matraws", 400); pictured.image = "https://cdn.shopify.com/box.jpg?v=1&width=480"
    products = [
        _typed("Set A", ProductType.ETB, Language.EN, "2026-01-01", pictured, _offer("tcgviert", 450), _offer("godofcards", 470)),
        _typed("Set B", ProductType.ETB, Language.EN, "2026-02-01", _offer("matraws", 500)),
    ]
    payload = {"generated_at": "2026-12-11", "fx": {"as_of": "2026-12-11", "rates": {"EUR": 1.0, "DKK": 7.46}},
               "shops": [{"shop": "matraws", "name": "Matraws", "status": "ok", "count": 2, "captured_at": "2026-12-11"}], "stats": {}}

    def build(show):
        monkeypatch.setattr(render, "SHOW_SHOP_IMAGES", show)
        try:
            render.render_site(payload, products)
        finally:
            render._SET_HUES.clear()
        page = (tmp_path / "produkt" / f"{products[0].key}.html").read_text("utf-8")
        index = json.loads((tmp_path / "data" / "search-index.json").read_text("utf-8"))
        return page, {row["k"]: row["img"] for row in index}, (tmp_path / "index.html").read_text("utf-8")

    page, imgs, front = build(True)
    assert 'class="shot" src="https://cdn.shopify.com/box.jpg?v=1&amp;width=480"' in page
    assert 'referrerpolicy="no-referrer"' in page and 'href="#box-etb"' in page      # the drawing stays as the fallback
    assert imgs == {products[0].key: "https://cdn.shopify.com/box.jpg?v=1&width=480", products[1].key: None}
    assert '<meta name="robots" content="noindex, nofollow">' in front           # the site stays out of search engines

    page, imgs, _ = build(False)
    assert 'class="shot"' not in page and set(imgs.values()) == {None}


def test_fallback_file_leaves_pictures_out(tmp_path, monkeypatch):
    from pokearb import pipeline

    monkeypatch.setattr(pipeline, "LAST_GOOD_DIR", tmp_path)
    shop = SHOPS_BY_KEY["matraws"]
    offer = _offer("matraws", 400); offer.image = "https://cdn.shopify.com/box.jpg?v=1&width=480"
    pipeline.save_last_good(shop, [offer])
    assert "image" not in (tmp_path / "matraws.json").read_text("utf-8")
    back = pipeline.load_last_good(shop)
    assert len(back) == 1 and back[0].image is None and back[0].amount == 400
