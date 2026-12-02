"""Jestem z Gdańska: pełny przebieg fetch → parse na zapisanych stronach (bez sieci)."""

from __future__ import annotations

from datetime import date, time
from urllib.parse import parse_qs

import httpx
import pytest

from data_service import db
from data_service.adapters.jestemzgdanska import JestemZGdanskaAdapter, parse_cards, parse_detail
from data_service.http import HttpClient
from data_service.pipeline.run import run_source
from tests.conftest import FIXTURES, TODAY

D = FIXTURES / "jestemzgdanska"
DETAILS = {"167922886", "157715454"}  # pozostałe szczegóły → 404 (test ścieżki awaryjnej)
LIST_DAYS = {"2026-12-01"}


def handler(request: httpx.Request) -> httpx.Response:
    if request.method == "POST":
        form = {k: v[0] for k, v in parse_qs(request.content.decode()).items()}
        flag = next((k for k in form if k.startswith("iTylko")), None)
        if flag:
            path = D / f"flag-{flag}.html"
            return httpx.Response(200, content=path.read_bytes() if path.exists() else b"")
        if form["iDataOd"] in LIST_DAYS:
            return httpx.Response(200, content=(D / "day-2026-12-01.html").read_bytes())
        return httpx.Response(200, content=b"")
    event_id = request.url.path.rsplit("-", 1)[-1]
    if event_id in DETAILS:
        return httpx.Response(200, content=(D / f"detail-{event_id}.html").read_bytes())
    return httpx.Response(404)


@pytest.fixture
def stored(settings):
    conn = db.connect(settings.db_path)
    http = HttpClient("test", 0, transport=httpx.MockTransport(handler))
    result = run_source(JestemZGdanskaAdapter(), conn, settings, http=http, today=TODAY)
    events = {e.title: e for e in db.query_events(conn, db.EventQuery(TODAY, TODAY))}
    conn.close()
    return result, events


def test_parse_cards_reads_aria_label():
    cards = parse_cards((D / "day-2026-12-01.html").read_text(encoding="utf-8"))
    assert len(cards) == 23
    jucho = next(c for c in cards if c.title == "Jucho")
    assert (jucho.day, jucho.start_time, jucho.where) == (date(2026, 12, 1), time(19), "Stary Maneż")
    assert jucho.url == "https://jestemzgdanska.pl/pl/wydarzenia/jucho-157715454"
    # „Kiedy? 2026-12-01 00:00" = godzina nieznana
    kurs = next(c for c in cards if c.title.startswith("Kurs zarządzania stresem"))
    assert kurs.start_time is None


def test_parse_detail():
    d = parse_detail((D / "detail-157715454.html").read_text(encoding="utf-8"))
    assert d.entry == "Wstęp Płatny"
    assert (d.lat, d.lng) == (54.38036325, 18.58889401)
    s = parse_detail((D / "detail-167922886.html").read_text(encoding="utf-8"))
    assert s.times == [(time(12), time(14))]
    assert s.lat is None  # brak markera → brak współrzędnych (nie domyślny środek mapy)
    assert "Dedykowane dla dorosłych" in s.features


def test_run_stores_all_events_of_the_day(stored):
    result, events = stored
    assert result.status == "ok"
    assert len(events) == 23


def test_detail_adds_end_time_coords_and_price(stored):
    _, events = stored
    jucho = events["Jucho"]
    assert jucho.geo.origin == "source" and jucho.geo.lat == pytest.approx(54.38036)
    assert jucho.price.kind == "paid" and jucho.price.min is None  # płatne, kwoty brak

    seniorzy = next(e for t, e in events.items() if t.startswith("Seniorki i seniorzy"))
    assert seniorzy.end.hour == 14
    assert seniorzy.price.kind == "free"
    assert "Dedykowane dla dorosłych" in seniorzy.audience_raw


def test_flags_become_source_facts(stored):
    _, events = stored
    hala = next(e for t, e in events.items() if t.startswith("Święta w Hali Targowej"))
    assert hala.indoor.value is True and hala.indoor.origin == "source"
    assert hala.accessibility.declared_accessible is True
    assert hala.price.kind == "free"

    modele = next(e for t, e in events.items() if t.startswith("Modele wspólnoty"))
    assert "dla dzieci" in modele.audience_raw


def test_missing_flag_is_not_false(stored):
    _, events = stored
    jucho = events["Jucho"]
    # nie ma flagi „pod dachem” w źródle ≠ na zewnątrz; „pod dachem” daje tu dopiero tabela miejsc (Stary Maneż)
    assert jucho.indoor.value is not False and jucho.indoor.origin != "source"
    assert jucho.accessibility is None  # Stary Maneż nie ma deklaracji dostępności


def test_failed_detail_still_emits_card(stored):
    _, events = stored
    pge = next(e for t, e in events.items() if t.startswith("PGE Wybrzeże"))
    assert pge.start.hour == 18 and pge.start.minute == 45
    assert pge.geo is None  # geokoder wyłączony w testach, szczegóły 404


def test_multi_day_listing_becomes_one_ranged_event(settings, monkeypatch):
    # ta sama lista pokazana także 2.12 → karty z datą 1.12 trwają do 2.12
    monkeypatch.setattr("tests.adapters.test_jestemzgdanska.LIST_DAYS", {"2026-12-01", "2026-12-02"})
    conn = db.connect(settings.db_path)
    http = HttpClient("test", 0, transport=httpx.MockTransport(handler))
    result = run_source(JestemZGdanskaAdapter(), conn, settings, http=http, today=TODAY)
    events = list(db.query_events(conn, db.EventQuery(TODAY, date(2026, 12, 2))))
    conn.close()
    assert result.records == 23
    assert len(events) == 23
    assert all(e.end_date == date(2026, 12, 2) for e in events)
