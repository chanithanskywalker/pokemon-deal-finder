"""Match listing titles to an MSRP catalog."""
from __future__ import annotations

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
]

_NUM_WORDS = {"two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "ten": 10, "twelve": 12}


@dataclass
class CatalogEntry:
    name: str
    msrp: float
    all: list[str]
    any: list[str]
    per_pack: bool = False


def normalise(text: str) -> str:
    text = text.lower().replace("é", "e").replace("’", "'")
    return re.sub(r"\s+", " ", text)


def load_catalog(path: Optional[Path] = None) -> list[CatalogEntry]:
    data = json.loads(Path(path or DEFAULT_CATALOG).read_text(encoding="utf-8"))
    return [
        CatalogEntry(
            name=p["name"],
            msrp=float(p["msrp"]),
            all=[normalise(k) for k in p.get("all", [])],
            any=[normalise(k) for k in p.get("any", [])],
            per_pack=bool(p.get("per_pack", False)),
        )
        for p in data["products"]
    ]


def _has(title: str, keyword: str) -> bool:
    # Word-boundary match so "etb" doesn't hit inside another word.
    return re.search(r"(?<![a-z0-9])" + re.escape(keyword) + r"(?![a-z0-9])", title) is not None


def suspect_words(title: str) -> list[str]:
    t = normalise(title)
    return [w for w in SUSPECT_WORDS if _has(t, w)]


def pack_count(title: str) -> int:
    """Number of booster packs named in the title (default 1)."""
    t = normalise(title)
    m = re.search(r"(\d+)\s*(?:x\s*)?(?:-\s*)?(?:booster\s*)?packs?\b", t)
    if m:
        return max(1, int(m.group(1)))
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


def match(title: str, catalog: list[CatalogEntry]) -> tuple[Optional[CatalogEntry], int, Optional[float]]:
    """Return (entry, quantity, msrp_for_listing) or (None, 1, None)."""
    t = normalise(title)
    if "pokemon" not in t and "pokémon" not in title.lower():
        return None, 1, None
    for entry in catalog:
        if entry.all and not all(_has(t, k) for k in entry.all):
            continue
        if entry.any and not any(_has(t, k) for k in entry.any):
            continue
        if entry.per_pack:
            n = pack_count(title)
            return entry, n, round(entry.msrp * n, 2)
        n = quantity(title)
        return entry, n, round(entry.msrp * n, 2)
    return None, 1, None
