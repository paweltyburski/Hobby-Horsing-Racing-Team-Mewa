from __future__ import annotations

from math import asin, cos, radians, sin, sqrt


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    dlat, dlng = radians(lat2 - lat1), radians(lng2 - lng1)
    a = sin(dlat / 2) ** 2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(dlng / 2) ** 2
    return 2 * 6371.0 * asin(sqrt(a))


# --- granice Gdańska i dzielnice (OSM) ---------------------------------------------------

import json
import re
from functools import lru_cache
from pathlib import Path

_DISTRICTS_FILE = Path(__file__).parent / "data" / "gdansk_dzielnice.geojson"
_OTHER_CITY = re.compile(r"\b(sopot|gdynia|pruszcz|rumia|reda|kolbudy|zukowo|straszyn|wejherowo)\b")


def _rings(geom: dict) -> list[list[list[float]]]:
    if geom["type"] == "Polygon":
        return [geom["coordinates"][0]]
    if geom["type"] == "MultiPolygon":
        return [poly[0] for poly in geom["coordinates"]]
    return []


@lru_cache
def _districts() -> list[tuple[str, list[list[list[float]]]]]:
    data = json.loads(_DISTRICTS_FILE.read_text(encoding="utf-8"))
    return [(f["properties"]["name"], _rings(f["geometry"])) for f in data["features"]]


def _in_ring(lng: float, lat: float, ring: list[list[float]]) -> bool:
    inside = False
    j = len(ring) - 1
    for i in range(len(ring)):
        xi, yi = ring[i][0], ring[i][1]
        xj, yj = ring[j][0], ring[j][1]
        if (yi > lat) != (yj > lat) and lng < (xj - xi) * (lat - yi) / (yj - yi + 1e-15) + xi:
            inside = not inside
        j = i
    return inside


def district_of(lat: float, lng: float) -> str | None:
    """Nazwa dzielnicy Gdańska albo None, gdy punkt leży poza Gdańskiem."""
    for name, rings in _districts():
        if any(_in_ring(lng, lat, r) for r in rings):
            return name
    return None


def districts_list() -> list[dict]:
    """Dzielnice Gdańska z punktem środkowym wg OSM (do wyboru „skąd ruszasz”)."""
    data = json.loads(_DISTRICTS_FILE.read_text(encoding="utf-8"))
    out = []
    for f in data["features"]:
        lng, lat = f["properties"]["center"]
        out.append({"name": f["properties"]["name"], "lat": lat, "lng": lng})
    return sorted(out, key=lambda d: d["name"])


def mentions_other_city(text: str | None) -> bool:
    from .textutil import fold
    return bool(text) and bool(_OTHER_CITY.search(fold(text)))
