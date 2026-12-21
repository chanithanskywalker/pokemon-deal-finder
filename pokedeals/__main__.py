"""Command line: python -m pokedeals [options]"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .models import Listing
from .msrp import load_catalog
import json

from .report import terminal, to_dict, write_csv, write_html
from .scoring import Criteria, dedupe, evaluate, rank
from .sources import RETAILERS, SerpApiSource, demo_listings, load_csv

DEFAULT_QUERIES = [
    "pokemon elite trainer box",
    "pokemon booster bundle",
    "pokemon booster box",
    "pokemon booster packs",
]


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="pokedeals", description="Find Pokémon TCG deals below MSRP from highly rated sellers.")
    src = p.add_argument_group("data source (default: live search through SerpApi, needs SERPAPI_KEY)")
    src.add_argument("--demo", action="store_true", help="use built-in sample listings, no API key needed")
    src.add_argument("--csv", metavar="FILE", help="evaluate listings from a CSV file instead of searching")
    src.add_argument("-q", "--query", action="append", help="search query (repeatable). Default: ETBs, bundles, boxes, packs")
    src.add_argument("-r", "--retailers", default=",".join(RETAILERS), help="comma list from: " + ",".join(RETAILERS))

    c = p.add_argument_group("filters")
    c.add_argument("--min-seller-rating", type=float, default=4.5, help="minimum seller rating out of 5 (default 4.5)")
    c.add_argument("--min-seller-reviews", type=int, default=100, help="minimum seller review count (default 100)")
    c.add_argument("--min-product-rating", type=float, default=4.5, help="fallback when seller rating is unknown (default 4.5)")
    c.add_argument("--min-product-reviews", type=int, default=50, help="fallback review count (default 50)")
    c.add_argument("--strict-sellers", action="store_true", help="drop listings whose seller rating is unknown")
    c.add_argument("--min-discount", type=float, default=0.0, help="minimum %% below MSRP, e.g. 10 (default 0 = at or below MSRP)")
    c.add_argument("--max-price", type=float, help="maximum total price")
    c.add_argument("--seller-cache", type=Path, help="JSON file to remember Walmart seller ratings between scans")
    c.add_argument("--max-seller-lookups", type=int, default=3,
                   help="Walmart seller ratings to look up per scan, 1 search each (default 3)")
    c.add_argument("--msrp-file", type=Path, help="custom MSRP catalog JSON (default: bundled msrp.json)")

    o = p.add_argument_group("output")
    o.add_argument("--html", type=Path, help="write an HTML report")
    o.add_argument("--out-csv", type=Path, help="write deals to CSV")
    o.add_argument("--out-json", type=Path, help="write deals to JSON (used by the web app)")
    o.add_argument("--out-log", type=Path, help="write every listing and why it was kept or dropped (JSON)")
    o.add_argument("--show-excluded", action="store_true", help="list excluded listings and why")
    return p


def gather(args, log: dict) -> list[Listing]:
    if args.demo:
        return demo_listings()
    if args.csv:
        return load_csv(args.csv)
    source = SerpApiSource()
    log["searches"] = []
    queries = args.query or DEFAULT_QUERIES
    retailers = [r.strip().lower() for r in args.retailers.split(",") if r.strip()]
    listings: list[Listing] = []
    for r in retailers:
        for q in queries:
            try:
                found = source.search(r, q)
                print(f"  {r:<8} {q!r}: {len(found)} listings", file=sys.stderr)
                log["searches"].append({"store": r, "query": q, "listings": len(found)})
                listings.extend(found)
            except Exception as e:  # keep going if one retailer fails
                print(f"  {r:<8} {q!r}: failed ({e})", file=sys.stderr)
                log["searches"].append({"store": r, "query": q, "error": str(e)[:300]})
    log["fields_seen"] = {k: sorted(v) for k, v in source.fields_seen.items()}
    log["raw_samples"] = source.samples
    log["_source"] = source
    if not listings:
        raise RuntimeError("every search failed or returned nothing; not replacing the last results")
    return listings


def verify_sellers(listings, catalog, criteria, source, cache_path, limit, log) -> None:
    """Look up Walmart marketplace sellers' ratings for listings near or below MSRP.

    Each lookup costs one search, so results are saved in `cache_path` and reused for 30 days.
    """
    from datetime import datetime, timezone

    cache = json.loads(cache_path.read_text()) if cache_path and cache_path.exists() else {}
    now = datetime.now(timezone.utc)

    def fresh(sid):
        c = cache.get(sid)
        return c if c and (now - datetime.fromisoformat(c["checked"])).days < 30 else None

    candidates = []
    for l in listings:
        if l.retailer != "Walmart" or not l.seller_id or l.seller_rating is not None:
            continue
        ev = evaluate(l, catalog, criteria)
        close = ev.discount is not None and ev.discount >= criteria.min_discount
        if ev.seller_status != "retailer" and close and ev.excluded_reason in (None, "seller/product rating below threshold"):
            candidates.append((ev.discount, l))
    candidates.sort(key=lambda t: -t[0])

    lookups = []
    for _, l in candidates:
        if fresh(l.seller_id) or source is None or len(lookups) >= limit:
            continue
        try:
            info = source.walmart_seller(l.seller_id)
        except Exception as e:
            lookups.append({"seller_id": l.seller_id, "seller": l.seller, "error": str(e)[:200]})
            continue
        cache[l.seller_id] = {"name": l.seller, "rating": info["rating"], "reviews": info["reviews"],
                              "pro_seller": info.get("pro_seller", False),
                              "checked": now.isoformat(timespec="seconds")}
        lookups.append({"seller_id": l.seller_id, **cache[l.seller_id], "raw": info["raw"]})

    # Apply every known rating, including ones saved by earlier scans.
    for l in listings:
        c = fresh(l.seller_id) if l.retailer == "Walmart" and l.seller_id else None
        if c and c.get("rating") is not None:
            l.seller_rating, l.seller_reviews = c["rating"], c.get("reviews")
        if c and c.get("pro_seller"):
            l.pro_seller = True
    log["seller_lookups"] = lookups
    print(f"  seller lookups: {len(lookups)} (candidates {len(candidates)})", file=sys.stderr)
    if cache_path:
        cache_path.write_text(json.dumps(cache, indent=1, sort_keys=True), encoding="utf-8")


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    criteria = Criteria(
        min_seller_rating=args.min_seller_rating,
        min_seller_reviews=args.min_seller_reviews,
        min_product_rating=args.min_product_rating,
        min_product_reviews=args.min_product_reviews,
        strict_sellers=args.strict_sellers,
        min_discount=args.min_discount / 100.0,
        max_price=args.max_price,
    )
    try:
        log: dict = {}
        listings = dedupe(gather(args, log))
    except RuntimeError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    catalog = load_catalog(args.msrp_file)
    source = log.pop("_source", None)
    if source is not None or args.seller_cache:
        verify_sellers(listings, catalog, criteria, source, args.seller_cache, args.max_seller_lookups, log)
    deals, excluded = rank([evaluate(l, catalog, criteria) for l in listings])

    print(terminal(deals, excluded, args.show_excluded))
    meta = f"{len(listings)} listings scanned, {len(deals)} deals"
    if args.html:
        write_html(args.html, deals, excluded, meta)
        print(f"\nHTML report: {args.html}")
    if args.out_json:
        data = to_dict(deals, excluded, len(listings), criteria)
        if args.demo:
            data["sample"] = True
        args.out_json.write_text(json.dumps(data, indent=1), encoding="utf-8")
        print(f"JSON: {args.out_json}")
    if args.out_log:
        from collections import Counter
        everything = deals + excluded
        log["by_store"] = {
            store: {"listings": sum(1 for e in everything if e.listing.retailer == store),
                    "deals": sum(1 for e in deals if e.listing.retailer == store),
                    "seller_status": dict(Counter(e.seller_status for e in everything if e.listing.retailer == store))}
            for store in sorted({e.listing.retailer for e in everything})}
        log["drop_reasons"] = dict(Counter((e.excluded_reason or "").split(" (")[0].split(":")[0] for e in excluded).most_common())
        log["listings"] = [{
            "store": e.listing.retailer, "title": e.listing.title, "price": e.listing.total,
            "seller": e.listing.seller, "seller_rating": e.listing.seller_rating,
            "product_rating": e.listing.product_rating, "product_reviews": e.listing.product_reviews,
            "product": e.product, "msrp": e.msrp, "seller_status": e.seller_status,
            "result": e.excluded_reason or "DEAL", "url": e.listing.url,
        } for e in everything]
        args.out_log.write_text(json.dumps(log, indent=1), encoding="utf-8")
        print(f"Log: {args.out_log}")
    if args.out_csv:
        write_csv(args.out_csv, deals)
        print(f"CSV: {args.out_csv}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
