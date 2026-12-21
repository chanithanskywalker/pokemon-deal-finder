"""Match listing titles to an MSRP catalog."""
from __future__ import annotations

import html
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

DEFAULT_CATALOG = Path(__file__).with_name("msrp.json")

# Titles that are almost never a genuine sealed product at a fair comparison.
SUSPECT_WORDS = [
    "proxy", "custom", "fan made", "fan-made", "replica", "fake", "orica",
    "gold metal", "gold foil card", "metal card", "repack", "re-pack",
    "mystery", "random", "bulk lot", "card lot", "lot of cards",
    "empty box", "box only", "no packs", "opened", "code card", "online code",
    "sleeves only", "binder only", "dice", "coin only", "storage box",
    # Accessories whose titles name the product they hold or imitate.
    "acrylic", "protector", "protectors", "protective case", "display case", "case for",
    "magnetic", "sleeves", "card sleeves", "dividers", "playmat", "play mat", "deck box",
    "toploader", "toploaders", "top loader", "binder", "storage", "organizer", "holder",
    "stand", "wrapper", "wrappers", "empty", "compatible", "fits", "style", "inspired",
    "sticker", "stickers", "poster", "keychain", "plush", "figure", "puzzle",
]

# Non-English products have different pack counts and prices, so English MSRPs don't apply.
FOREIGN_WORDS = [
    "japanese", "japan", "jpn", "jp version", "chinese", "simplified", "traditional",
    "s-chinese", "t-chinese", "korean", "thai", "indonesian", "csv", "cbb", "gem pack",
]
# Sets released only in Asia (titles often omit the language).
ASIA_ONLY_SETS = [
    "battle partners", "nihil zero", "stellar miracle", "shiny treasure", "crimson haze",
    "heat wave arena", "mega brave", "mega symphonia", "inferno x", "mega dream",
    "terastal festival", "night wanderer", "super electric breaker", "paradise dragona",
    "wild force", "cyber judge", "clay burst", "snow hazard", "ruler of the black flame",
    "raging surf", "ancient roar", "future flash", "mask of change", "transformation mask",
    "vstar universe", "vmax climax", "eevee heroes", "blue sky stream", "dark phantasma",
    "lost abyss", "incandescent arcana", "paradigm trigger", "star birth", "battle region",
    "time gazer", "space juggler", "fusion arts", "skyscraping perfection",
]

_NUM_WORDS = {"two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "ten": 10, "twelve": 12}


@dataclass
class CatalogEntry:
    name: str
    msrp: float
    all: list[str]
    any: list[str]
    per_pack: bool = False
    packs: int = 0
    none: list[str] = None


def normalise(text: str) -> str:
    text = html.unescape(text).lower().replace("é", "e").replace("’", "'")
    text = re.sub(r"\bpok\W?mon\b", "pokemon", text)  # Walmart drops the é: "Pokmon"
    text = re.sub(r"[—–]", " - ", text)                 # "Evolution—Perfect Order"
    return re.sub(r"\s+", " ", text)


OTHER_GAMES = [
    "magic: the gathering", "magic the gathering", "mtg", "one piece", "lorcana", "yu-gi-oh",
    "yugioh", "dragon ball", "digimon", "flesh and blood", "star wars unlimited", "weiss schwarz",
    "union arena", "sorcery", "metazoo", "gundam",
]
# Words that only appear on Pokemon TCG products (Amazon titles often leave out "Pokemon").
POKEMON_ONLY = [
    "pokemon", "pikachu", "mega evolution", "scarlet & violet", "scarlet and violet",
    "sword & shield", "sword and shield", "sun & moon", "sun and moon", "pokemon center",
    "pokeball", "poke ball", "30th celebration",
    # Product names Pokemon uses and other card games don't.
    "elite trainer box", "elite trainer boxes", "etb", "booster bundle", "booster bundles",
    "build & battle",
]


def is_pokemon(title: str, brand: str = "") -> bool:
    t = normalise(title)
    if any(_has(t, g) for g in OTHER_GAMES):
        return False
    if "pokemon" in normalise(brand or ""):
        return True
    return any(_has(t, w) for w in POKEMON_ONLY) or _has(t, "tcg")


def load_catalog(path: Optional[Path] = None) -> list[CatalogEntry]:
    data = json.loads(Path(path or DEFAULT_CATALOG).read_text(encoding="utf-8"))
    return [
        CatalogEntry(
            name=p["name"],
            msrp=float(p["msrp"]),
            all=[normalise(k) for k in p.get("all", [])],
            any=[normalise(k) for k in p.get("any", [])],
            per_pack=bool(p.get("per_pack", False)),
            packs=int(p.get("packs", 0)),
            none=[normalise(k) for k in p.get("none", [])],
        )
        for p in data["products"]
    ]


def _has(title: str, keyword: str) -> bool:
    # Word-boundary match so "etb" doesn't hit inside another word.
    return re.search(r"(?<![a-z0-9])" + re.escape(keyword) + r"(?![a-z0-9])", title) is not None


def suspect_words(title: str) -> list[str]:
    t = normalise(title)
    return [w for w in SUSPECT_WORDS if _has(t, w)]


def foreign_words(title: str) -> list[str]:
    t = normalise(title)
    return [w for w in FOREIGN_WORDS + ASIA_ONLY_SETS if _has(t, w)]


def pack_count(title: str) -> int:
    """Number of booster packs named in the title (default 1)."""
    t = normalise(title)
    # The number must stand alone: "Violet—151 booster packs" names the 151 set, not 151 packs.
    for m in re.finditer(r"(?<![\w—–-])(\d+)\s*(?:x\s*)?(?:-\s*)?(?:booster\s*)?packs?\b", t):
        n = int(m.group(1))
        if 1 <= n <= 40:
            return n
    m = re.search(r"\b(" + "|".join(_NUM_WORDS) + r")\s+(?:booster\s+)?packs?\b", t)
    if m:
        return _NUM_WORDS[m.group(1)]
    return 1


def quantity(title: str) -> int:
    """How many units of a (non-pack) product the listing sells, e.g. 'Lot of 2 ETBs'."""
    t = normalise(title)
    patterns = [
        r"\b(?:lot|set|bundle|case|pack) of (\d+)\b",
        r"^\s*(\d+)\s*x\b",
        r"\bx\s*(\d+)\s*$",
        r"\((\d+)\s*(?:ct|count|units?)\)",
        r"\b(\d+)\s*(?:ct|count)\b",
    ]
    for p in patterns:
        m = re.search(p, t)
        if m:
            n = int(m.group(1))
            if 1 <= n <= 50:
                return n
    return 1


def match(title: str, catalog: list[CatalogEntry], brand: str = "") -> tuple[Optional[CatalogEntry], int, Optional[float]]:
    """Return (entry, quantity, msrp_for_listing) or (None, 1, None)."""
    t = normalise(title)
    if not is_pokemon(title, brand):
        return None, 1, None
    for entry in catalog:
        if entry.all and not all(_has(t, k) for k in entry.all):
            continue
        if entry.any and not any(_has(t, k) for k in entry.any):
            continue
        if entry.none and any(_has(t, k) for k in entry.none):
            continue
        if entry.per_pack:
            n = pack_count(title)
            return entry, n, round(entry.msrp * n, 2)
        if entry.packs:
            packs = pack_count(title)
            if packs > 1 and packs != entry.packs:
                # e.g. an 18-pack half box: price it per pack.
                return entry, 1, round(entry.msrp / entry.packs * packs, 2)
        n = quantity(title)
        if entry.packs and n == entry.packs:
            n = 1  # "Booster Bundle (6 Count)" counts the packs inside, not 6 bundles
        return entry, n, round(entry.msrp * n, 2)
    return None, 1, None
