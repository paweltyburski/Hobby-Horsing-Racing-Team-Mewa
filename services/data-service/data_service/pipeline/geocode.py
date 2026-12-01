"""Geokodowanie adresów (opcjonalne, GEOCODER=nominatim). Wynik oznaczany jako origin='derived'.

Nominatim: max 1 zapytanie/s, wyniki w cache w SQLite (geocode_cache), także nieudane.
"""

from __future__ import annotations

import logging
import re
import sqlite3
import time
from typing import Protocol

import httpx

from .. import db
from ..textutil import fold
from ..timeutil import now_utc

log = logging.getLogger(__name__)

# "ul. Wita Stwosza 53", "al. Grunwaldzka 76/78", "Plac Solidarności 1"
_PREFIX = re.compile(r"^\s*(?:ul\.|ulica|al\.|aleja|aleje|pl\.|os\.|osiedle)\s*", re.I)
_STREET = re.compile(
    r"([A-ZŁŚŻŹĆŃÓĘĄ][\wąćęłńóśźżĄĆĘŁŃÓŚŹŻ.\- ]{2,40}?\s\d+[a-zA-Z]?(?:/\d+[a-zA-Z]?)?)\b"
)
_KNOWN_CITIES = ("gdansk", "gdynia", "sopot", "pruszcz", "kolbudy")


def address_query(address: str) -> str | None:
    """Wyciąga z tekstu typu „Aula 021 …, ul. Wita Stwosza 51" zapytanie „Wita Stwosza 51, Gdańsk"."""
    parts = [p.strip() for p in address.split(",")]
    # najpierw fragmenty z jawnym „ul./al./pl.", potem pozostałe od końca (adres zwykle jest na końcu)
    prefixed = [p for p in parts if _PREFIX.match(p)]
    others = [p for p in reversed(parts) if not _PREFIX.match(p)]
    street = None
    for part in prefixed + others:
        m = _STREET.search(_PREFIX.sub("", part))
        if m:
            street = m.group(1).strip()
            break
    if not street:
        return None
    folded = fold(address)
    city = next((c for c in _KNOWN_CITIES if c in folded), "gdansk")
    city_name = {"gdansk": "Gdańsk", "gdynia": "Gdynia", "sopot": "Sopot",
                 "pruszcz": "Pruszcz Gdański", "kolbudy": "Kolbudy"}[city]
    return f"{street}, {city_name}"


def poi_query(address: str) -> str | None:
    """Zapasowe zapytanie dla nazw miejsc bez ulicy („Stary Maneż" → „Stary Maneż, Gdańsk")."""
    words = address.split()
    if not 1 <= len(words) <= 6 or fold(address).strip() in {"online", "brak", "-"}:
        return None
    folded = fold(address)
    if any(c in folded for c in _KNOWN_CITIES):
        return address
    return f"{address}, Gdańsk"


class Geocoder(Protocol):
    def geocode(self, address: str) -> tuple[float, float] | None: ...


class NoGeocoder:
    def geocode(self, address: str) -> tuple[float, float] | None:
        return None


class NominatimGeocoder:
    URL = "https://nominatim.openstreetmap.org/search"

    def __init__(self, conn: sqlite3.Connection, user_agent: str) -> None:
        self._conn = conn
        self._client = httpx.Client(headers={"User-Agent": user_agent}, timeout=15)
        self._last = 0.0

    def geocode(self, address: str) -> tuple[float, float] | None:
        for query in dict.fromkeys(q for q in (address_query(address), poi_query(address)) if q):
            hit = self._lookup(query)
            if hit:
                return hit
        return None

    def _lookup(self, query: str) -> tuple[float, float] | None:
        cached = db.geocode_cache_get(self._conn, query)
        if cached is not None:
            return (cached["lat"], cached["lng"]) if cached["lat"] is not None else None

        wait = 1.1 - (time.monotonic() - self._last)
        if wait > 0:
            time.sleep(wait)
        self._last = time.monotonic()
        try:
            resp = self._client.get(
                self.URL,
                params={"q": query, "format": "jsonv2", "limit": 1, "countrycodes": "pl"},
            )
            resp.raise_for_status()
            results = resp.json()
        except httpx.HTTPError as exc:
            log.warning("Geokodowanie %r nieudane: %s", query, exc)
            return None  # nie zapisujemy w cache – spróbujemy następnym razem
        hit = (float(results[0]["lat"]), float(results[0]["lon"])) if results else None
        db.geocode_cache_put(self._conn, query, *(hit or (None, None)), now_utc())
        return hit


def make_geocoder(kind: str, conn: sqlite3.Connection, user_agent: str) -> Geocoder:
    if kind == "nominatim":
        return NominatimGeocoder(conn, user_agent)
    return NoGeocoder()
