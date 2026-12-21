"""Seller vetting and deal scoring."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Optional

from .models import Evaluated, Listing
from .msrp import CatalogEntry, foreign_words, match, normalise, suspect_words

# Sellers that are the retailer itself (or the official Pokemon store).
FIRST_PARTY = {
    "amazon": ["amazon.com", "amazon"],
    "walmart": ["walmart.com", "walmart"],
    # Target's site also lists outside sellers (Target Plus), and Google Shopping
    # shows them all as "Target", so Target listings are never assumed first party.
    "target": [],
    "temu": [],  # Temu is a marketplace: there is no first-party seller.
}
OFFICIAL_SELLERS = ["pokemon center", "the pokemon company"]


@dataclass
class Criteria:
    min_seller_rating: float = 4.5     # 0-5 scale
    min_seller_reviews: int = 100
    min_product_rating: float = 4.5    # used when seller rating is unknown
    min_product_reviews: int = 50
    strict_sellers: bool = False       # drop listings whose seller can't be rated
    min_discount: float = 0.0          # 0.10 == at least 10% below MSRP
    max_discount: float = 0.5          # deeper "discounts" are treated as not genuine
    max_price: Optional[float] = None


def seller_status(listing: Listing, c: Criteria) -> str:
    seller = normalise(listing.seller or "")
    retailer = listing.retailer.lower()
    if seller and (seller in FIRST_PARTY.get(retailer, []) or any(s in seller for s in OFFICIAL_SELLERS)):
        return "retailer"
    if listing.pro_seller:
        return "rated"
    if listing.seller_rating is not None:
        enough = listing.seller_reviews is None or listing.seller_reviews >= c.min_seller_reviews
        if listing.seller_rating >= c.min_seller_rating and enough:
            return "rated"
        return "low"
    # No seller rating published by the source: fall back to the product's own reviews.
    if (listing.product_rating or 0) >= c.min_product_rating and (listing.product_reviews or 0) >= c.min_product_reviews:
        return "unverified"
    return "low"


def evaluate(listing: Listing, catalog: list[CatalogEntry], c: Criteria) -> Evaluated:
    ev = Evaluated(listing=listing)

    bad = suspect_words(listing.title)
    if bad:
        ev.flags.append("suspect title: " + ", ".join(bad))
        ev.excluded_reason = "not a genuine sealed product (" + bad[0] + ")"

    foreign = foreign_words(listing.title)
    if foreign and not ev.excluded_reason:
        ev.excluded_reason = f"non-English product ({foreign[0]}); English MSRP doesn't apply"

    if listing.retailer.lower() == "temu":
        ev.flags.append("Temu: high counterfeit risk for TCG products")

    entry, qty, msrp = match(listing.title, catalog, listing.brand)
    if entry:
        ev.product, ev.quantity, ev.msrp = entry.name, qty, msrp
        ev.discount = round(1 - listing.total / msrp, 4) if msrp else None
        # Prices far below MSRP are almost always an accessory, a fake, or a misread title.
        if ev.discount is not None and ev.discount > c.max_discount and not ev.excluded_reason:
            ev.excluded_reason = f"over {c.max_discount:.0%} below MSRP: too good to be genuine"
    elif not ev.excluded_reason:
        ev.excluded_reason = "no MSRP match"

    ev.seller_status = seller_status(listing, c)
    if listing.shipping_unknown:
        ev.flags.append("shipping not free and not included in price: check the total at checkout")
    if ev.seller_status == "unverified":
        ev.flags.append("seller rating not published; passed on product reviews")

    if ev.excluded_reason:
        return ev
    if not listing.in_stock:
        ev.excluded_reason = "out of stock"
    elif ev.discount is not None and ev.discount < c.min_discount:
        ev.excluded_reason = "not enough below MSRP"
    elif ev.seller_status == "low":
        ev.excluded_reason = "seller/product rating below threshold"
    elif ev.seller_status == "unverified" and c.strict_sellers:
        ev.excluded_reason = "seller rating unknown (strict mode)"
    elif c.max_price is not None and listing.total > c.max_price:
        ev.excluded_reason = f"over max price ${c.max_price:.2f}"
    return ev


def dedupe(listings: Iterable[Listing]) -> list[Listing]:
    seen, out = set(), []
    for l in listings:
        key = (l.retailer, l.url or normalise(l.title), l.price)
        if key not in seen:
            seen.add(key)
            out.append(l)
    return out


def rank(evaluated: list[Evaluated]) -> tuple[list[Evaluated], list[Evaluated]]:
    """Split into (deals sorted best first, excluded)."""
    trust = {"retailer": 0, "rated": 1, "unverified": 2, "low": 3}
    deals = [e for e in evaluated if not e.excluded_reason]
    deals.sort(key=lambda e: (-(e.discount or 0), trust.get(e.seller_status, 9), e.listing.total))
    excluded = [e for e in evaluated if e.excluded_reason]
    return deals, excluded
