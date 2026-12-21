from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class Listing:
    """One product offer as returned by a retailer source."""

    retailer: str                      # "Amazon", "Walmart", "Target", "Temu"
    title: str
    price: float                       # item price in USD
    url: str = ""
    shipping: float = 0.0              # 0 when free or unknown
    seller: Optional[str] = None       # e.g. "Walmart.com", "CardShopXYZ"
    seller_rating: Optional[float] = None   # normalised to a 0-5 scale
    seller_reviews: Optional[int] = None
    product_rating: Optional[float] = None  # 0-5
    product_reviews: Optional[int] = None
    in_stock: bool = True
    brand: str = ""
    seller_id: str = ""
    pro_seller: bool = False         # Walmart "Pro Seller": vetted by Walmart for performance              # store's seller id, used to look up the seller's rating
    shipping_unknown: bool = False   # store says shipping isn't free but not what it costs

    @property
    def total(self) -> float:
        return round(self.price + (self.shipping or 0.0), 2)


@dataclass
class Evaluated:
    """A listing after MSRP matching and seller vetting."""

    listing: Listing
    product: Optional[str] = None      # matched catalog name
    quantity: int = 1
    msrp: Optional[float] = None       # MSRP for the whole listing (x quantity)
    discount: Optional[float] = None   # 0.20 == 20% below MSRP; negative == markup
    seller_status: str = "unknown"     # "retailer", "rated", "unverified", "low"
    flags: list[str] = field(default_factory=list)
    excluded_reason: Optional[str] = None

    @property
    def savings(self) -> Optional[float]:
        if self.msrp is None:
            return None
        return round(self.msrp - self.listing.total, 2)

    @property
    def verdict(self) -> str:
        if self.discount is None:
            return "No MSRP"
        if self.discount >= 0.25:
            return "Great deal"
        if self.discount >= 0.10:
            return "Good deal"
        if self.discount >= -0.03:
            return "Around MSRP"
        return "Above MSRP"
