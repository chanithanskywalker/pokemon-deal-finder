from __future__ import annotations

import csv
import html
from datetime import datetime
from pathlib import Path

from .models import Evaluated

SELLER_LABEL = {
    "retailer": "Sold by retailer",
    "rated": "Top-rated seller",
    "unverified": "Seller unrated*",
    "low": "Low rating",
}


def _fmt_off(d):
    if d is None:
        return "n/a"
    return f"{d * 100:.0f}% off" if d >= 0 else f"{-d * 100:.0f}% over"


def terminal(deals: list[Evaluated], excluded: list[Evaluated], show_excluded: bool = False) -> str:
    lines = []
    if not deals:
        lines.append("No listings met your criteria.")
    else:
        lines.append(f"{'#':>2}  {'Retailer':<8} {'Price':>8} {'MSRP':>8} {'Deal':>9}  {'Seller':<17} Product")
        lines.append("-" * 100)
        for i, e in enumerate(deals, 1):
            l = e.listing
            prod = (f"{e.quantity}x " if e.quantity > 1 else "") + (e.product or "")
            lines.append(f"{i:>2}  {l.retailer:<8} ${l.total:>7.2f} ${e.msrp:>7.2f} {_fmt_off(e.discount):>9}  "
                         f"{SELLER_LABEL.get(e.seller_status, e.seller_status):<17} {prod}")
            lines.append(f"    {l.title[:90]}")
            if l.url:
                lines.append(f"    {l.url}")
            for f in e.flags:
                lines.append(f"    ! {f}")
        lines.append("")
        lines.append("* Seller rating not published by the source; passed on product rating and review count.")
    if show_excluded and excluded:
        lines.append("")
        lines.append(f"Excluded ({len(excluded)}):")
        for e in excluded:
            lines.append(f"  - [{e.listing.retailer}] ${e.listing.total:.2f} {e.listing.title[:70]}  -> {e.excluded_reason}")
    elif excluded:
        lines.append(f"({len(excluded)} listings excluded; use --show-excluded to see why)")
    return "\n".join(lines)


def write_csv(path: Path, deals: list[Evaluated]) -> None:
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["retailer", "product", "quantity", "price_total", "msrp", "discount_pct", "savings",
                    "seller", "seller_status", "seller_rating", "product_rating", "product_reviews",
                    "title", "url", "flags"])
        for e in deals:
            l = e.listing
            w.writerow([l.retailer, e.product, e.quantity, l.total, e.msrp,
                        None if e.discount is None else round(e.discount * 100, 1), e.savings,
                        l.seller or "", e.seller_status, l.seller_rating, l.product_rating, l.product_reviews,
                        l.title, l.url, "; ".join(e.flags)])


def write_html(path: Path, deals: list[Evaluated], excluded: list[Evaluated], meta: str = "") -> None:
    esc = html.escape
    rows = []
    for e in deals:
        l = e.listing
        badge = {"retailer": "ok", "rated": "ok", "unverified": "warn"}.get(e.seller_status, "bad")
        stars = f"{l.product_rating:.1f}★ ({l.product_reviews or 0:,})" if l.product_rating else "—"
        seller = esc(l.seller or "not reported")
        if l.seller_rating is not None:
            seller += f" · {l.seller_rating:.1f}/5"
        flags = "".join(f'<div class="flag">⚠ {esc(f)}</div>' for f in e.flags)
        cls = "great" if (e.discount or 0) >= 0.25 else "good" if (e.discount or 0) >= 0.10 else "even"
        link = f'<a href="{esc(l.url)}" target="_blank" rel="noopener">{esc(l.title)}</a>' if l.url else esc(l.title)
        rows.append(f"""<tr>
<td><span class="ret">{esc(l.retailer)}</span></td>
<td><b>{esc((f"{e.quantity}× " if e.quantity > 1 else "") + (e.product or ""))}</b><div class="t">{link}</div>{flags}</td>
<td class="num">${l.total:,.2f}</td><td class="num muted">${e.msrp:,.2f}</td>
<td class="num"><span class="pill {cls}">{_fmt_off(e.discount)}</span><div class="muted">save ${e.savings:,.2f}</div></td>
<td><span class="badge {badge}">{SELLER_LABEL.get(e.seller_status)}</span><div class="muted">{seller}</div></td>
<td class="muted">{stars}</td></tr>""")
    ex_rows = "".join(
        f"<li>[{esc(e.listing.retailer)}] ${e.listing.total:,.2f} — {esc(e.listing.title)} <i>({esc(e.excluded_reason or '')})</i></li>"
        for e in excluded)
    body = "".join(rows) or '<tr><td colspan="7" class="muted">No listings met your criteria.</td></tr>'
    path.write_text(f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Pokémon TCG deals</title>
<style>
:root{{--bg:#f7f7f5;--card:#fff;--ink:#1d1d1f;--muted:#6b6b70;--line:#e4e4e0;--ok:#1f7a4d;--warn:#9a6700;--bad:#b42318}}
@media(prefers-color-scheme:dark){{:root{{--bg:#151517;--card:#1e1e21;--ink:#ededf0;--muted:#9a9aa2;--line:#2e2e33;--ok:#4cc38a;--warn:#e3b341;--bad:#f97066}}}}
body{{margin:0;background:var(--bg);color:var(--ink);font:14px/1.45 system-ui,-apple-system,Segoe UI,sans-serif}}
main{{max-width:1150px;margin:0 auto;padding:28px 18px}} h1{{font-size:22px;margin:0 0 4px}}
.muted{{color:var(--muted);font-size:12px}} table{{width:100%;border-collapse:collapse;background:var(--card);border:1px solid var(--line);border-radius:10px;overflow:hidden;margin-top:18px}}
th,td{{padding:10px 12px;border-bottom:1px solid var(--line);vertical-align:top;text-align:left}} th{{font-size:12px;color:var(--muted);font-weight:600}}
.num{{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}} .t a{{color:var(--muted);font-size:12px;text-decoration:none}} .t a:hover{{text-decoration:underline}}
.ret{{font-weight:600}} .pill{{font-weight:700}} .great{{color:var(--ok)}} .good{{color:var(--ok);opacity:.85}} .even{{color:var(--muted)}}
.badge{{font-size:12px;font-weight:600}} .badge.ok{{color:var(--ok)}} .badge.warn{{color:var(--warn)}} .badge.bad{{color:var(--bad)}}
.flag{{color:var(--warn);font-size:12px;margin-top:3px}} details{{margin-top:18px}} li{{margin:3px 0;font-size:12px;color:var(--muted)}}
@media(max-width:700px){{td:nth-child(7),th:nth-child(7){{display:none}}}}
</style></head><body><main>
<h1>Pokémon TCG deals</h1><div class="muted">{esc(meta)} · generated {datetime.now():%Y-%m-%d %H:%M}</div>
<table><thead><tr><th>Store</th><th>Product</th><th class="num">Price</th><th class="num">MSRP</th><th class="num">Deal</th><th>Seller</th><th>Reviews</th></tr></thead>
<tbody>{body}</tbody></table>
<p class="muted">Price includes shipping where the store reported it. “Seller unrated” means the store didn't publish a seller rating, so the listing passed on its product rating and review count instead. MSRPs come from msrp.json and should be checked.</p>
<details><summary class="muted">Excluded listings ({len(excluded)})</summary><ul>{ex_rows}</ul></details>
</main></body></html>""", encoding="utf-8")


def to_dict(deals: list[Evaluated], excluded: list[Evaluated], scanned: int, criteria=None) -> dict:
    """JSON-ready summary, used by the web app in docs/."""
    from dataclasses import asdict
    from datetime import timezone

    def one(e: Evaluated) -> dict:
        l = e.listing
        return {
            "retailer": l.retailer, "title": l.title, "url": l.url,
            "price": l.price, "shipping": l.shipping, "total": l.total,
            "product": e.product, "quantity": e.quantity, "msrp": e.msrp,
            "discount": e.discount, "savings": e.savings, "verdict": e.verdict,
            "seller": l.seller, "seller_status": e.seller_status, "seller_rating": l.seller_rating,
            "product_rating": l.product_rating, "product_reviews": l.product_reviews,
            "flags": e.flags,
        }

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "listings_scanned": scanned,
        "excluded_count": len(excluded),
        "criteria": asdict(criteria) if criteria else None,
        "deals": [one(e) for e in deals],
    }
