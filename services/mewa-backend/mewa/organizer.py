"""Wydarzenia dodawane ręcznie przez organizatorów (osobna funkcja, uzgodniona z jury).

Każde takie wydarzenie:
- ma `added_by="organizator"` i w aplikacji znaczek „dodane przez organizatora”,
- ma link do strony organizatora albo wydarzenia (wymagany: zasada „każde wydarzenie ma źródło”),
- może mieć ograniczoną widoczność (tylko studenci / tylko zweryfikowani studenci).

Na demo dostęp chroni prosty klucz organizatora (`ORGANIZER_KEY`, domyślnie „demo”).

Mewa nie zapisuje wydarzeń sama: dosyła je do serwisu danych (`POST /ingest/events`), który
traktuje organizatora jak kolejne źródło (ten sam pipeline: cena, kategoria, dzielnica, tylko Gdańsk).
"""

from __future__ import annotations

import os
import secrets
from datetime import date as Date, time
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field, HttpUrl

from .contract import Event
from .datasource import DataService, get_data

router = APIRouter(prefix="/organizer", tags=["organizator"])
ORGANIZER_KEY = os.getenv("ORGANIZER_KEY") or "demo"
SOURCE = "organizator"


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


def to_ingest(body: OrganizerEventIn) -> dict:
    """Formularz organizatora → rekord dla serwisu danych. Cena jako tekst „wg organizatora”."""
    if body.price_pln is None:
        price_raw = None
    elif body.price_pln == 0:
        price_raw = "bezpłatne (wg organizatora)"
    else:
        price_raw = f"{body.price_pln:g} zł (wg organizatora)"
    return {
        "source": {"name": SOURCE, "display_name": f"{body.organizer} (organizator)"},
        "url": str(body.url),
        "title": body.title.strip(),
        "start_date": body.date.isoformat(),
        "start_time": body.start_time.isoformat() if body.start_time else None,
        "end_time": body.end_time.isoformat() if body.end_time else None,
        "venue_name": body.venue_name,
        "address": body.address,
        "organizer": body.organizer,
        "lat": body.lat,
        "lng": body.lng,
        "price_raw": price_raw,
        "indoor": body.indoor,
        "description_short": body.description,
        "image_url": str(body.image_url) if body.image_url else None,
        "added_by": "organizator",
        "visibility": body.visibility,
    }


@router.post("/events", response_model=Event, status_code=201)
def add_event(
    body: OrganizerEventIn,
    data: Annotated[DataService, Depends(get_data)],
    x_organizer_key: Annotated[str | None, Header()] = None,
) -> Event:
    if not x_organizer_key or not secrets.compare_digest(x_organizer_key, ORGANIZER_KEY):
        raise HTTPException(401, "Brak albo zły klucz organizatora")
    return data.ingest(to_ingest(body))
