"""Wydarzenia dodawane ręcznie przez organizatorów (osobna funkcja, uzgodniona z jury).

Każde takie wydarzenie:
- ma `added_by="organizator"` i w aplikacji znaczek „dodane przez organizatora”,
- ma link do strony organizatora albo wydarzenia (wymagany: zasada „każde wydarzenie ma źródło”),
- może mieć ograniczoną widoczność (tylko studenci / tylko zweryfikowani studenci).

Na demo dostęp chroni prosty klucz organizatora (`ORGANIZER_KEY`, domyślnie „demo”).
"""

from __future__ import annotations

import os
import secrets
import sqlite3
from datetime import date as Date, date, datetime, time
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel, Field, HttpUrl

from .. import db
from ..geo import district_of
from ..models import Event, Geo, Indoor, Price, SourceRef
from ..pipeline.dedup import dedup_key
from ..timeutil import TZ, now_utc

router = APIRouter(prefix="/organizer", tags=["organizator"])
ORGANIZER_KEY = os.getenv("ORGANIZER_KEY") or "demo"
SOURCE = "organizator"


def _conn(request: Request):
    conn = db.connect(request.app.state.settings.db_path)
    try:
        yield conn
    finally:
        conn.close()


class OrganizerEventIn(BaseModel):
    organizer: str = Field(min_length=2, max_length=120, examples=["Pub Pod Politechniką"])
    title: str = Field(min_length=3, max_length=200)
    date: Date
    start_time: time | None = None
    end_time: time | None = None
    venue_name: str | None = Field(None, max_length=160)
    address: str | None = Field(None, max_length=200)
    lat: float
    lng: float
    price_pln: float | None = Field(None, ge=0, description="0 = bezpłatne, puste = nie podano")
    indoor: bool | None = None
    description: str | None = Field(None, max_length=600)
    image_url: HttpUrl | None = None
    url: HttpUrl = Field(description="Strona organizatora lub wydarzenia (np. Facebook)")
    visibility: Literal["public", "students", "students_verified"] = "public"


@router.post("/events", response_model=Event, status_code=201)
def add_event(
    body: OrganizerEventIn,
    conn: Annotated[sqlite3.Connection, Depends(_conn)],
    x_organizer_key: Annotated[str | None, Header()] = None,
) -> Event:
    if not x_organizer_key or not secrets.compare_digest(x_organizer_key, ORGANIZER_KEY):
        raise HTTPException(401, "Brak albo zły klucz organizatora")
    district = district_of(body.lat, body.lng)
    if district is None:
        raise HTTPException(400, "Miejsce poza Gdańskiem (zakres projektu: tylko Gdańsk)")
    if body.price_pln is None:
        price = Price(kind="unknown")
    elif body.price_pln == 0:
        price = Price(kind="free", min=0, max=0, raw="bezpłatne (wg organizatora)")
    else:
        price = Price(kind="paid", min=body.price_pln, max=body.price_pln, raw=f"{body.price_pln:g} zł (wg organizatora)")

    start = datetime.combine(body.date, body.start_time, tzinfo=TZ) if body.start_time else None
    end = datetime.combine(body.date, body.end_time, tzinfo=TZ) if body.end_time else None
    ev = Event(
        id=f"{SOURCE}:{secrets.token_hex(5)}",
        title=body.title.strip(),
        start_date=body.date,
        start=start,
        end=end,
        all_day=start is None,
        venue_name=body.venue_name,
        address=body.address,
        organizer=body.organizer,
        geo=Geo(lat=body.lat, lng=body.lng, origin="source"),
        district=district,
        price=price,
        category="inne",
        category_origin="source",
        indoor=Indoor(value=body.indoor, origin="source" if body.indoor is not None else None),
        description_short=body.description,
        image_url=str(body.image_url) if body.image_url else None,
        added_by="organizator",
        visibility=body.visibility,
        sources=[SourceRef(name=SOURCE, display_name=f"{body.organizer} (organizator)",
                           url=str(body.url), fetched_at=now_utc())],
    )
    db.upsert_event(conn, ev, SOURCE, dedup_key(ev), now_utc())
    conn.commit()
    return ev
