import csv

from pokedeals.models import Listing
from pokedeals.msrp import load_catalog, match, pack_count, quantity
from pokedeals.scoring import Criteria, evaluate, rank, seller_status
from pokedeals.sources.csvfile import load_csv
from pokedeals.sources.serpapi import SerpApiSource, parse_amazon, parse_google_shopping, parse_walmart
from pokedeals.sources.util import to_rating

CAT = load_catalog()


def test_match_products():
    assert match("Pokemon TCG Prismatic Evolutions Elite Trainer Box", CAT)[0].name == "Elite Trainer Box"
    assert match("Pokemon Center Exclusive Elite Trainer Box", CAT)[0].name == "Pokemon Center Elite Trainer Box"
    assert match("Pokémon Booster Display Box", CAT)[0].name.startswith("Booster Box")
    e, n, msrp = match("Pokemon TCG 10 Booster Packs", CAT)
    assert e.name == "Booster Pack" and n == 10 and msrp == 44.9
    assert match("Pokemon Elite Trainer Box Lot of 2", CAT)[1:] == (2, 99.98)
    assert match("Yu-Gi-Oh Booster Box", CAT)[0] is None


def test_counts():
    assert pack_count("Pokemon three booster packs") == 3
    assert quantity("2x Pokemon ETB") == 2
    assert quantity("Pokemon ETB") == 1


def test_rating_normalisation():
    assert to_rating("96%") == 4.8
    assert to_rating("4.7 out of 5 stars") == 4.7
    assert to_rating(None) is None


def _eval(**kw):
    base = dict(retailer="Walmart", title="Pokemon Elite Trainer Box", price=40.0)
    base.update(kw)
    return evaluate(Listing(**base), CAT, Criteria())


def test_seller_vetting():
    assert _eval(seller="Walmart.com").seller_status == "retailer"
    assert _eval(seller="Shop", seller_rating=4.9, seller_reviews=500).seller_status == "rated"
    low = _eval(seller="Shop", seller_rating=3.9, seller_reviews=500)
    assert low.excluded_reason
    unv = _eval(seller="Shop", product_rating=4.8, product_reviews=300)
    assert unv.seller_status == "unverified" and not unv.excluded_reason
    strict = evaluate(Listing("Walmart", "Pokemon Elite Trainer Box", 40.0, seller="Shop",
                              product_rating=4.8, product_reviews=300), CAT, Criteria(strict_sellers=True))
    assert strict.excluded_reason


def test_deal_math_and_filters():
    ev = _eval(seller="Walmart.com", shipping=5.0)  # 45 vs 49.99
    assert round(ev.discount, 3) == 0.1 and ev.savings == 4.99
    assert _eval(seller="Walmart.com", price=60).excluded_reason == "not enough below MSRP"
    assert "repack" in _eval(seller="Walmart.com", title="Pokemon Repack Booster Box").excluded_reason
    temu = _eval(retailer="Temu", price=10, product_rating=4.9, product_reviews=999)
    assert any("counterfeit" in f for f in temu.flags) and "too good" in temu.excluded_reason


def test_rank_orders_by_discount():
    a = _eval(seller="Walmart.com", price=45)
    b = _eval(seller="Walmart.com", price=35)
    deals, _ = rank([a, b])
    assert deals[0] is b


def test_parsers():
    amazon = {"organic_results": [
        {"title": "Pokemon ETB", "extracted_price": 42.5, "rating": 4.8, "reviews": 1200, "link": "https://a/1"},
        {"title": "Pokemon ETB (Used)", "extracted_price": 20},
        {"title": "No price"},
    ]}
    a = parse_amazon(amazon)
    assert len(a) == 1 and a[0].price == 42.5 and a[0].product_reviews == 1200

    walmart = {"organic_results": [{"title": "Pokemon ETB", "primary_offer": {"offer_price": 44.97},
                                    "seller_name": "Walmart.com", "rating": 4.7, "reviews": 88,
                                    "product_page_url": "https://w/1"}]}
    w = parse_walmart(walmart)
    assert w[0].seller == "Walmart.com" and w[0].price == 44.97

    gs = {"shopping_results": [
        {"title": "Pokemon ETB", "source": "Target", "extracted_price": 49.99, "delivery": "Free delivery"},
        {"title": "Pokemon ETB", "source": "Temu", "price": "$12.00", "delivery": "$2.99 shipping"},
        {"title": "Pokemon ETB", "source": "eBay", "extracted_price": 30},
    ]}
    t = parse_google_shopping(gs, "Target")
    assert len(t) == 1 and t[0].seller is None
    tm = parse_google_shopping(gs, "Temu")
    assert tm[0].price == 12.0 and tm[0].shipping == 2.99


def test_source_routes_engines():
    calls = []

    def fake(params):
        calls.append(params)
        return {}

    s = SerpApiSource(api_key="x", fetch=fake)
    for r in ("amazon", "walmart", "target", "temu"):
        s.search(r, "pokemon etb")
    assert [c["engine"] for c in calls] == ["amazon", "walmart", "google_shopping", "google_shopping"]
    assert calls[2]["q"].endswith("Target") and calls[3]["q"].endswith("Temu")


def test_csv(tmp_path):
    f = tmp_path / "l.csv"
    with open(f, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["retailer", "title", "price", "seller", "seller_rating"])
        w.writerow(["Target", "Pokemon Booster Bundle", "$21.99", "Target", ""])
    rows = load_csv(f)
    assert rows[0].price == 21.99 and rows[0].seller_rating is None


def test_real_scan_mistakes():
    # Set name "151" is not a pack count, and a poster collection is not a booster pack.
    poster = "Pokemon Trading Card Games Scarlet &amp; Violet 3.5 151 Poster Collection Box - 3 Pokemon TCG: Scarlet &amp; Violet—151 booster packs"
    assert match(poster, CAT)[0] is None
    # Japanese / Chinese boxes are excluded, even when the title omits the language.
    for t in ["Pokemon Gem Vol. 4 (Volume 4) CBB4C | Simplified Chinese | Booster Box",
              "Pokemon Card Game Mega Brave Booster Box (Japanese) - 30 Packs",
              "Crimson Haze Pokemon Booster Box"]:
        assert "non-English" in _eval(title=t, product_rating=4.9, product_reviews=999).excluded_reason
    # An English 18-pack box is priced per pack.
    assert match("Pokemon Booster Box 18 Packs", CAT)[2] == 80.82
    # Target is not assumed to be the seller.
    assert _eval(retailer="Target", product_rating=4.8, product_reviews=300).seller_status == "unverified"


def test_accessories_and_counts():
    for t in ["Acrylic Case for Pokemon Elite Trainer Box ETB Protector Magnetic Lid",
              "Pokemon ETB Card Sleeves 65 Count", "Pokemon Elite Trainer Box Card Dividers",
              "Pokemon Booster Box Display Case Acrylic UV", "Pokemon Empty ETB Box with Dividers",
              "Pokemon Booster Pack Wrappers Art Lot", "Pokemon Playmat Elite Trainer Box Style"]:
        assert _eval(title=t, price=5).excluded_reason, t
    assert match("Pokemon TCG Booster Bundle (6 Count)", CAT)[2] == 26.94
    assert match("Pokemon Booster Bundle Pack of 6", CAT)[2] == 26.94


def test_titles_from_second_scan():
    # Amazon leaves out "Pokemon"; Walmart drops the é; plurals; em dashes.
    assert match("TCG: Mega Evolution—Perfect Order Elite Trainer Box", CAT)[0].name == "Elite Trainer Box"
    assert match("Pokmon TCG: Mega Evolution Delta Reign Booster Bundle", CAT)[0].name.startswith("Booster Bundle")
    assert match("Pokemon ME6 Mega Evolution Delta Reign Elite Trainer Boxes", CAT)[0].name == "Elite Trainer Box"
    assert match("Phantasmal Flames Sealed Elite Trainer Box (ETB) - ME02", CAT)[0].name == "Elite Trainer Box"
    assert match("2026 Pokmon Mega EvolutionDelta Reign Pokmon Center Elite Trainer Box", CAT)[0].name.startswith("Pokemon Center")
    assert match("Some Brand Booster Box", CAT, brand="Pokémon")[0] is not None
    # Other card games are never matched.
    assert match("Magic: The Gathering Play Booster Box", CAT)[0] is None
    assert match("One Piece TCG Booster Box OP-09", CAT)[0] is None


def test_walmart_unknown_shipping():
    w = parse_walmart({"organic_results": [{"title": "Pokemon ETB", "primary_offer": {"offer_price": 44.0},
                                            "seller_name": "Walmart.com", "free_shipping": False}]})
    assert w[0].shipping_unknown
    assert any("shipping" in f for f in evaluate(w[0], CAT, Criteria()).flags)


def test_walmart_seller_lookup_and_cache(tmp_path):
    from pokedeals.__main__ import verify_sellers
    from pokedeals.sources.serpapi import parse_walmart_seller

    assert parse_walmart_seller({"seller_info": {"name": "X", "rating": 4.7, "reviews": "1,234"}}) == \
        {"rating": 4.7, "reviews": 1234}
    assert parse_walmart_seller({"seller": {"positive_rating": "96%", "review_count": 300}})["rating"] == 4.8

    calls = []

    def fake(params):
        calls.append(params)
        return {"seller_info": {"rating": 4.8, "reviews": 900}}

    src = SerpApiSource(api_key="x", fetch=fake)
    near = Listing("Walmart", "Pokemon Booster Box", 170.0, seller="Card Shop", seller_id="42",
                   product_rating=4.0, product_reviews=10)
    far = Listing("Walmart", "Pokemon Booster Box", 400.0, seller="Scalper", seller_id="99")
    cache = tmp_path / "sellers.json"
    crit = Criteria(min_discount=-0.10)
    verify_sellers([near, far], CAT, crit, src, cache, 2, {})
    assert [c["catalog_seller_id"] for c in calls] == ["42"]       # only the listing near MSRP
    assert evaluate(near, CAT, crit).seller_status == "rated"
    assert not evaluate(near, CAT, crit).excluded_reason            # 5% over MSRP, kept

    # A later scan reuses the saved rating without a new search.
    again = Listing("Walmart", "Pokemon Booster Box", 168.0, seller="Card Shop", seller_id="42")
    verify_sellers([again], CAT, crit, src, cache, 2, {})
    assert len(calls) == 1 and again.seller_rating == 4.8


def test_pro_seller_counts_as_reputable():
    l = Listing("Walmart", "Pokemon Booster Box", 160.0, seller="Shop", pro_seller=True)
    assert seller_status(l, Criteria()) == "rated"
