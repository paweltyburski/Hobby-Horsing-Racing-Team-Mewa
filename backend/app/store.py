"""Magazyn wydarzeń: migawka w data/events.json (na hackathon wystarczy, bez bazy)."""
from __future__ import annotations

import json
from pathlib import Path
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Europe/Warsaw")
ROOT = Path(__file__).resolve().parents[2]
DATA_FILE = ROOT / "data" / "events.json"
LANDMARKS_FILE = ROOT / "data" / "landmarks.geojson"

_cache: dict = {"mtime": None, "data": None}


def load() -> dict:
    if not DATA_FILE.exists():
        return {"generated_at": None, "range": None, "events": []}
    m = DATA_FILE.stat().st_mtime
    if _cache["mtime"] != m:
        _cache["data"] = json.loads(DATA_FILE.read_text(encoding="utf-8"))
        _cache["mtime"] = m
    return _cache["data"]
