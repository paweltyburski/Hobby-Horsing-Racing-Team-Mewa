"""Wydarzenia dosyłane przez inne serwisy (push), np. dodane przez organizatora w aplikacji Mewa.

To po prostu kolejne źródło: rekord przechodzi przez ten sam pipeline co dane z adapterów
(normalizacja ceny i kategorii, dopasowanie miejsca, geokodowanie, dzielnica, tylko Gdańsk).
Różnice:
- źródło i link podaje nadawca (`source`, `url`), rekord ma `added_by` i `visibility`,
- wydarzenia organizatorów NIE są scalane z innymi (mogą mieć ograniczoną widoczność),
- nie są usuwane przy odświeżaniu adapterów (nie należą do żadnego adaptera).
"""

from __future__ import annotations

import secrets
import sqlite3
from dataclasses import dataclass, field
from typing import Literal

from pydantic import BaseModel, Field

from .. import db
from ..models import Event, RawEvent
from ..timeutil import now_utc, today_local
from .dedup import dedup_key
from .enrich import Enricher
from .normalize import normalize_event
from .run import _store_event, in_gdansk


class IngestSource(BaseModel):
    name: str = Field(pattern=r"^[a-z0-9_-]{2,40}$", examples=["organizator"])
    display_name: str = Field(min_length=2, max_length=160, examples=["Pub Pod Politechniką (organizator)"])


class IngestEvent(RawEvent):
    source: IngestSource
    source_event_id: str | None = None  # type: ignore[assignment]  # brak = nadamy losowe
    added_by: Literal["portal", "organizator"] = "organizator"
    visibility: Literal["public", "students", "students_verified"] = "public"


class IngestError(ValueError):
    pass


@dataclass
class _PushSource:
    """Minimalny „adapter” dla normalize_event (nazwa, nazwa wyświetlana, mapa kategorii)."""

    name: str
    display_name: str
    category_map: dict[str, str] = field(default_factory=dict)


def ingest_event(conn: sqlite3.Connection, body: IngestEvent, enricher: Enricher) -> Event:
    src = _PushSource(body.source.name, body.source.display_name)
    raw = RawEvent(**body.model_dump(exclude={"source", "added_by", "visibility", "source_event_id"}),
                   source_event_id=body.source_event_id or secrets.token_hex(5))
    now = now_utc()
    ev = normalize_event(src, raw, now, today_local())
    if ev is None:
        raise IngestError("Brak daty albo wydarzenie już się skończyło")
    ev = enricher.enrich(ev)
    if not in_gdansk(ev):
        raise IngestError("Miejsce poza Gdańskiem (zakres projektu: tylko Gdańsk)")
    ev.added_by, ev.visibility = body.added_by, body.visibility

    if body.added_by == "organizator":
        db.upsert_event(conn, ev, src.name, dedup_key(ev), now)
    else:
        _store_event(conn, ev, src.name, now)
    conn.commit()
    return db.get_event(conn, ev.id) or ev
