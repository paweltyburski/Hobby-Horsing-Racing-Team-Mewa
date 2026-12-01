"""Rozpoznawalne miejsca Gdańska: jedyne punkty miejsc na mapie (reszta POI jest ukryta)."""

from __future__ import annotations

import json
from functools import lru_cache

from fastapi import APIRouter

from .config import PACKAGE_DATA_DIR

router = APIRouter(tags=["mapa"])


@lru_cache
def _landmarks() -> dict:
    return json.loads((PACKAGE_DATA_DIR / "landmarks.geojson").read_text(encoding="utf-8"))


@router.get("/landmarks")
def landmarks() -> dict:
    return _landmarks()
