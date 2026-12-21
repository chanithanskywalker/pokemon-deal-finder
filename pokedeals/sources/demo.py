"""Made-up sample listings so the tool can be tried without an API key."""
from ..models import Listing


def demo_listings() -> list[Listing]:
    L = Listing
    return [
        L("Amazon", "Pokemon TCG: Scarlet & Violet Elite Trainer Box", 39.99, "https://www.amazon.com/dp/EXAMPLE1",
          seller="Amazon.com", product_rating=4.8, product_reviews=5120),
        L("Amazon", "Pokemon TCG Booster Bundle - 6 Packs", 21.49, "https://www.amazon.com/dp/EXAMPLE2",
          product_rating=4.7, product_reviews=2210),
        L("Amazon", "Pokemon Booster Box 36 Packs Sealed", 199.00, "https://www.amazon.com/dp/EXAMPLE3",
          seller="CardKingdomResale", seller_rating=4.9, seller_reviews=880),
        L("Amazon", "Pokemon Mystery Repack Box - 10 Packs Guaranteed Hits", 34.99, "https://www.amazon.com/dp/EXAMPLE4",
          product_rating=4.1, product_reviews=340),
        L("Walmart", "Pokemon Trading Card Game: Elite Trainer Box", 44.97, "https://www.walmart.com/ip/EXAMPLE5",
          seller="Walmart.com", product_rating=4.8, product_reviews=1830),
        L("Walmart", "Pokemon TCG 3 Booster Packs Blister", 11.97, "https://www.walmart.com/ip/EXAMPLE6",
          seller="Walmart.com", product_rating=4.7, product_reviews=920),
        L("Walmart", "Pokemon TCG: Mega Evolution Booster Box", 169.99, "https://www.walmart.com/ip/EXAMPLE13",
          seller="Example Card Shop", seller_rating=4.8, seller_reviews=1250, product_rating=4.3, product_reviews=22),
        L("Walmart", "Pokemon Booster Box 36 Packs", 129.99, "https://www.walmart.com/ip/EXAMPLE7",
          seller="QuickFlipCards", seller_rating=3.6, seller_reviews=45),
        L("Target", "Pokemon Trading Card Game: Mini Tin", 7.99, "https://www.target.com/p/EXAMPLE8",
          product_rating=4.6, product_reviews=410),
        L("Target", "Pokemon TCG Booster Bundle", 26.99, "https://www.target.com/p/EXAMPLE9",
          product_rating=4.8, product_reviews=760),
        L("Temu", "Pokemon Cards Booster Box 36 Packs English", 24.99, "https://www.temu.com/EXAMPLE10",
          product_rating=4.2, product_reviews=95),
        L("Temu", "55pcs Pokemon Gold Metal Cards Collection", 9.99, "https://www.temu.com/EXAMPLE11",
          product_rating=4.5, product_reviews=1200),
    ]
