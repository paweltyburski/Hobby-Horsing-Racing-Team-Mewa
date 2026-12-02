"""Politechnika Gdańska: pełny przebieg fetch → parse na zapisanych stronach (bez sieci)."""

from __future__ import annotations

from datetime import date, time, timedelta

import httpx
import pytest

from data_service import db
from data_service.adapters.base import FetchContext
from data_service.adapters.pg import PgAdapter, has_next_page, parse_detail, parse_list
from data_service.http import HttpClient
from data_service.pipeline.run import run_source
from tests.conftest import FIXTURES, TODAY

D = FIXTURES / "pg"
FAILING: set[str] = set()


def handler(request: httpx.Request) -> httpx.Response:
    path = request.url.path
    if path == "/wydarzenia":
        assert request.url.params["field_start_date_value"] == "01.11.2026"  # 30 dni wstecz
        page = request.url.params.get("page", "0")
        return httpx.Response(200, content=(D / f"list-page{page}.html").read_bytes())
    event_id = path.removeprefix("/wydarzenia/").split("-")[0]
    f = D / f"detail-{event_id}.html"
    if event_id in FAILING or not f.exists():
        return httpx.Response(404)
    return httpx.Response(200, content=f.read_bytes())


def read(name: str) -> str:
    return (D / name).read_text(encoding="utf-8")


def raw_events(days_ahead: int = 14) -> dict[str, object]:
    http = HttpClient("test", 0, transport=httpx.MockTransport(handler))
    adapter = PgAdapter()
    ctx = FetchContext(http, TODAY, days_ahead)
    return {ev.source_event_id: ev for page in adapter.fetch(ctx) for ev in adapter.parse(page)}


def test_parse_list_and_pagination():
    cards = parse_list(read("list-page0.html"))
    assert len(cards) == 10
    assert has_next_page(read("list-page0.html"), 0)
    assert not has_next_page(read("list-page1.html"), 1)
    conf = next(c for c in cards if c.event_id == "4674")
    assert (conf.start_date, conf.end_date, conf.time_text) == (date(2026, 12, 3), date(2026, 12, 4), "09.00 - 18.00")
    assert conf.url.startswith("https://pg.edu.pl/wydarzenia/4674-")


def test_parse_detail():
    d = parse_detail(read("detail-4674.html"))
    assert (d.start_date, d.end_date) == (date(2026, 12, 3), date(2026, 12, 4))
    assert d.title.startswith("Kreowanie wizji rozwoju miasta")
    assert d.lead.startswith("Na konferencję zapraszają")


def test_fetch_only_window_and_fields():
    events = raw_events()
    # 4676 (16.12) poza oknem 14 dni, listopadowe – zakończone
    assert set(events) == {"4674", "4675", "4713", "4731", "4735", "4736"}

    conf = events["4674"]
    assert (conf.start_date, conf.end_date) == (date(2026, 12, 3), date(2026, 12, 4))
    assert (conf.start_time, conf.end_time) == (time(9), time(18))
    assert conf.price_raw.startswith("Udział w wydarzeniu jest bezpłatny")
    # miejsce tylko w prozie, bez etykiety → brak danych (nie domyślny adres PG z JSON-LD)
    assert conf.venue_name is None and conf.address is None

    smart = events["4735"]
    assert smart.venue_name == "Gmach Główny PG, sala 205"
    assert smart.organizer == "PG Biznes Hub"
    assert smart.price_raw is None  # źródło nic nie mówi o cenie
    assert (smart.start_time, smart.end_time) == (time(17), time(19))
    assert smart.image_url.startswith("https://cdn.files.pg.edu.pl/")

    assert events["4675"].image_url is None
    assert all(e.indoor is None and e.accessibility_raw is None for e in events.values())


def test_longer_window_includes_later_event():
    assert "4676" in raw_events(days_ahead=30)


def test_failed_detail_falls_back_to_list(monkeypatch):
    monkeypatch.setattr("tests.adapters.test_pg.FAILING", {"4713"})
    ev = raw_events()["4713"]
    assert ev.title.startswith("Od wizji do działania")
    assert (ev.start_date, ev.start_time, ev.end_time) == (date(2026, 12, 3), time(16), time(19))
    assert ev.venue_name is None


def test_run_source_stores_events(settings):
    conn = db.connect(settings.db_path)
    http = HttpClient("test", 0, transport=httpx.MockTransport(handler))
    result = run_source(PgAdapter(), conn, settings, http=http, today=TODAY)
    events = {e.title: e for e in db.query_events(conn, db.EventQuery(TODAY, TODAY + timedelta(days=13)))}
    conn.close()
    assert result.status == "ok" and result.records == 6
    kongres = events["Kongres Energia z Polski – Local First"]
    assert kongres.price.kind == "free"
    assert kongres.sources[0].url.startswith("https://pg.edu.pl/wydarzenia/4675-")
