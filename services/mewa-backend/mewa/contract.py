"""Kontrakt API serwisu danych (data-service): modele wydarzeń i miejsc.

Kopia `services/data-service/data_service/models/event.py`. Serwis danych zmienia kontrakt
wyłącznie przez DODAWANIE pól opcjonalnych, a nieznane pola są tu ignorowane, więc starsza
kopia nadal działa. Przy nowym polu, którego Mewa potrzebuje, wystarczy skopiować plik ponownie.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field, computed_field

Origin = Literal["source", "derived"]


class Geo(BaseModel):
    lat: float
    lng: float
    origin: Literal["source", "derived", "venue"] = Field(
        description="source = ze źródła, derived = geokodowane z adresu, venue = z tabeli miejsc"
    )


class Price(BaseModel):
    kind: Literal["free", "paid", "unknown"]
    min: float | None = Field(None, description="PLN; None = brak danych")
    max: float | None = None
    raw: str | None = Field(None, description="Oryginalny tekst ze źródła")


class Evidence(BaseModel):
    quote: str = Field(description="Dosłowny cytat ze źródła")
    url: str


ACCESS_FLAGS = (
    "step_free", "elevator", "toilet_accessible", "induction_loop", "sign_language",
    "audio_description", "declared_accessible", "parking_disabled",
)


class Accessibility(BaseModel):
    """`True` = źródło potwierdza, `False` = źródło mówi, że nie ma, `None` = brak danych."""

    step_free: bool | None = None
    elevator: bool | None = None
    toilet_accessible: bool | None = None
    induction_loop: bool | None = None
    sign_language: bool | None = Field(None, description="Tłumaczenie na PJM")
    audio_description: bool | None = None
    declared_accessible: bool | None = Field(
        None, description="Źródło ogólnie deklaruje dostępność dla osób z niepełnosprawnością"
    )
    parking_disabled: bool | None = Field(None, description="Miejsca parkingowe dla osób z niepełnosprawnością")
    origin: Literal["source", "venue"]
    raw: str | None = None
    source_url: str | None = None
    venue_fields: list[str] = Field(
        default_factory=list, description="Pola uzupełnione z tabeli miejsc (deklaracja dostępności budynku)"
    )
    venue_source_url: str | None = None
    evidence: dict[str, Evidence] = Field(default_factory=dict, description="Cytaty ze źródła dla pól")


class Indoor(BaseModel):
    value: bool | None = None
    origin: Literal["source", "venue"] | None = None


class SourceRef(BaseModel):
    name: str
    display_name: str
    url: str
    fetched_at: datetime


class Event(BaseModel):
    id: str = Field(description="{źródło}:{id w źródle}")
    title: str

    start_date: date
    end_date: date | None = None
    start: datetime | None = Field(None, description="None = źródło nie podaje godziny")
    end: datetime | None = None
    all_day: bool = Field(description="True = znamy tylko datę, bez godziny")

    venue_id: str | None = None
    venue_name: str | None = None
    address: str | None = None
    organizer: str | None = None
    geo: Geo | None = None
    district: str | None = None

    price: Price
    category: str
    category_origin: Origin
    category_raw: str | None = None
    audience_raw: str | None = None
    indoor: Indoor = Indoor()
    accessibility: Accessibility | None = None
    description_short: str | None = None
    image_url: str | None = Field(None, description="Obrazek wydarzenia ze strony źródła (miniatura na mapie)")

    added_by: Literal["portal", "organizator"] = Field(
        "portal", description="portal = pobrane ze źródła publicznego; organizator = dodane ręcznie przez organizatora"
    )
    visibility: Literal["public", "students", "students_verified"] = Field(
        "public", description="Kto widzi wydarzenie (wydarzenia organizatorów mogą być ograniczone)"
    )

    sources: list[SourceRef] = Field(min_length=1)

    distance_km: float | None = Field(
        None, description="Tylko w wynikach wyszukiwania z parametrem near"
    )

    @computed_field(  # type: ignore[prop-decorator]
        description="Dostępność w jednym polu: True = potwierdzone wejście bez barier albo deklaracja "
        "dostępności; False = źródło (lub deklaracja miejsca) mówi o barierach; None = brak danych"
    )
    @property
    def accessible(self) -> bool | None:
        a = self.accessibility
        if a is None:
            return None
        if a.step_free or a.declared_accessible:
            return True
        if a.step_free is False or a.declared_accessible is False:
            return False
        return None


class VenueAccessibility(BaseModel):
    step_free: bool | None = None
    elevator: bool | None = None
    toilet_accessible: bool | None = None
    induction_loop: bool | None = None
    sign_language: bool | None = None
    audio_description: bool | None = None
    declared_accessible: bool | None = None
    parking_disabled: bool | None = None
    source_url: str | None = None
    evidence: dict[str, Evidence] = Field(default_factory=dict)
    notes: str | None = None


class Venue(BaseModel):
    id: str
    name: str
    type: str | None = None
    address: str | None = None
    geo: Geo | None = None
    district: str | None = None
    indoor: bool | None = None
    opening_hours: str | None = Field(None, description="Format OSM opening_hours")
    events_category: str | None = Field(
        None, description="Typowa kategoria wydarzeń w tym miejscu (kino → film); tylko gdy program jest jednolity"
    )
    accessibility: VenueAccessibility | None = None
    sources: list[SourceRef] = Field(default_factory=list)
    distance_km: float | None = None


class EventList(BaseModel):
    count: int
    items: list[Event]
