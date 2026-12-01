"""Orkiestracja: adapter → zapis surowych danych → normalizacja → wzbogacenie → deduplikacja → baza.

Błąd jednego rekordu nie przerywa źródła; błąd źródła nie przerywa pozostałych.
"""

from __future__ import annotations

import logging
import sqlite3
import traceback
from dataclasses import asdict, dataclass
from datetime import date

from pydantic import ValidationError

from .. import db
from ..adapters import all_adapters
from ..adapters.base import FetchContext, SourceAdapter
from ..config import Settings
from ..http import HttpClient
from ..models import Geo, RawEvent, RawVenue, SourceRef, Venue
from ..timeutil import now_utc, today_local
from .dedup import dedup_key, merge, same_event
from .enrich import MANUAL_SOURCE, Enricher, load_manual_venues
from .geocode import make_geocoder
from .normalize import normalize_event
from ..geo import mentions_other_city


def in_gdansk(ev) -> bool:
    """Ze współrzędnymi: punkt w granicach dzielnic Gdańska. Bez: adres nie wskazuje innego miasta."""
    if ev.geo is not None:
        return ev.district is not None
    return not mentions_other_city(" ".join(filter(None, [ev.address, ev.venue_name])))

log = logging.getLogger(__name__)


@dataclass
class RunResult:
    source: str
    status: str
    pages: int = 0
    records: int = 0
    merged: int = 0
    skipped: int = 0
    removed: int = 0
    error: str | None = None

    def as_dict(self) -> dict:
        return asdict(self)


def sync_manual_venues(conn: sqlite3.Connection, enricher: Enricher | None = None) -> int:
    now = now_utc()
    venues = load_manual_venues(now)
    for venue, _ in venues:
        if enricher:
            venue = enricher.enrich_venue(venue)
        db.upsert_venue(conn, venue, MANUAL_SOURCE, now)
    conn.commit()
    return len(venues)


def _raw_venue_to_venue(adapter: SourceAdapter, raw: RawVenue, fetched_at) -> Venue:
    return Venue(
        id=f"{adapter.name}:{raw.source_venue_id}",
        name=raw.name,
        type=raw.type,
        address=raw.address,
        geo=Geo(lat=raw.lat, lng=raw.lng, origin="source")
        if raw.lat is not None and raw.lng is not None else None,
        indoor=raw.indoor,
        opening_hours=raw.opening_hours_raw,
        sources=[SourceRef(name=adapter.name, display_name=adapter.display_name,
                           url=raw.url, fetched_at=fetched_at)],
    )


def _store_event(conn: sqlite3.Connection, ev, source: str, seen_at) -> bool:
    """Zapisuje wydarzenie; jeśli to duplikat wydarzenia z innego źródła – scala. Zwraca True przy scaleniu."""
    old = db.get_event(conn, ev.id)
    if old is None:
        dup = next((o for o in db.same_day_events_from_other_sources(conn, ev, source)
                    if same_event(o, ev)), None)
        if dup is not None:
            merged = merge(dup, ev)
            db.upsert_event(conn, merged, db.primary_source(conn, dup.id), dedup_key(merged), seen_at)
            return True
    else:
        # odświeżenie źródła głównego: świeże dane źródła, ale bez gubienia tego,
        # co do rekordu dołożyły inne źródła (ich sources[] i uzupełnione pola)
        others = [s for s in old.sources if s.name != source]
        if others:
            ev = merge(ev, old.model_copy(update={"sources": others}))
    db.upsert_event(conn, ev, source, dedup_key(ev), seen_at)
    return False


def run_source(
    adapter: SourceAdapter,
    conn: sqlite3.Connection,
    settings: Settings,
    *,
    http: HttpClient | None = None,
    enricher: Enricher | None = None,
    today: date | None = None,
) -> RunResult:
    today = today or today_local()
    started = now_utc()
    run_id = db.start_run(conn, adapter.name, started)
    result = RunResult(source=adapter.name, status="running")

    own_http = http is None
    http = http or HttpClient(settings.user_agent, settings.http_min_interval)
    if enricher is None:
        enricher = Enricher(
            load_manual_venues(started),
            make_geocoder(settings.geocoder, conn, settings.user_agent),
        )
    ctx = FetchContext(http=http, today=today, days_ahead=settings.days_ahead)

    try:
        for page in adapter.fetch(ctx):
            result.pages += 1
            db.save_raw_page(conn, adapter.name, run_id, page)
            for item in adapter.parse(page):
                try:
                    if isinstance(item, RawEvent):
                        ev = normalize_event(adapter, item, page.fetched_at, today)
                        if ev is None:
                            result.skipped += 1
                            continue
                        ev = enricher.enrich(ev)
                        if not in_gdansk(ev):
                            result.skipped += 1  # zakres projektu: wyłącznie Gdańsk
                            continue
                        result.merged += _store_event(conn, ev, adapter.name, started)
                    elif isinstance(item, RawVenue):
                        venue = enricher.enrich_venue(
                            _raw_venue_to_venue(adapter, item, page.fetched_at)
                        )
                        db.upsert_venue(conn, venue, adapter.name, started)
                    result.records += 1
                except (ValidationError, ValueError) as exc:
                    result.skipped += 1
                    log.warning("[%s] pominięto rekord z %s: %s", adapter.name, page.url, exc)
            conn.commit()
        if adapter.kind == "events":
            result.removed = db.prune_stale_events(conn, adapter.name, started, today)
        result.status = "ok"
    except Exception as exc:  # noqa: BLE001 – błąd źródła zapisujemy i idziemy dalej
        conn.rollback()
        result.status = "error"
        result.error = f"{type(exc).__name__}: {exc}"
        log.error("[%s] błąd pobierania:\n%s", adapter.name, traceback.format_exc())
    finally:
        db.finish_run(
            conn, run_id, status=result.status, finished_at=now_utc(),
            pages=result.pages, records=result.records, skipped=result.skipped,
            error=result.error,
        )
        if own_http:
            http.close()
    log.info("[%s] %s", adapter.name, result)
    return result


def run_all(
    conn: sqlite3.Connection, settings: Settings, names: list[str] | None = None
) -> list[RunResult]:
    adapters = all_adapters()
    selected = [adapters[n] for n in names] if names else list(adapters.values())
    started = now_utc()
    geocoder = make_geocoder(settings.geocoder, conn, settings.user_agent)
    enricher = Enricher(load_manual_venues(started), geocoder)
    sync_manual_venues(conn, enricher)
    http = HttpClient(settings.user_agent, settings.http_min_interval)
    try:
        return [run_source(a, conn, settings, http=http, enricher=enricher) for a in selected]
    finally:
        http.close()
