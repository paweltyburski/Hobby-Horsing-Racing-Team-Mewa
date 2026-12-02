from __future__ import annotations

from datetime import date, time, timedelta

import httpx
import pytest

from data_service import db
from data_service.adapters.ikm import IkmAdapter, build_event, parse_daterow, parse_detail, parse_list
from data_service.http import HttpClient
from data_service.pipeline.run import run_source
from tests.conftest import FIXTURES, TODAY

D = FIXTURES / "ikm"
LAST = TODAY + timedelta(days=13)
# pozostałe strony wydarzeń → 404 (ścieżka awaryjna: rekord z samej listy)
DETAILS = {
    "podsumowanie-programu-oddolna-kultura-2026-prezentacja-projektow-z-dyskusja":
        "detail-podsumowanie-oddolna-kultura.html",
    "wielka-mistyfikacja-literackie-swiaty-jerzego-limona-premiera-powiesci-wieloryb-wypisy-zrodlowe":
        "detail-wielka-mistyfikacja.html",
    "43089": "detail-43089.html",
}


def read(name: str) -> str:
    return (D / name).read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def rows():
    return {r.slug: r for r in parse_list(read("kalendarium.html"))}


def handler(request: httpx.Request) -> httpx.Response:
    path = request.url.path.strip("/")
    if path == "kalendarium":
        return httpx.Response(200, content=(D / "kalendarium.html").read_bytes())
    slug = path.rsplit("/", 1)[-1]
    if slug in DETAILS:
        return httpx.Response(200, content=(D / DETAILS[slug]).read_bytes())
    return httpx.Response(404)


@pytest.fixture
def stored(settings):
    conn = db.connect(settings.db_path)
    http = HttpClient("test", 0, transport=httpx.MockTransport(handler))
    result = run_source(IkmAdapter(), conn, settings, http=http, today=TODAY)
    events = {e.title: e for e in db.query_events(conn, db.EventQuery(TODAY, LAST))}
    conn.close()
    return result, events


# --- lista ----------------------------------------------------------------------------------


def test_list_rows(rows):
    assert len(rows) == 16
    assert all(r.url.startswith("https://ikm.gda.pl/wydarzenie/") for r in rows.values())
    r = rows["43089"]
    assert r.title == "KINO IKM x GFF: Pokaz filmu „Ryjówka przeznaczenia” i spotkanie z twórcami"
    assert (r.start, r.end, r.start_time) == (date(2026, 12, 5), None, time(11))
    assert r.place_lines == ["Instytut Kultury Miejskiej, Targ Rakowy, Gdańsk, Polska"]
    assert r.info_lines == ["Bilety: 15 zł", "sprzedaż zostanie uruchomiona 24 listopada"]


def test_year_from_month_header_and_ranges(rows):
    assert rows["czeresnie-wsrod-zwierzat-koncert-premierowy"].start == date(2027, 1, 24)
    forum = rows["iii-forum-narodowego-obserwatorium-kultury"]
    assert (forum.start, forum.end, forum.start_time) == (date(2027, 4, 22), date(2027, 4, 23), None)
    nabor = rows["nabor-na-wystapienia-podczas-iii-forum-narodowego-obserwatorium-kultury"]
    assert (nabor.start, nabor.end) == (date(2026, 11, 2), date(2026, 12, 21))
    assert nabor.online


def test_parse_daterow():
    assert parse_daterow("1.12 ● WT.", 2026, 12) == (date(2026, 12, 1), None)
    assert parse_daterow("28.12-3.01", 2027, 1) == (date(2026, 12, 28), date(2027, 1, 3))
    assert parse_daterow("brak", 2026, 12) is None


def test_link_labels_dropped_from_ticket_text(rows):
    assert rows["spektakl-fotoalbum"].info_lines == ["Bilety: 30 zł do kupienia"]
    assert rows["wyklad-otwarty-dr-hab-jacek-friedrich-cykl-spotkan-remodernizacje"].info_lines == [
        "Obowiązują bezpłatne zapisy"]


# --- strona wydarzenia ----------------------------------------------------------------------


def test_detail_fields():
    d = parse_detail(read("detail-podsumowanie-oddolna-kultura.html"))
    assert d.accessibility == "wydarzenie tłumaczone na Polski Język Migowy"
    assert d.tickets == "wstęp wolny"
    assert d.description.startswith("Co sprawia, że mieszkańcy nawiązują relacje")
    assert d.organizer is None and d.audience is None

    d = parse_detail(read("detail-43089.html"))
    assert d.audience == "Kategoria wiekowa: 6+"
    assert d.accessibility is None

    d = parse_detail(read("detail-wielka-mistyfikacja.html"))
    assert d.organizer == "Fundacja Terytoria Książki"


def test_list_only_record_has_no_invented_fields(rows):
    ev = build_event(rows["mikolajki-w-kinie-ikm"], None)
    assert ev.price_raw == "Bilety: 15 zł"
    assert ev.venue_name == "Instytut Kultury Miejskiej"
    assert ev.accessibility_raw is None and ev.description_short is None
    assert ev.category_raw is None and ev.indoor is None and ev.image_url is None
    # PJM w kolumnie biletów to udogodnienie, nie cena
    ev = build_event(rows["podsumowanie-programu-oddolna-kultura-2026-prezentacja-projektow-z-dyskusja"], None)
    assert ev.price_raw == "wstęp wolny"
    assert ev.accessibility_raw == "wydarzenie tłumaczone na PJM"
    assert build_event(rows["iii-forum-narodowego-obserwatorium-kultury"], None).address is None


# --- pełny przebieg -------------------------------------------------------------------------


def test_fetch_parse_store(stored):
    result, events = stored
    assert result.status == "ok"
    assert result.pages == 1 + 11  # lista + 11 stron wydarzeń z okna 1–14.12 (bez naboru online)
    assert len(events) == 11
    assert not any(t.startswith("Nabór") for t in events)

    ev = events["Podsumowanie Programu Oddolna Kultura 2026 – prezentacja projektów z dyskusją"]
    assert ev.start_date == date(2026, 12, 8) and ev.start.time() == time(18)
    assert ev.price.kind == "free"
    assert ev.sources[0].url.startswith("https://ikm.gda.pl/wydarzenie/podsumowanie-programu")
    ryjowka = next(e for t, e in events.items() if "Ryjówka" in t)
    assert ryjowka.audience_raw == "Kategoria wiekowa: 6+"
    assert "16" not in {str(e.start_date.day) for e in events.values()}  # 16.12 poza oknem


def test_ticket_fallback_to_detail(rows):
    # lista nie podaje biletów → „Bilety:" ze strony wydarzenia
    row = rows["wielka-mistyfikacja-literackie-swiaty-jerzego-limona-premiera-powiesci-wieloryb-wypisy-zrodlowe"]
    ev = build_event(row, parse_detail(read("detail-wielka-mistyfikacja.html")))
    assert ev.price_raw == "wstęp wolny"
    assert ev.organizer == "Fundacja Terytoria Książki"
