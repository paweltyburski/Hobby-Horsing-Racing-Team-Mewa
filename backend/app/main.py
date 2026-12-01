"""Mewa API. Kontrakt: docs/kontrakt.md."""
from __future__ import annotations

import json
from datetime import datetime

from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware

from app import store

app = FastAPI(title="Mewa API", version="0.1.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


@app.get("/health")
def health() -> dict:
    d = store.load()
    return {"ok": True, "events": len(d["events"]), "generated_at": d["generated_at"]}


def _in_window(ev: dict, t_from: datetime | None, t_to: datetime | None) -> bool:
    if not ev.get("start"):
        return t_from is None and t_to is None
    s = datetime.fromisoformat(ev["start"])
    e = datetime.fromisoformat(ev["end"]) if ev.get("end") else s
    if t_from and e < t_from:
        return False
    if t_to and s > t_to:
        return False
    return True


@app.get("/events")
def events(
    date: str | None = Query(None, description="YYYY-MM-DD"),
    from_: datetime | None = Query(None, alias="from"),
    to: datetime | None = None,
    free: bool | None = None,
    bbox: str | None = Query(None, description="lon_min,lat_min,lon_max,lat_max"),
    with_coords: bool = False,
) -> dict:
    d = store.load()
    out = []
    box = [float(x) for x in bbox.split(",")] if bbox else None
    for ev in d["events"]:
        if ev.get("visibility", "public") != "public":
            continue  # widoczność według profilu: później (G14+)
        if date and ev.get("date") != date:
            continue
        if (from_ or to) and not _in_window(ev, from_, to):
            continue
        if free is True and ev.get("is_free") is not True:
            continue
        if with_coords and ev.get("lat") is None:
            continue
        if box and ev.get("lat") is not None:
            if not (box[0] <= ev["lon"] <= box[2] and box[1] <= ev["lat"] <= box[3]):
                continue
        out.append(ev)
    out.sort(key=lambda e: (e.get("date") or "", e.get("start") or "9"))
    return {"generated_at": d["generated_at"], "count": len(out), "events": out}


@app.get("/landmarks")
def landmarks() -> dict:
    return json.loads(store.LANDMARKS_FILE.read_text(encoding="utf-8"))
