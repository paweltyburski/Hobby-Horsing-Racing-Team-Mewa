"""Geokodowanie adresów przez Nominatim (OSM), z trwałym cache w data/geocode_cache.json.

Zakres: wyłącznie Gdańsk. Wynik spoza Gdańska = brak współrzędnych.
Nominatim: max 1 zapytanie na sekundę, własny User-Agent.
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

import httpx

CACHE = Path(__file__).resolve().parents[2] / "data" / "geocode_cache.json"
URL = "https://nominatim.openstreetmap.org/search"
UA = {"User-Agent": "mewa-hackathon/0.1 (BEST Coding Marathon)"}
# Granice Gdańska z zapasem: lon_min, lat_max, lon_max, lat_min
VIEWBOX = "18.42,54.45,18.95,54.27"
OTHER_CITIES = re.compile(r"\b(Sopot|Gdynia|Pruszcz|Rumia|Reda|Kolbudy|Żukowo)\b", re.I)


def _load() -> dict:
    if CACHE.exists():
        return json.loads(CACHE.read_text(encoding="utf-8"))
    return {}


def _save(cache: dict) -> None:
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    CACHE.write_text(json.dumps(cache, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")


def _query(client: httpx.Client, q: str) -> dict | None:
    r = client.get(URL, params={
        "q": q, "format": "jsonv2", "limit": 1, "countrycodes": "pl",
        "viewbox": VIEWBOX, "bounded": 1, "addressdetails": 1,
    }, headers=UA)
    r.raise_for_status()
    res = r.json()
    time.sleep(1.1)
    if not res:
        return None
    hit = res[0]
    addr = hit.get("address", {})
    city = addr.get("city") or addr.get("town") or addr.get("village")
    if city != "Gdańsk":
        return {"outside": True, "city": city}
    return {"lat": float(hit["lat"]), "lon": float(hit["lon"]), "display": hit.get("display_name"), "osm": f"{hit.get('osm_type')}/{hit.get('osm_id')}"}


# Nazwy miejsc, których Nominatim nie znajduje, zamienione na adres ulicy (sprawdzony na stronie miejsca).
VENUE_ALIASES = {
    "scena teatralna w domu technika not": "Rajska 6",
    "teatr wybrzeże w gdańsku": "Targ Węglowy 1",
}


def geocode(address: str | None, client: httpx.Client, cache: dict) -> dict | None:
    if not address:
        return None
    key = address.strip().lower()
    if key in VENUE_ALIASES:
        address = VENUE_ALIASES[key]
        key = address.lower()
    if key in cache:
        return cache[key]
    if OTHER_CITIES.search(address):
        cache[key] = {"outside": True}
        return cache[key]
    result = None
    for q in (f"{address}, Gdańsk", address):
        try:
            result = _query(client, q)
        except httpx.HTTPError:
            result = None
        if result:
            break
    cache[key] = result
    return result


def geocode_events(events: list[dict]) -> list[dict]:
    """Uzupełnia lat/lon; wydarzenia spoza Gdańska odrzuca, bez adresu zostawia z None."""
    cache = _load()
    kept = []
    with httpx.Client(timeout=20) as client:
        for ev in events:
            g = geocode(ev.get("address"), client, cache)
            if g and g.get("outside"):
                continue
            if g:
                ev["lat"], ev["lon"] = g["lat"], g["lon"]
            kept.append(ev)
    _save(cache)
    return kept
