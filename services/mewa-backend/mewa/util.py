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


# Potoczne nazwy dzielnic → oficjalne dzielnice Gdańska (OSM)
DISTRICT_ALIASES: dict[str, list[str]] = {
    "wrzeszcz": ["Wrzeszcz Górny", "Wrzeszcz Dolny"],
    "zaspa": ["Zaspa-Młyniec", "Zaspa-Rozstaje"],
    "orunia": ["Orunia - Święty Wojciech - Lipce", "Orunia Górna - Gdańsk Południe"],
    "morena": ["Piecki-Migowo"],
    "przymorze": ["Przymorze Wielkie", "Przymorze Małe"],
    "srodmiescie": ["Śródmieście"],
    "centrum": ["Śródmieście"],
    "stare miasto": ["Śródmieście"],
    "glowne miasto": ["Śródmieście"],
    "zabianka": ["Żabianka-Wejhera-Jelitkowo-Tysiąclecia"],
    "jelitkowo": ["Żabianka-Wejhera-Jelitkowo-Tysiąclecia"],
    "ujescisko": ["Ujeścisko - Łostowice"],
    "lostowice": ["Ujeścisko - Łostowice"],
    "gdansk poludnie": ["Orunia Górna - Gdańsk Południe", "Ujeścisko - Łostowice"],
    "migowo": ["Piecki-Migowo"],
    "piecki": ["Piecki-Migowo"],
    "sobieszewo": ["Wyspa Sobieszewska"],
    "gorki zachodnie": ["Krakowiec - Górki Zachodnie"],
}


def resolve_district(name: str, districts: list[dict]) -> list[str]:
    """„Zaspa” → [„Zaspa-Młyniec”, „Zaspa-Rozstaje”]; nieznana → []."""
    key = fold(name).strip()
    if key in DISTRICT_ALIASES:
        return DISTRICT_ALIASES[key]
    exact = [d["name"] for d in districts if fold(d["name"]) == key]
    return exact or [d["name"] for d in districts if key and key in fold(d["name"])]


def canonical_district(name: str | None, districts: list[dict] | None = None) -> str | None:
    """Nazwa dzielnicy w postaci kanonicznej (jak w `/districts`): „Wrzeszcz” → „Wrzeszcz Górny”.
    Bez listy dzielnic rozpoznaje tylko potoczne nazwy z `DISTRICT_ALIASES`; nieznana → bez zmian."""
    if not name or not name.strip():
        return None
    names = resolve_district(name, districts or [])
    return names[0] if names else name.strip()
