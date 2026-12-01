"""Rozpoznawalne miejsca Gdańska: jedyne punkty miejsc na mapie (reszta POI jest ukryta)."""

from __future__ import annotations

import json
from functools import lru_cache

from fastapi import APIRouter

from ..config import PACKAGE_DATA_DIR

router = APIRouter(tags=["mapa"])


@lru_cache
def _landmarks() -> dict:
    return json.loads((PACKAGE_DATA_DIR / "landmarks.geojson").read_text(encoding="utf-8"))


@router.get("/landmarks")
def landmarks() -> dict:
    return _landmarks()


@lru_cache
def _districts() -> dict:
    return json.loads((PACKAGE_DATA_DIR / "gdansk_dzielnice.geojson").read_text(encoding="utf-8"))


@router.get("/districts")
def districts() -> list[dict]:
    """Dzielnice Gdańska z punktem środkowym (do wyboru „skąd ruszasz”)."""
    out = []
    for f in _districts()["features"]:
        lng, lat = f["properties"]["center"]  # środek dzielnicy wg OSM (Nominatim)
        out.append({"name": f["properties"]["name"], "lat": lat, "lng": lng})
    return sorted(out, key=lambda d: d["name"])
