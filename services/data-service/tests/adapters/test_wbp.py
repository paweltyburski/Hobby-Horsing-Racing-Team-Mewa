"""WiMBP Gdańsk: kalendarz `var data`, katalog filii i strony wydarzeń – pełny przebieg bez sieci."""

from __future__ import annotations

from datetime import date, time, timedelta

import httpx
import pytest

from data_service import db
from data_service.adapters.wbp import (
    WbpAdapter, branch_from_text, is_announcement, parse_branches, parse_calendar, parse_detail,
    parse_time,
)
from data_service.http import HttpClient
from data_service.pipeline.run import run_source
from tests.conftest import FIXTURES, TODAY

D = FIXTURES / "wbp"
LAST = TODAY + timedelta(days=13)


def read(name: str) -> str:
    return (D / name).read_text(encoding="utf-8")


def detail(slug: str):
    return parse_detail(read(f"detail-{slug[:60]}.html"))


def handler(request: httpx.Request) -> httpx.Response:
    path = request.url.path
    if path == "/nadchodzace-wydarzenia/":
        return httpx.Response(200, content=(D / "calendar.html").read_bytes())
    if path == "/filie/":
        return httpx.Response(200, content=(D / "filie.html").read_bytes())
    slug = path.strip("/").split("/")[-1]
    f = D / f"detail-{slug[:60]}.html"
    if path.startswith("/wydarzenia/") and f.exists():
        return httpx.Response(200, content=f.read_bytes())
    return httpx.Response(404)


@pytest.fixture(scope="module")
def branches():
    return parse_branches(read("filie.html"))


# --- kalendarz i filie ------------------------------------------------------------------------


def test_calendar_literal():
    entries = parse_calendar(read("calendar.html"))
    assert entries[0].day == date(2026, 10, 1)
    first_dec = [e for e in entries if e.day == TODAY]
    assert len(first_dec) == 8
    gratka = first_dec[0]
    assert gratka.title == "Gratka dla gracza – gry planszowe w Bibliotece Kokoszki"
    assert gratka.url == "https://wbpg.org.pl/wydarzenia/gratka-dla-gracza-gry-planszowe-i-inne/"
    assert len({e.url for e in entries}) == len(entries)  # każde wydarzenie raz, pod dniem startu


def test_announcements_skipped():
    assert is_announcement("Godziny otwarcia Biblioteki Oliwskiej w okresie świąteczno-noworocznym")
    assert is_announcement("Klub Origami – zajęcia odwołane")
    assert not is_announcement("Spotkania Klubu Origami")


def test_branch_directory(branches):
    kok = branches["filia/biblioteka-kokoszki"]
    assert kok.address == "ul. Azaliowa 18, 80-177 Gdańsk Kokoszki"
    assert (kok.lat, kok.lng) == (54.3520207, 18.5121901)
    oliwska = branches["filia/biblioteka-oliwska"]
    assert oliwska.address == "ul. Opata J. Rybińskiego 9, 80-320 Gdańsk Oliwa"
    assert oliwska.lat is None  # źródło nie podaje współrzędnych → geokoduje pipeline


def test_branch_named_in_text(branches):
    assert branch_from_text("Przedstawienie odbędzie się w Bibliotece Lawendowej 9 grudnia",
                            branches) == "filia/biblioteka-lawendowa"
    assert branch_from_text("w siedzibie Biblioteki Babie Lato", branches) == "filia/biblioteka-babie-lato"
    assert branch_from_text("Akcja rozpoczyna się w Bajkowej Bibliotece", branches) is None
    # dwie różne filie → nie wybieramy
    assert branch_from_text("Biblioteka Chełm i Biblioteka Kokoszki", branches) is None


# --- strona wydarzenia --------------------------------------------------------------------------


def test_detail_sidebar_fields():
    d = detail("gratka-dla-gracza-gry-planszowe-i-inne")
    assert d.branch_name == "Biblioteka Kokoszki"
    assert d.branch_url == "https://wbpg.org.pl/filia/biblioteka-kokoszki/"
    assert (d.start_date, d.end_date, d.time_raw) == (TODAY, TODAY, "17:00")
    assert d.audience == ["Wydarzenia dla dorosłych", "Wydarzenia dla seniorów"]
    assert d.price is None  # opis nie mówi o wstępie
    assert d.image.startswith("https://wbpg.org.pl/wp-content/uploads/")


def test_detail_price_verbatim_without_scripts():
    d = detail("zabawa-swiateczna-dla-dzieci-w-wieku-7-12-lat")
    assert d.price.startswith("Wstęp wolny")
    assert "function" not in d.price and "function" not in (d.description or "")


def test_exhibition_has_no_price_from_unrelated_sentence():
    d = detail("wystawa-fotografii-macieja-kosycarza-kioski")
    assert d.price is None  # „…bilety komunikacji miejskiej…" to nie cena wstępu
    assert (d.start_date, d.end_date, d.time_raw) == (TODAY, date(2026, 12, 31), None)


def test_topic_label_is_not_audience():
    d = detail("spotkanie-z-monika-milewska-wokol-ksiazki-boskie-trele-szkice-o-oswieceniu-i-rewolucji")
    assert d.topics == ["Wydarzenia literackie"]
    assert all(a.startswith("Wydarzenia dla") for a in d.audience)


def test_time_only_when_unambiguous():
    assert parse_time("18.00") == (time(18), None)
    assert parse_time("17:00-19:00") == (time(17), time(19))
    assert parse_time("w każdy wtorek") == (None, None)
    assert parse_time(None) == (None, None)


# --- pełny przebieg -----------------------------------------------------------------------------


@pytest.fixture
def stored(settings):
    conn = db.connect(settings.db_path)
    http = HttpClient("test", 0, retries=0, transport=httpx.MockTransport(handler))
    result = run_source(WbpAdapter(), conn, settings, http=http, today=TODAY)
    events = {e.title: e for e in db.query_events(conn, db.EventQuery(TODAY, LAST))}
    conn.close()
    return result, events


def test_run(stored):
    result, events = stored
    assert result.status == "ok"
    titles = set(events)
    assert not any("Godziny otwarcia" in t for t in titles)
    # wpisy z kalendarza bez strony szczegółów (404) zostają: tytuł, dzień, link
    spotkanie = events["Spotkania Klubu Origami"]
    assert spotkanie.start_date == date(2026, 12, 3) and spotkanie.start is None
    assert spotkanie.venue_name is None and spotkanie.address is None
    assert spotkanie.sources[0].url.startswith("https://wbpg.org.pl/wydarzenia/")


def test_event_with_branch(stored):
    _, events = stored
    ev = events["Gratka dla gracza – gry planszowe w Bibliotece Kokoszki"]
    assert ev.venue_name == "Biblioteka Kokoszki"
    assert ev.address == "ul. Azaliowa 18, 80-177 Gdańsk Kokoszki"
    assert ev.geo.origin == "source" and ev.geo.lat == pytest.approx(54.35202)
    assert ev.start.hour == 17 and ev.end is None
    assert ev.audience_raw == "Wydarzenia dla dorosłych, Wydarzenia dla seniorów"
    assert ev.price.kind == "unknown"
    # źródło nie podaje dostępności – pochodzi wyłącznie z tabeli miejsc (deklaracja filii)
    assert ev.venue_id == "wimbp-biblioteka-kokoszki" and ev.accessibility.origin == "venue"
    assert ev.indoor.origin != "source"  # biblioteka ≠ „pod dachem" ze źródła


def test_branch_from_description(stored):
    _, events = stored
    teatr = events["Teatrzyk „Zimowa baśń”"]
    assert teatr.venue_name == "Biblioteka Lawendowa"
    assert teatr.address == "ul. Lawendowe Wzgórze 5, 80-175 Gdańsk"
    kamishibai = events["Kamishibai – teatr ilustracji dla dzieci w Bibliotece Babie Lato"]
    assert kamishibai.venue_name == "Biblioteka Babie Lato"


def test_ongoing_exhibition_from_lookback(stored):
    _, events = stored
    ev = events["Wystawa ilustracji Marzeny Świtały „Lato na wyspie”"]
    assert (ev.start_date, ev.end_date) == (date(2026, 10, 20), date(2026, 12, 30))
    assert ev.start is None and ev.category == "wystawa"


def test_topic_maps_category_and_price(stored):
    _, events = stored
    lit = next(e for t, e in events.items() if t.startswith("Spotkanie z Moniką Milewską"))
    assert lit.category == "literatura" and lit.category_origin == "source"
    assert lit.venue_name == "Biblioteka Oliwska" and lit.geo is None  # bez współrzędnych w źródle
    zabawa = events["Zabawa świąteczna dla dzieci w wieku 7-12 lat"]
    assert zabawa.price.kind == "free"
    assert zabawa.audience_raw == "Wydarzenia dla dzieci"


def test_branch_only_from_place_sentence():
    from data_service.adapters.wbp import _place_sentences
    text = ("Cykl spotkań prowadzimy też w Bibliotece Chełm. "
            "Przedstawienie odbędzie się w Bibliotece Lawendowej 9 grudnia.")
    assert _place_sentences(text) == "Przedstawienie odbędzie się w Bibliotece Lawendowej 9 grudnia."
    assert _place_sentences("Cykl spotkań prowadzimy też w Bibliotece Chełm.") == ""
