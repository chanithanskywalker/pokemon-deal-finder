"""Load listings you collected yourself (e.g. copied from a browser) from CSV.

Columns (header row required; only retailer, title and price are mandatory):
retailer,title,price,url,shipping,seller,seller_rating,seller_reviews,product_rating,product_reviews,in_stock
"""
from __future__ import annotations

import csv
from pathlib import Path

from ..models import Listing
from .util import to_int, to_price, to_rating


def load_csv(path: str | Path) -> list[Listing]:
    out = []
    with open(path, newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            row = {k.strip().lower(): (v or "").strip() for k, v in row.items() if k}
            price = to_price(row.get("price"))
            if not price or not row.get("title"):
                continue
            out.append(Listing(
                retailer=row.get("retailer") or "Unknown",
                title=row["title"],
                price=price,
                url=row.get("url", ""),
                shipping=to_price(row.get("shipping")) or 0.0,
                seller=row.get("seller") or None,
                seller_rating=to_rating(row.get("seller_rating") or None),
                seller_reviews=to_int(row.get("seller_reviews") or None),
                product_rating=to_rating(row.get("product_rating") or None),
                product_reviews=to_int(row.get("product_reviews") or None),
                in_stock=(row.get("in_stock", "yes").lower() not in ("no", "false", "0")),
            ))
    return out
