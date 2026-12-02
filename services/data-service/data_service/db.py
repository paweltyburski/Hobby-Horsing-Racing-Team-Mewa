"""SQLite: surowe odpowiedzi, wydarzenia, miejsca, historia uruchomień źródeł, cache geokodowania.

Wydarzenia trzymamy jako JSON (payload = model Event) + kolumny do filtrowania.
"""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Iterator

from .adapters.base import RawPage
from .models import Event, Venue

SCHEMA = """
CREATE TABLE IF NOT EXISTS raw_pages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source TEXT NOT NULL,
    run_id INTEGER,
    url TEXT NOT NULL,
    status INTEGER,
    content_type TEXT,
    fetched_at TEXT NOT NULL,
    body BLOB
);
CREATE INDEX IF NOT EXISTS ix_raw_pages_source ON raw_pages(source, fetched_at);

CREATE TABLE IF NOT EXISTS events (
    id TEXT PRIMARY KEY,
    source TEXT NOT NULL,
    dedup_key TEXT NOT NULL,
    start_date TEXT NOT NULL,
    end_date TEXT,
    start_ts TEXT,
    category TEXT NOT NULL,
    price_kind TEXT NOT NULL,
    price_min REAL,
    indoor INTEGER,
    lat REAL,
    lng REAL,
    payload TEXT NOT NULL,
    first_seen TEXT NOT NULL,
    last_seen TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_events_dates ON events(start_date, end_date);
CREATE INDEX IF NOT EXISTS ix_events_dedup ON events(dedup_key);

CREATE TABLE IF NOT EXISTS venues (
    id TEXT PRIMARY KEY,
    source TEXT NOT NULL,
    type TEXT,
    indoor INTEGER,
    lat REAL,
    lng REAL,
    payload TEXT NOT NULL,
    last_seen TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS source_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source TEXT NOT NULL,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    status TEXT NOT NULL,          -- running | ok | error | interrupted
    pages INTEGER DEFAULT 0,
    records INTEGER DEFAULT 0,
    skipped INTEGER DEFAULT 0,
    error TEXT
);
CREATE INDEX IF NOT EXISTS ix_source_runs_source ON source_runs(source, started_at);

CREATE TABLE IF NOT EXISTS geocode_cache (
    query TEXT PRIMARY KEY,
    lat REAL,
    lng REAL,
    fetched_at TEXT NOT NULL
);
"""


def connect(path: Path | str) -> sqlite3.Connection:
    if str(path) != ":memory:":
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), check_same_thread=False, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    conn.executescript(SCHEMA)
    return conn


# --- raw / runs ------------------------------------------------------------------------


def save_raw_page(conn: sqlite3.Connection, source: str, run_id: int, page: RawPage) -> None:
    conn.execute(
        "INSERT INTO raw_pages(source, run_id, url, status, content_type, fetched_at, body)"
        " VALUES (?,?,?,?,?,?,?)",
        (source, run_id, page.url, page.status, page.content_type,
         page.fetched_at.isoformat(), page.body),
    )


def start_run(conn: sqlite3.Connection, source: str, started_at: datetime) -> int:
    cur = conn.execute(
        "INSERT INTO source_runs(source, started_at, status) VALUES (?,?, 'running')",
        (source, started_at.isoformat()),
    )
    conn.commit()
    return int(cur.lastrowid)


def finish_run(
    conn: sqlite3.Connection, run_id: int, *, status: str, finished_at: datetime,
    pages: int, records: int, skipped: int, error: str | None = None,
) -> None:
    conn.execute(
        "UPDATE source_runs SET status=?, finished_at=?, pages=?, records=?, skipped=?, error=?"
        " WHERE id=?",
        (status, finished_at.isoformat(), pages, records, skipped, error, run_id),
    )
    conn.commit()


def close_abandoned_runs(conn: sqlite3.Connection, now: datetime, older_than: timedelta | None = None) -> list[str]:
    """Pobierania, które zostały w stanie „running” (serwis zatrzymany w trakcie), oznacza jako „interrupted”.

    Bez `older_than`: wszystkie (przy starcie serwisu nic jeszcze nie pobiera).
    Z `older_than`: tylko starsze niż podany czas (zawieszone pobieranie).
    Zwraca nazwy źródeł, których to dotyczyło.
    """
    rows = conn.execute("SELECT id, source, started_at FROM source_runs WHERE status='running'").fetchall()
    stale = [r for r in rows
             if older_than is None or now - datetime.fromisoformat(r["started_at"]) >= older_than]
    for r in stale:
        conn.execute(
            "UPDATE source_runs SET status='interrupted', finished_at=?, error=? WHERE id=?",
            (now.isoformat(), "Pobieranie przerwane (serwis zatrzymany albo zawieszony w trakcie)", r["id"]),
        )
    conn.commit()
    return sorted({r["source"] for r in stale})


def last_run(conn: sqlite3.Connection, source: str) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT * FROM source_runs WHERE source=? ORDER BY id DESC LIMIT 1", (source,)
    ).fetchone()


def last_ok_run(conn: sqlite3.Connection, source: str) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT * FROM source_runs WHERE source=? AND status='ok' ORDER BY id DESC LIMIT 1",
        (source,),
    ).fetchone()


def count_events(conn: sqlite3.Connection, source: str) -> int:
    return conn.execute("SELECT COUNT(*) FROM events WHERE source=?", (source,)).fetchone()[0]


def count_venues(conn: sqlite3.Connection, source: str) -> int:
    return conn.execute("SELECT COUNT(*) FROM venues WHERE source=?", (source,)).fetchone()[0]


# --- events ------------------------------------------------------------------------------


def event_exists(conn: sqlite3.Connection, event_id: str) -> bool:
    return conn.execute("SELECT 1 FROM events WHERE id=?", (event_id,)).fetchone() is not None


def same_day_events_from_other_sources(
    conn: sqlite3.Connection, ev: Event, source: str
) -> list[Event]:
    rows = conn.execute(
        "SELECT payload FROM events WHERE start_date=? AND source<>?",
        (ev.start_date.isoformat(), source),
    )
    return [Event.model_validate_json(r["payload"]) for r in rows]


def upsert_event(
    conn: sqlite3.Connection, ev: Event, source: str, dedup_key: str, seen_at: datetime
) -> str:
    """Wstawia albo aktualizuje wydarzenie. Zwraca 'inserted' | 'updated'.
    Dla scalonych duplikatów `source` to źródło, które pierwsze dodało rekord."""
    seen = seen_at.isoformat()
    exists = event_exists(conn, ev.id)
    conn.execute(
        """
        INSERT INTO events(id, source, dedup_key, start_date, end_date, start_ts, category,
                           price_kind, price_min, indoor, lat, lng, payload, first_seen, last_seen)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        ON CONFLICT(id) DO UPDATE SET
            dedup_key=excluded.dedup_key, start_date=excluded.start_date,
            end_date=excluded.end_date, start_ts=excluded.start_ts, category=excluded.category,
            price_kind=excluded.price_kind, price_min=excluded.price_min,
            indoor=excluded.indoor, lat=excluded.lat, lng=excluded.lng,
            payload=excluded.payload, last_seen=excluded.last_seen
        """,
        (
            ev.id, source, dedup_key, ev.start_date.isoformat(),
            ev.end_date.isoformat() if ev.end_date else None,
            ev.start.isoformat() if ev.start else None,
            ev.category, ev.price.kind, ev.price.min,
            None if ev.indoor.value is None else int(ev.indoor.value),
            ev.geo.lat if ev.geo else None, ev.geo.lng if ev.geo else None,
            ev.model_dump_json(), seen, seen,
        ),
    )
    return "updated" if exists else "inserted"


def primary_source(conn: sqlite3.Connection, event_id: str) -> str:
    return conn.execute("SELECT source FROM events WHERE id=?", (event_id,)).fetchone()["source"]


def prune_stale_events(
    conn: sqlite3.Connection, source: str, run_started: datetime, today: date
) -> int:
    """Usuwa przyszłe wydarzenia źródła, których nie było w ostatnim udanym pobraniu
    (odwołane/usunięte), oraz wszystkie wydarzenia, które już się skończyły."""
    cur = conn.execute(
        "DELETE FROM events WHERE source=? AND last_seen < ?"
        " AND COALESCE(end_date, start_date) >= ?",
        (source, run_started.isoformat(), today.isoformat()),
    )
    removed = cur.rowcount
    cur = conn.execute(
        "DELETE FROM events WHERE COALESCE(end_date, start_date) < ?", (today.isoformat(),)
    )
    return removed + cur.rowcount


@dataclass
class EventQuery:
    date_from: date
    date_to: date
    categories: list[str] | None = None
    free: bool | None = None
    max_price: float | None = None
    include_unknown_price: bool = False
    indoor: bool | None = None
    sources: list[str] | None = None


def query_events(conn: sqlite3.Connection, q: EventQuery) -> Iterator[Event]:
    sql = [
        "SELECT payload FROM events WHERE start_date <= ? AND COALESCE(end_date, start_date) >= ?"
    ]
    args: list[Any] = [q.date_to.isoformat(), q.date_from.isoformat()]
    if q.categories:
        sql.append(f"AND category IN ({','.join('?' * len(q.categories))})")
        args += q.categories
    if q.sources:
        sql.append(f"AND source IN ({','.join('?' * len(q.sources))})")
        args += q.sources
    if q.free is True:
        sql.append("AND price_kind = 'free'")
    elif q.free is False:
        sql.append("AND price_kind <> 'free'")
    if q.max_price is not None:
        cond = "(price_kind = 'free' OR (price_min IS NOT NULL AND price_min <= ?))"
        if q.include_unknown_price:
            cond = f"({cond} OR price_kind = 'unknown')"
        sql.append(f"AND {cond}")
        args.append(q.max_price)
    if q.indoor is not None:
        sql.append("AND indoor = ?")
        args.append(int(q.indoor))
    sql.append("ORDER BY start_date, COALESCE(start_ts, start_date), id")
    for row in conn.execute(" ".join(sql), args):
        yield Event.model_validate_json(row["payload"])


def get_event(conn: sqlite3.Connection, event_id: str) -> Event | None:
    row = conn.execute("SELECT payload FROM events WHERE id=?", (event_id,)).fetchone()
    return Event.model_validate_json(row["payload"]) if row else None


# --- venues ------------------------------------------------------------------------------


def upsert_venue(conn: sqlite3.Connection, v: Venue, source: str, seen_at: datetime) -> None:
    conn.execute(
        """
        INSERT INTO venues(id, source, type, indoor, lat, lng, payload, last_seen)
        VALUES (?,?,?,?,?,?,?,?)
        ON CONFLICT(id) DO UPDATE SET source=excluded.source, type=excluded.type,
            indoor=excluded.indoor, lat=excluded.lat, lng=excluded.lng,
            payload=excluded.payload, last_seen=excluded.last_seen
        """,
        (
            v.id, source, v.type, None if v.indoor is None else int(v.indoor),
            v.geo.lat if v.geo else None, v.geo.lng if v.geo else None,
            v.model_dump_json(), seen_at.isoformat(),
        ),
    )


def list_venues(
    conn: sqlite3.Connection, types: list[str] | None = None, indoor: bool | None = None
) -> Iterator[Venue]:
    sql, args = ["SELECT payload FROM venues WHERE 1=1"], []
    if types:
        sql.append(f"AND type IN ({','.join('?' * len(types))})")
        args += types
    if indoor is not None:
        sql.append("AND indoor = ?")
        args.append(int(indoor))
    sql.append("ORDER BY id")
    for row in conn.execute(" ".join(sql), args):
        yield Venue.model_validate_json(row["payload"])


def get_venue(conn: sqlite3.Connection, venue_id: str) -> Venue | None:
    row = conn.execute("SELECT payload FROM venues WHERE id=?", (venue_id,)).fetchone()
    return Venue.model_validate_json(row["payload"]) if row else None


# --- geocode cache -------------------------------------------------------------------------


def geocode_cache_get(conn: sqlite3.Connection, query: str) -> sqlite3.Row | None:
    return conn.execute("SELECT * FROM geocode_cache WHERE query=?", (query,)).fetchone()


def geocode_cache_put(
    conn: sqlite3.Connection, query: str, lat: float | None, lng: float | None, at: datetime
) -> None:
    conn.execute(
        "INSERT OR REPLACE INTO geocode_cache(query, lat, lng, fetched_at) VALUES (?,?,?,?)",
        (query, lat, lng, at.isoformat()),
    )


def dumps(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, default=str)
