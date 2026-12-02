"""REST API serwisu danych – kontrakt dla innych serwisów (mewa-backend).

Serwis danych nie wie nic o użytkownikach: widoczność wydarzeń (np. „tylko studenci”) wybiera
wołający parametrem `visibility`. Domyślnie zwracamy wyłącznie wydarzenia publiczne.
"""

from __future__ import annotations

import secrets
import sqlite3
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta
from typing import Annotated, Iterator, Literal

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from . import db
from .adapters import all_adapters, get_adapter
from .config import Settings
from .geo import district_of, districts_list, haversine_km
from .models import Event, Venue
from .pipeline.enrich import Enricher, load_manual_venues
from .pipeline.geocode import make_geocoder
from .pipeline.ingest import IngestError, IngestEvent, ingest_event
from .pipeline.normalize import load_categories
from .pipeline.run import RunResult, run_source, sync_manual_venues
from .textutil import fold
from .timeutil import now_utc, today_local

Visibility = Literal["public", "students", "students_verified"]
VisibilityQuery = Annotated[
    list[Visibility],
    Query(description="Które poziomy widoczności zwrócić (o uprawnieniach decyduje wołający serwis)"),
]


class EventList(BaseModel):
    count: int
    items: list[Event]


class VenueList(BaseModel):
    count: int
    items: list[Venue]


class Category(BaseModel):
    id: str
    labels: dict[str, str]


class District(BaseModel):
    name: str
    lat: float
    lng: float


class DistrictHit(BaseModel):
    district: str | None


class SourceStatus(BaseModel):
    name: str
    display_name: str
    homepage: str
    kind: str
    refresh_every_minutes: int
    records: int
    last_run_status: str | None = None
    last_run_started_at: datetime | None = None
    last_run_finished_at: datetime | None = None
    last_run_error: str | None = None
    last_ok_at: datetime | None = None


def get_conn(request: Request) -> Iterator[sqlite3.Connection]:
    conn = db.connect(request.app.state.settings.db_path)
    try:
        yield conn
    finally:
        conn.close()


Conn = Annotated[sqlite3.Connection, Depends(get_conn)]


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        conn = db.connect(settings.db_path)
        sync_manual_venues(conn)
        conn.close()
        scheduler = None
        if settings.scheduler_enabled:
            from .scheduler import Scheduler

            scheduler = Scheduler(settings)
            scheduler.start()
        yield
        if scheduler:
            scheduler.stop()

    app = FastAPI(
        title="Gdańsk na dziś – data-service",
        version="0.1.0",
        description="Wydarzenia i miejsca w Gdańsku z prawdziwych źródeł. "
        "`null` w dowolnym polu = brak danych w źródle.",
        lifespan=lifespan,
    )
    app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"],
                       allow_headers=["*"])

    app.state.settings = settings

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok"}

    @app.get("/events", response_model=EventList, response_model_exclude_none=False)
    def list_events(
        conn: Conn,
        visibility: VisibilityQuery = ["public"],
        date_: Annotated[date | None, Query(alias="date", description="Jeden dzień (domyślnie dziś)")] = None,
        from_: Annotated[date | None, Query(alias="from")] = None,
        to: date | None = None,
        category: Annotated[list[str] | None, Query()] = None,
        source: Annotated[list[str] | None, Query()] = None,
        free: bool | None = None,
        max_price: Annotated[float | None, Query(ge=0)] = None,
        include_unknown_price: bool = False,
        indoor: bool | None = None,
        q: Annotated[str | None, Query(description="Szukaj w tytule, miejscu, organizatorze")] = None,
        lat: float | None = None,
        lng: float | None = None,
        radius_km: Annotated[float | None, Query(gt=0)] = None,
        sort: Literal["start", "distance"] = "start",
        limit: Annotated[int, Query(ge=1, le=500)] = 100,
        offset: Annotated[int, Query(ge=0)] = 0,
    ) -> EventList:
        if (lat is None) != (lng is None):
            raise HTTPException(400, "Podaj oba parametry lat i lng")
        if from_ or to:
            d_from = from_ or to
            d_to = to or from_
        else:
            d_from = d_to = date_ or today_local()
        if d_to < d_from:
            raise HTTPException(400, "'to' jest wcześniej niż 'from'")
        if d_to - d_from > timedelta(days=62):
            raise HTTPException(400, "Zakres dat maksymalnie 62 dni")

        items = list(db.query_events(conn, db.EventQuery(
            date_from=d_from, date_to=d_to, categories=category, sources=source, free=free,
            max_price=max_price, include_unknown_price=include_unknown_price, indoor=indoor,
        )))
        items = [e for e in items if e.visibility in visibility]
        if q:
            needle = fold(q)
            items = [e for e in items if needle in fold(" ".join(filter(None, [
                e.title, e.venue_name, e.address, e.organizer])))]
        if lat is not None:
            for e in items:
                if e.geo:
                    e.distance_km = round(haversine_km(lat, lng, e.geo.lat, e.geo.lng), 2)
            if radius_km is not None:
                items = [e for e in items if e.distance_km is not None
                         and e.distance_km <= radius_km]
            if sort == "distance":
                items.sort(key=lambda e: (e.distance_km is None, e.distance_km or 0))
        return EventList(count=len(items), items=items[offset: offset + limit])

    @app.get("/events/{event_id}", response_model=Event)
    def event_detail(event_id: str, conn: Conn, visibility: VisibilityQuery = ["public"]) -> Event:
        ev = db.get_event(conn, event_id)
        if ev is None or ev.visibility not in visibility:
            raise HTTPException(404, "Nie ma takiego wydarzenia")
        return ev

    @app.get("/venues", response_model=VenueList)
    def list_venues(
        conn: Conn,
        type: Annotated[list[str] | None, Query()] = None,
        indoor: bool | None = None,
        lat: float | None = None,
        lng: float | None = None,
        radius_km: Annotated[float | None, Query(gt=0)] = None,
    ) -> VenueList:
        items = list(db.list_venues(conn, types=type, indoor=indoor))
        if lat is not None and lng is not None:
            for v in items:
                if v.geo:
                    v.distance_km = round(haversine_km(lat, lng, v.geo.lat, v.geo.lng), 2)
            if radius_km is not None:
                items = [v for v in items if v.distance_km is not None
                         and v.distance_km <= radius_km]
            items.sort(key=lambda v: (v.distance_km is None, v.distance_km or 0))
        return VenueList(count=len(items), items=items)

    @app.get("/venues/{venue_id}", response_model=Venue)
    def venue_detail(venue_id: str, conn: Conn) -> Venue:
        v = db.get_venue(conn, venue_id)
        if v is None:
            raise HTTPException(404, "Nie ma takiego miejsca")
        return v

    @app.get("/districts", response_model=list[District])
    def districts() -> list[District]:
        """Dzielnice Gdańska z punktem środkowym (OSM)."""
        return [District(**d) for d in districts_list()]

    @app.get("/districts/locate", response_model=DistrictHit)
    def locate(lat: float, lng: float) -> DistrictHit:
        """Dzielnica dla punktu; `null` = poza Gdańskiem."""
        return DistrictHit(district=district_of(lat, lng))

    @app.post("/ingest/events", response_model=Event, status_code=201)
    def ingest(
        body: IngestEvent,
        conn: Conn,
        x_ingest_key: Annotated[str | None, Header()] = None,
    ) -> Event:
        """Dosłanie wydarzenia przez inny serwis (np. organizator w aplikacji Mewa).
        Rekord przechodzi przez ten sam pipeline co dane z adapterów."""
        if not x_ingest_key or not secrets.compare_digest(x_ingest_key, app.state.settings.ingest_key):
            raise HTTPException(401, "Brak albo zły klucz X-Ingest-Key")
        s = app.state.settings
        enricher = Enricher(load_manual_venues(now_utc()),
                            make_geocoder(s.geocoder, conn, s.user_agent))
        try:
            return ingest_event(conn, body, enricher)
        except IngestError as exc:
            raise HTTPException(400, str(exc)) from exc

    @app.get("/categories", response_model=list[Category])
    def categories() -> list[Category]:
        return [Category(id=c["id"], labels=c["labels"]) for c in load_categories()]

    @app.get("/sources", response_model=list[SourceStatus])
    def sources(conn: Conn) -> list[SourceStatus]:
        out = []
        for name, a in all_adapters().items():
            last, ok = db.last_run(conn, name), db.last_ok_run(conn, name)
            out.append(SourceStatus(
                name=name, display_name=a.display_name, homepage=a.homepage, kind=a.kind,
                refresh_every_minutes=int(a.refresh_every.total_seconds() // 60),
                records=db.count_events(conn, name) if a.kind == "events"
                else db.count_venues(conn, name),
                last_run_status=last["status"] if last else None,
                last_run_started_at=last["started_at"] if last else None,
                last_run_finished_at=last["finished_at"] if last else None,
                last_run_error=last["error"] if last else None,
                last_ok_at=ok["finished_at"] if ok else None,
            ))
        return out

    @app.post("/sources/{name}/refresh")
    def refresh(name: str, conn: Conn) -> dict:
        try:
            adapter = get_adapter(name)
        except KeyError as exc:
            raise HTTPException(404, str(exc)) from exc
        result: RunResult = run_source(adapter, conn, app.state.settings)
        return result.as_dict()

    return app


app = create_app()
