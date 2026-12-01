"""gdansk.pl – Wydarzenia: parsery i pełny przebieg fetch → parse na zapisanych stronach (bez sieci)."""

from __future__ import annotations

from datetime import date, time, timedelta

import httpx
import pytest

from data_service import db
from data_service.adapters.gdanskpl import (
    GdanskPlAdapter, build_events, card_span, parse_cards, parse_dates, parse_detail,
)
from data_service.http import HttpClient
from data_service.pipeline.run import run_source
from tests.conftest import FIXTURES, TODAY

D = FIXTURES / "gdanskpl"
UNTIL = TODAY + timedelta(days=14)


def read(name: str) -> str:
    return (D / name).read_text(encoding="utf-8")


def handler(request: httpx.Request) -> httpx.Response:
    path = request.url.path
    if path == "/wydarzenia":
        return httpx.Response(200, content=(D / "list.html").read_bytes())
    if path == "/wydarzenia/koncerty":
        return httpx.Response(200, content=(D / "list-koncerty.html").read_bytes())
    if ",w," in path:
        fixture = D / f"detail-{path.rsplit(',', 1)[-1]}.html"
        if fixture.exists():
            return httpx.Response(200, content=fixture.read_bytes())
    return httpx.Response(404)  # pozostałe kategorie i szczegóły – ścieżka awaryjna


@pytest.fixture
def stored(settings):
    conn = db.connect(settings.db_path)
    http = HttpClient("test", 0, transport=httpx.MockTransport(handler))
    result = run_source(GdanskPlAdapter(), conn, settings, http=http, today=TODAY)
    events = list(db.query_events(conn, db.EventQuery(TODAY, UNTIL)))
    conn.close()
    return result, events


# --- listy ----------------------------------------------------------------------------------


def test_parse_cards_dedups_sections():
    cards = {c.event_id: c for c in parse_cards(read("list.html"))}
    assert len(cards) == 61
    euro = cards["43919"]
    assert euro.url == "https://www.gdansk.pl/wydarzenia/35-Euroshorts-2026,w,43919"
    assert card_span(euro.date_text, TODAY) == (date(2026, 11, 30), date(2026, 12, 6))
    # karta bez roku z marca → następny rok (tylko do filtrowania okna)
    bonobo = {c.event_id: c for c in parse_cards(read("list-koncerty.html"))}["43766"]
    assert card_span(bonobo.date_text, TODAY) == (date(2027, 3, 13), date(2027, 3, 13))


# --- szczegóły ------------------------------------------------------------------------------


def test_parse_detail_fields():
    d = parse_detail(read("detail-43990.html"))
    assert d.title == "Choinkowe zawieszki"
    assert (d.category, d.category_slug) == ("Warsztaty", "warsztaty")
    assert d.fields == {
        "Data": "16 grudnia 2026 r.",
        "Godzina": "17:00",
        "Miejsce": "GAK. Scena Muzyczna, ul. Nowiny 2B, Gdańsk",
        "Wstęp": "wolny",
        "Organizator": "Gdański Archipelag Kultury",
    }
    assert (d.lat, d.lng) == (54.3217194, 18.6277218)
    assert d.description.startswith("Zapraszamy na świąteczne warsztaty")
    assert d.image.startswith("https://image.cloudgdansk.pl/")


def test_parse_dates():
    assert parse_dates("5 i 12 grudnia 2026 r.") == [(date(2026, 12, 5), None), (date(2026, 12, 12), None)]
    assert parse_dates("28 listopada - 5 grudnia 2026 r.") == [(date(2026, 11, 28), date(2026, 12, 5))]
    assert parse_dates("16 grudnia 2026 r.") == [(date(2026, 12, 16), None)]
    # szczegóły podają tylko początek, karta zakres → koniec z karty
    assert parse_dates("30 listopada 2026 r.", "30 listopada - 6 grudnia") == [
        (date(2026, 11, 30), date(2026, 12, 6))]
    assert parse_dates("bez daty") == []


def test_placeholder_midnight_time_is_unknown():
    d = parse_detail(read("detail-43766.html"))
    assert d.fields["Godzina"] == "00:11"
    [ev] = build_events("43766", "https://www.gdansk.pl/x,w,43766", d, date(2027, 3, 1), date(2027, 3, 31))
    assert ev.start_time is None
    assert ev.venue_name == "Hala Olivia" and ev.address is None  # brak adresu w źródle


def test_missing_fields_stay_none():
    d = parse_detail(read("detail-43919.html"))
    # bez zakresu z karty: jedyny dzień (30.11) jest przed oknem
    assert build_events("43919", "https://www.gdansk.pl/x,w,43919", d, TODAY, UNTIL) == []
    [ev] = build_events("43919", "https://www.gdansk.pl/x,w,43919", d, TODAY, UNTIL,
                        "30 listopada - 6 grudnia")
    assert ev.start_time is None and ev.price_raw is None and ev.venue_name is None
    assert ev.lat is None and ev.accessibility_raw is None and ev.indoor is None
    assert ev.organizer == "Fundacja Młodego Kina"


# --- pełny przebieg -------------------------------------------------------------------------


def test_run_emits_only_window_events_from_details(stored):
    result, events = stored
    assert result.status == "ok"
    by_id = {}
    for e in events:
        by_id.setdefault(e.id.split(":")[1].split("@")[0], []).append(e)
    # 43990 (16.12) jest poza oknem 1–14.12; reszta szczegółów spoza fixtures → 404 i pominięte
    assert set(by_id) == {"43919", "43897", "43979", "43999"}
    assert result.records == 6


def test_single_event_with_time_place_and_coords(stored):
    _, events = stored
    ev = next(e for e in events if e.id == "gdanskpl:43897")
    assert ev.title == "Remont Pomp + Grzesław Nawrocki"
    assert ev.start_date == date(2026, 12, 3) and ev.start.time() == time(19)
    assert ev.venue_name == "Hevelianum" and ev.organizer == "Remont Pomp"
    assert ev.geo.origin == "source" and ev.geo.lat == pytest.approx(54.3565426)
    assert ev.category == "muzyka"
    assert ev.price.kind == "unknown"  # „Wstęp" nie podany
    assert ev.sources[0].url == "https://www.gdansk.pl/wydarzenia/Remont-Pomp-Grzeslaw-Nawrocki,w,43897"


def test_day_list_becomes_separate_events(stored):
    _, events = stored
    mikolaj = sorted((e for e in events if e.id.startswith("gdanskpl:43979@")), key=lambda e: e.start_date)
    assert [e.start_date for e in mikolaj] == [date(2026, 12, 5), date(2026, 12, 6)]
    assert all(e.start.time() == time(12) and e.end.time() == time(20) for e in mikolaj)
    assert all(e.price.kind == "free" and e.price.raw == "Wstęp: wolny" for e in mikolaj)
    assert mikolaj[0].address == "Hala Targowa, Plac Dominikański 1, Gdańsk"


def test_multi_day_range_from_card(stored):
    _, events = stored
    euro = next(e for e in events if e.id == "gdanskpl:43919")
    assert (euro.start_date, euro.end_date) == (date(2026, 11, 30), date(2026, 12, 6))
    assert euro.start is None or euro.all_day
