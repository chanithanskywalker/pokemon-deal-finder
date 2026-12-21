# Pokémon TCG deal finder

Searches **Amazon, Walmart, Target and Temu** for sealed Pokémon TCG products, keeps listings from **highly rated sellers**, and compares each price (shipping included) to **MSRP**.

No third-party packages are needed: Python 3.10+ only.

## Phone app

`docs/` is a small web app you can add to your phone's home screen. GitHub runs the scanner every 5 days (`.github/workflows/scan.yml`), saves the results to `docs/deals.json`, and the app shows them with store, discount and seller filters. Until the first scan it shows made-up sample data. The scheduled scan includes listings up to 10% over MSRP (`--min-discount -10`), so the app shows the best available prices; tap **Below MSRP** to hide those. For Walmart listings near MSRP it looks up the marketplace seller's rating (`--seller-cache`, at most 2 lookups per scan, each saved for 30 days). The app shows only trusted sellers (sold by the store, or a rated seller) unless you tap **Include unrated**. Each scan also saves `docs/scan-log.json`, listing every result and why it was kept or dropped.

Setup (one time):
1. **Settings → Secrets and variables → Actions → New repository secret**: name `SERPAPI_KEY`, value your key from serpapi.com.
2. **Settings → Pages**: Source *Deploy from a branch*, branch `main`, folder `/docs`. (Free GitHub accounts need the repository to be public for this. The key stays secret either way.)
3. **Actions → Scan for deals → Run workflow** to run the first scan now.

## Quick start

```bash
cd pokemon-deal-finder

# Try it with sample data (no API key):
python3 -m pokedeals --demo --show-excluded --html deals.html

# Live search:
export SERPAPI_KEY=your_key_here
python3 -m pokedeals --html deals.html --out-csv deals.csv
```

### Where the live data comes from

All four stores block automated scraping (CAPTCHAs and bot detection), so a homemade scraper would break constantly. This tool uses **[SerpApi](https://serpapi.com)**, which runs the searches and returns structured results. The free plan gives 100 searches a month.

| Store   | How it's searched                                   | Seller info available |
|---------|-----------------------------------------------------|-----------------------|
| Amazon  | SerpApi `amazon` engine                             | Usually only product rating and review count |
| Walmart | SerpApi `walmart` engine                            | Seller name (so "Walmart.com" is recognised as first party) |
| Target  | SerpApi `google_shopping`, filtered to store Target | Target is the merchant |
| Temu    | SerpApi `google_shopping`, filtered to store Temu   | Marketplace seller; usually unrated |

Each store × query is one search. The default 4 queries × 4 stores = **16 searches per run**. The scheduled scan skips Temu (Google Shopping returned no Temu listings in testing) and searches 4 queries at the other 3 stores: 12 searches. Use `-q` and `-r` to narrow it:

```bash
python3 -m pokedeals -q "pokemon prismatic evolutions elite trainer box" -r amazon,walmart,target
```

You can also skip the API and use `--csv listings.csv` with listings you collected yourself
(columns: `retailer,title,price,url,shipping,seller,seller_rating,seller_reviews,product_rating,product_reviews,in_stock`; only the first three are required).

## How listings are judged

**Seller trust** (each listing gets one label):

- **Sold by retailer**: Amazon.com, Walmart.com, or Pokémon Center. (Target listings can come from outside sellers, so they are judged on product reviews.)
- **Top-rated seller**: third-party seller rated ≥ `--min-seller-rating` (4.5/5) with ≥ `--min-seller-reviews` (100) reviews. Percent ratings like 96% are converted to a 5-point scale.
- **Seller unrated**: the store didn't publish a seller rating, so the listing passed on the product's rating (≥ 4.5) and review count (≥ 50) instead. Add `--strict-sellers` to drop these.
- Everything else is excluded.

**MSRP comparison**: titles are matched against [`pokedeals/msrp.json`](pokedeals/msrp.json) (ETB, Pokémon Center ETB, booster box, booster bundle, packs, blisters, tins, UPCs, Build & Battle). Pack counts ("10 booster packs") and quantities ("Lot of 2") are multiplied out. Discount = 1 − (price + shipping) / MSRP.

| Discount        | Verdict      |
|-----------------|--------------|
| ≥ 25% off       | Great deal   |
| 10–25% off      | Good deal    |
| within 3%       | Around MSRP  |

By default anything at or below MSRP is shown; use `--min-discount 15` to require 15% off.

**Safety filters**:

- Titles with words like *repack, mystery, proxy, custom, gold metal, code card, empty box* are excluded: they aren't genuine sealed product.
- Used or pre-owned offers are skipped.
- Anything over 50% below MSRP is dropped: in testing these were always accessories (cases, sleeves, empty boxes), fakes or misread titles.
- Accessory titles that name the product they hold ("Acrylic case for Elite Trainer Box") are dropped.
- Every Temu listing is flagged: counterfeit Pokémon cards are common there.

## Keep the MSRPs current

The MSRPs in `msrp.json` are typical US list prices and **change over time** (and special sets often cost more). Check them and edit the file, or add entries for particular sets. Entries are matched top to bottom, so put specific ones first:

```json
{"name": "Prismatic Evolutions ETB", "msrp": 54.99, "all": ["prismatic evolutions"], "any": ["elite trainer box", "etb"]}
```

Or pass your own file: `--msrp-file my_msrp.json`.

## All options

```
python3 -m pokedeals --help
```

## Tests

```bash
python3 -m pytest tests
```
