"""Drobne narzędzia (czas, tekst, odległość) – kopie z serwisu danych, żeby serwisy nie zależały od siebie w kodzie."""

from __future__ import annotations

import unicodedata
from datetime import date, datetime
from math import asin, cos, radians, sin, sqrt
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Europe/Warsaw")


def today_local() -> date:
    return datetime.now(TZ).date()


def fold(text: str) -> str:
    """Małe litery, bez polskich znaków i diakrytyków (ł → l)."""
    text = text.lower().replace("ł", "l")
    text = unicodedata.normalize("NFKD", text)
    return "".join(c for c in text if not unicodedata.combining(c))


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    dlat, dlng = radians(lat2 - lat1), radians(lng2 - lng1)
    a = sin(dlat / 2) ** 2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(dlng / 2) ** 2
    return 2 * 6371.0 * asin(sqrt(a))
