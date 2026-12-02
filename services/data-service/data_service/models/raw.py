"""To, co zwraca adapter: pola dokładnie takie, jak w źródle.

Zasada: jeśli źródło czegoś nie podaje, pole zostaje None. Adapter nigdy nie zgaduje.
Normalizacją (ceny, kategorie, strefy czasowe) zajmuje się wspólny pipeline.
"""

from __future__ import annotations

from datetime import date, time

from pydantic import BaseModel, ConfigDict, field_validator


class _Raw(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    @field_validator("*", mode="before")
    @classmethod
    def _empty_str_to_none(cls, v):
        if isinstance(v, str) and not v.strip():
            return None
        return v

    @field_validator("url", check_fields=False)
    @classmethod
    def _absolute_url(cls, v: str) -> str:
        if not v.startswith(("http://", "https://")):
            raise ValueError("url musi być absolutnym adresem http(s)")
        return v


class RawEvent(_Raw):
    source_event_id: str
    url: str  # link do strony wydarzenia w źródle (wymagany)
    title: str

    start_date: date | None = None
    start_time: time | None = None  # None = źródło nie podaje godziny
    end_date: date | None = None
    end_time: time | None = None

    address: str | None = None
    venue_name: str | None = None
    organizer: str | None = None
    lat: float | None = None
    lng: float | None = None

    price_raw: str | None = None  # oryginalny tekst, np. "Wstęp wolny"
    category_raw: str | None = None
    audience_raw: str | None = None
    accessibility_raw: str | None = None
    indoor: bool | None = None  # tylko gdy źródło mówi to wprost
    description_short: str | None = None
    image_url: str | None = None  # obrazek wydarzenia ze strony źródła


class RawVenue(_Raw):
    source_venue_id: str
    url: str
    name: str
    type: str | None = None
    address: str | None = None
    lat: float | None = None
    lng: float | None = None
    opening_hours_raw: str | None = None
    accessibility_raw: str | None = None
    indoor: bool | None = None
