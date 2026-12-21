from __future__ import annotations

import re
from typing import Any, Optional


def to_price(value: Any) -> Optional[float]:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    m = re.search(r"(\d[\d,]*\.?\d*)", str(value))
    return float(m.group(1).replace(",", "")) if m else None


def to_int(value: Any) -> Optional[int]:
    if value is None:
        return None
    if isinstance(value, int):
        return value
    m = re.search(r"(\d[\d,]*)", str(value))
    return int(m.group(1).replace(",", "")) if m else None


def to_rating(value: Any) -> Optional[float]:
    """Normalise a rating to 0-5. Accepts 4.7, '4.7 out of 5', '96%' or 96."""
    if value is None:
        return None
    pct = "%" in str(value)
    v = to_price(value)
    if v is None:
        return None
    if pct or v > 5:
        v = v / 20.0
    return round(min(v, 5.0), 2)


def shipping_from_text(text: Any) -> float:
    """'Free delivery' -> 0, '$5.99 shipping' -> 5.99, unknown -> 0."""
    if not text:
        return 0.0
    if isinstance(text, list):
        text = " ".join(str(t) for t in text)
    s = str(text).lower()
    if "free" in s:
        return 0.0
    m = re.search(r"\$\s*(\d+\.?\d*)\s*(?:delivery|shipping)", s)
    return float(m.group(1)) if m else 0.0
