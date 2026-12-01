"""gr3miasto.pl: pełny przebieg fetch → parse na zapisanych stronach (bez sieci)."""

from __future__ import annotations

from datetime import date, time

import httpx
import pytest

from data_service import db
from data_service.adapters.base import RawPage
from data_service.adapters.gr3miasto import (
    Gr3miastoAdapter,
    parse_sitemap,
    parse_trip,
    select_trips,
)
from data_service.http import HttpClient
from data_service.pipeline.run import run_source
from data_service.timeutil import now_utc
from tests.conftest import FIXTURES, TODAY

D = FIXTURES / "gr3miasto"
BASE = "https://gr3miasto.pl/trips/"
MIKOLAJKOWA = "7_turystyczna_wycieczka_piesza_mikolajkowad8646d"
LATARKOWA = "19_turystyczna_wycieczka_latarkowacb7884"
BYDGOSZCZ = "zwiedzamy_bydgoszcz_podczas_jarmarku_swiatecznego606180"
BOROWO = "wedrowka_przez_wiecznie_zielone_borya754a5"
SPACER = "jesienny_spacer_edukacyjny_pt_2_pory_roku_nad_potokiem_oliwskim468e8e"
SLEZA = "masyw_slezy_na_weekend4c847b"
SARBSKA = "trekking_przez_dzikie_wydmy_mierzei_sarbskieje1374c"


def _html(slug: str) -> str:
    return (D / f"{slug}.html").read_text(encoding="utf-8")


requested: list[str] = []


def handler(request: httpx.Request) -> httpx.Response:
    path = request.url.path
    requested.append(path)
    if path == "/sitemap.xml":
        return httpx.Response(200, content=(D / "sitemap.xml").read_bytes())
    assert not path.startswith("/funcs"), "/funcs jest zablokowane w robots.txt"
    slug = path.removeprefix("/trips/")
    f = D / f"{slug}.html"
    return httpx.Response(200, content=f.read_bytes()) if f.exists() else httpx.Response(404)


@pytest.fixture
def stored(settings):
    requested.clear()
    conn = db.connect(settings.db_path)
    http = HttpClient("test", 0, transport=httpx.MockTransport(handler))
    result = run_source(Gr3miastoAdapter(), conn, settings, http=http, today=TODAY)
    events = {e.id.split(":", 1)[1]: e for e in
              db.query_events(conn, db.EventQuery(TODAY, TODAY.replace(day=31)))}
    conn.close()
    return result, events


def test_sitemap_selects_only_recent_trips():
    entries = parse_sitemap((D / "sitemap.xml").read_text(encoding="utf-8"))
    assert all(e.url.startswith(BASE) for e in entries)
    selected = select_trips(entries, TODAY)
    assert BASE + MIKOLAJKOWA in selected
    assert all(e.lastmod >= date(2026, 10, 2) for e in entries if e.url in selected)
    assert len(selected) < len(entries)  # archiwum (lastmod w maju) pomijane


def test_parse_trip_gdansk_walk():
    t = parse_trip(_html(MIKOLAJKOWA), BASE + MIKOLAJKOWA)
    assert t.title == "7. Turystyczna Wycieczka Piesza_Mikołajkowa"
    assert (t.start_date, t.end_date, t.start_time) == (date(2026, 12, 6), None, time(10))
    assert t.price_raw == "0 PLN"
    assert t.categories == ["Piesze wędrówki", "Dla rodzin z dziećmi"]
    assert t.meeting_point == "Gdańsk Oliwa, Dolina Schwabego, ul. Bytowska 4"
    assert (t.lat, t.lng) == pytest.approx((54.40557, 18.53498), abs=1e-4)
    assert t.organizer == "GR3miasto"
    assert t.image_url.startswith("https://vakanza-storage")


def test_parse_trip_variants():
    spacer = parse_trip(_html(SPACER), BASE + SPACER)  # „-Miejsce zbiórki: …”, „-Data spaceru: …, godz.10:00”
    assert spacer.meeting_point == "Gdańsk Przymorze Wielkie, ul. Chłopska 64E, parking przy sklepie Lidl"
    assert spacer.start_time == time(10)

    bus = parse_trip(_html(BYDGOSZCZ), BASE + BYDGOSZCZ)  # program godzinowy „-7:50 - zbiórka …”
    assert bus.start_time == time(7, 50)
    assert bus.meeting_point.startswith("Gdańsk ul. 3 Maja")
    assert bus.price_raw == "135 PLN +100 PLN (Kwota płatna gotówką u pilota w dniu wyjazdu)"

    multi = parse_trip(_html(SLEZA), BASE + SLEZA)  # wielodniowy, bez mapy
    assert (multi.start_date, multi.end_date) == (date(2027, 1, 15), date(2027, 1, 17))
    assert multi.start_time is None and multi.lat is None

    promo = parse_trip(_html("jesienna_wedowka_nad_baltykiem1c1b9f"), BASE + "x")
    assert promo.price_raw == "50 PLN (cena przed obniżką: 60 PLN)"


def test_run_keeps_only_trips_in_window_with_meeting_point_in_gdansk(stored):
    result, events = stored
    assert result.status == "ok"
    # 13.12 (Borowo) – poza oknem 14 dni i poza Gdańskiem; Ślęża – styczeń; wędrówka 21.11 – minęła
    assert set(events) == {MIKOLAJKOWA, LATARKOWA, BYDGOSZCZ, SPACER}
    assert not any("2026-05" in p for p in requested)
    assert not any(p.startswith("/funcs") for p in requested)


def test_event_fields(stored):
    _, events = stored
    walk = events[MIKOLAJKOWA]
    assert walk.price.kind == "free"
    assert walk.category == "spacer" and walk.category_origin == "source"
    assert walk.audience_raw == "Dla rodzin z dziećmi"
    assert walk.indoor.value is False  # kategoria „Piesze wędrówki” = plener
    assert walk.geo.origin == "source" and walk.district == "Oliwa"
    assert walk.sources[0].url == BASE + MIKOLAJKOWA
    assert walk.start.hour == 10 and walk.end is None

    bus = events[BYDGOSZCZ]
    assert bus.price.kind == "paid"
    assert bus.indoor.value is None  # „Spacery miejskie” – nie wiadomo
    assert bus.district == "Śródmieście"  # zbiórka w Gdańsku, cel poza


def _trip_page(slug: str, today: date, until: date) -> RawPage:
    return RawPage(url=BASE + slug, status=200, content_type="text/html",
                   body=(D / f"{slug}.html").read_bytes(), fetched_at=now_utc(),
                   meta={"kind": "trip", "trip_url": BASE + slug,
                         "today": today.isoformat(), "until": until.isoformat()})


def test_trip_outside_gdansk_by_coords_is_dropped_by_pipeline():
    # adapter zwraca rekord z GPS pinezki (Borowo); odrzuca go wspólny filtr in_gdansk (brak dzielnicy)
    raw = list(Gr3miastoAdapter().parse(_trip_page(BOROWO, TODAY, date(2026, 12, 31))))
    assert len(raw) == 1 and raw[0].lat is not None


def test_trip_without_map_and_gdansk_meeting_point_is_skipped():
    # Mierzeja Sarbska: brak mapy i miejsca zbiórki – nie da się potwierdzić Gdańska
    assert list(Gr3miastoAdapter().parse(_trip_page(SARBSKA, TODAY, date(2026, 12, 31)))) == []
