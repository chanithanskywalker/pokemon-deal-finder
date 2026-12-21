"""Live search through SerpApi (https://serpapi.com).

Amazon, Walmart, Target and Temu all block automated scraping, so this tool
goes through SerpApi, which runs the searches and returns JSON:

* Amazon  -> SerpApi "amazon" engine
* Walmart -> SerpApi "walmart" engine (includes the seller name)
* Target, Temu -> SerpApi "google_shopping" engine, keeping only offers whose
  store is Target / Temu (neither has an engine of its own)

Set SERPAPI_KEY in the environment. Each retailer x query is one search.
"""
from __future__ import annotations

import html
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Callable, Optional

from ..models import Listing
from .util import shipping_from_text, to_int, to_price, to_rating

ENDPOINT = "https://serpapi.com/search.json"
RETAILERS = ["amazon", "walmart", "target", "temu"]

Fetcher = Callable[[dict], dict]


def _http_fetch(params: dict) -> dict:
    url = ENDPOINT + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": "pokedeals/0.1"})
    last: Exception | None = None
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", "replace")[:300]
            if e.code in (429, 500, 502, 503) and attempt < 2:
                time.sleep(2 ** attempt * 2)
                last = e
                continue
            raise RuntimeError(f"SerpApi HTTP {e.code}: {body}") from e
        except urllib.error.URLError as e:
            last = e
            time.sleep(2 ** attempt)
    raise RuntimeError(f"SerpApi request failed: {last}")


def _used(item: dict) -> bool:
    text = " ".join(str(item.get(k, "")) for k in ("condition", "second_hand_condition", "title")).lower()
    return any(w in text for w in ("pre-owned", "used", "refurbished"))


# ---- parsers (pure functions, unit-tested against sample payloads) ----------

def parse_amazon(data: dict) -> list[Listing]:
    out = []
    for it in data.get("organic_results", []) or []:
        price = to_price(it.get("extracted_price")) or to_price(it.get("price"))
        if not price or _used(it):
            continue
        seller = it.get("seller") or it.get("sold_by")
        if isinstance(seller, dict):
            seller = seller.get("name")
        out.append(Listing(
            retailer="Amazon",
            brand=str(it.get("brand") or ""),
            title=html.unescape(it.get("title", "")),
            price=price,
            url=it.get("link_clean") or it.get("link", ""),
            shipping=shipping_from_text(it.get("delivery")),
            seller=seller,
            seller_rating=to_rating(it.get("seller_rating")),
            product_rating=to_rating(it.get("rating")),
            product_reviews=to_int(it.get("reviews")),
            in_stock=not it.get("out_of_stock", False),
        ))
    return out


def parse_walmart(data: dict) -> list[Listing]:
    out = []
    for it in data.get("organic_results", []) or []:
        offer = it.get("primary_offer") or {}
        price = to_price(offer.get("offer_price")) or to_price(it.get("price"))
        if not price or _used(it):
            continue
        out.append(Listing(
            retailer="Walmart",
            title=html.unescape(it.get("title", "")),
            price=price,
            url=it.get("product_page_url", ""),
            shipping=to_price(it.get("shipping_price")) or 0.0,
            shipping_unknown=(it.get("free_shipping") is False and not it.get("shipping_price")),
            seller=it.get("seller_name"),
            seller_id=str(it.get("catalog_seller_id") or ""),
            seller_rating=to_rating(it.get("seller_rating")),
            seller_reviews=to_int(it.get("seller_reviews")),
            product_rating=to_rating(it.get("rating")),
            product_reviews=to_int(it.get("reviews")),
            in_stock=not it.get("out_of_stock", False),
        ))
    return out


def parse_google_shopping(data: dict, store: str) -> list[Listing]:
    """Keep only offers sold through `store` ("Target" or "Temu")."""
    out = []
    want = store.lower()
    results = (data.get("shopping_results") or []) + (data.get("inline_shopping_results") or [])
    for it in results:
        source = str(it.get("source", ""))
        if want not in source.lower():
            continue
        price = to_price(it.get("extracted_price")) or to_price(it.get("price"))
        if not price or _used(it):
            continue
        out.append(Listing(
            retailer=store,
            title=html.unescape(it.get("title", "")),
            price=price,
            url=it.get("product_link") or it.get("link", ""),
            shipping=shipping_from_text(it.get("delivery") or it.get("extensions")),
            # Google names the store, not the seller (Target Plus sellers also show as "Target").
            seller=it.get("seller") or None,
            seller_rating=to_rating(it.get("store_rating")),
            seller_reviews=to_int(it.get("store_reviews")),
            product_rating=to_rating(it.get("rating")),
            product_reviews=to_int(it.get("reviews")),
        ))
    return out


_RATING_KEYS = ("seller_rating", "average_rating", "overall_rating", "rating", "positive_rating")
_REVIEW_KEYS = ("seller_reviews", "review_count", "reviews_count", "total_reviews", "ratings_count", "reviews")


def _find(obj, keys, depth=0):
    """First value under any of `keys`, searching nested dicts (seller sections first)."""
    if depth > 4 or not isinstance(obj, dict):
        return None
    for k in keys:
        if k in obj and not isinstance(obj[k], (dict, list)):
            return obj[k]
    nested = sorted((k for k, v in obj.items() if isinstance(v, dict)), key=lambda k: "seller" not in k)
    for k in nested:
        found = _find(obj[k], keys, depth + 1)
        if found is not None:
            return found
    return None


def parse_walmart_seller(data: dict) -> dict:
    """Rating (0-5) and review count from a SerpApi walmart_seller response."""
    return {
        "rating": to_rating(_find(data, _RATING_KEYS)),
        "reviews": to_int(_find(data, _REVIEW_KEYS)),
    }


class SerpApiSource:
    def __init__(self, api_key: Optional[str] = None, fetch: Optional[Fetcher] = None):
        self.api_key = api_key or os.environ.get("SERPAPI_KEY", "")
        self.fetch = fetch or _http_fetch
        self.fields_seen: dict[str, set] = {}   # result fields each store returned, for auditing
        self.samples: dict[str, list] = {}      # a few raw results per store, for auditing

    def _get(self, retailer: str, params: dict) -> dict:
        data = self.fetch(params)
        seen = self.fields_seen.setdefault(retailer, set())
        for key in ("organic_results", "shopping_results", "inline_shopping_results"):
            for item in data.get(key) or []:
                seen.update(item.keys())
                sample = self.samples.setdefault(retailer, [])
                if len(sample) < 4:
                    sample.append({k: v for k, v in item.items()
                                   if "thumbnail" not in k and "token" not in k and k != "source_icon"})
        return data
        if not self.api_key and fetch is None:
            raise RuntimeError("Set SERPAPI_KEY (get one at serpapi.com) or use --demo / --csv.")

    def walmart_seller(self, seller_id: str) -> dict:
        """Look up a Walmart marketplace seller's rating (one SerpApi search)."""
        data = self.fetch({"api_key": self.api_key, "engine": "walmart_seller", "catalog_seller_id": seller_id})
        info = parse_walmart_seller(data)
        seller = data.get("seller_results") or {}
        info["pro_seller"] = bool(seller.get("pro_seller"))
        # Only rating fields go in the (public) scan log: no business names, addresses or phones.
        info["raw"] = {k: seller.get(k) for k in ("name", "status", "rating", "reviews", "pro_seller") if k in seller}
        return info

    def search(self, retailer: str, query: str) -> list[Listing]:
        base: dict[str, Any] = {"api_key": self.api_key}
        r = retailer.lower()
        if r == "amazon":
            return parse_amazon(self._get("amazon", {**base, "engine": "amazon", "k": query, "amazon_domain": "amazon.com"}))
        if r == "walmart":
            return parse_walmart(self._get("walmart", {**base, "engine": "walmart", "query": query}))
        if r in ("target", "temu"):
            store = "Target" if r == "target" else "Temu"
            data = self._get(r, {**base, "engine": "google_shopping", "q": f"{query} {store}",
                               "gl": "us", "hl": "en", "num": 60})
            return parse_google_shopping(data, store)
        raise ValueError(f"unknown retailer {retailer!r}; choose from {RETAILERS}")
