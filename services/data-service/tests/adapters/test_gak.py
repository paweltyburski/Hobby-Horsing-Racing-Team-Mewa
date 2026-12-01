from datetime import date, time, timedelta

import pytest

from data_service.adapters.base import FetchContext, RawPage
from data_service.adapters.gak import (
    Detail, GakAdapter, build_events, parse_card_dates, parse_cards, parse_detail, parse_time,
)
from data_service.pipeline.normalize import normalize_event
from data_service.timeutil import now_utc
from tests.conftest import FIXTURES, TODAY

LAST = TODAY + timedelta(days=13)  # okno DAYS_AHEAD=14: 1–14.12.2026


def read(name: str) -> str:
    return (FIXTURES / "gak" / name).read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def cards():
    return {c.slug: c for c in parse_cards(read("list-2026-12.html"), 2026, 12)}


@pytest.fixture(scope="module")
def taniec():
    return parse_detail(read("detail-taniec-country.html"))


@pytest.fixture(scope="module")
def kosmos():
    return parse_detail(read("detail-klub-filmowy-kosmos.html"))


# --- karty ----------------------------------------------------------------------------------


def test_listing_has_all_cards(cards):
    assert len(cards) == 44
    assert all(c.url.startswith("https://gak.gda.pl/") for c in cards.values())


def test_single_date_card(cards):
    c = cards["taniec-country-potancowka-w-klimacie-swiatecznym"]
    assert c.title == "Taniec Country | potańcówka w klimacie świątecznym"
    assert c.category == "taniec"
    assert c.dates == [date(2026, 12, 11)] and c.date_range is None
    assert c.image.startswith("https://gak.gda.pl/wp-content/uploads/")
    assert c.short.startswith("Country w mikołajkowym stylu!") and c.short.endswith("…")


def test_date_list_card_spans_months(cards):
    c = cards["klub-filmowy-kosmos-jesien-2026"]
    assert c.category == "kino"
    assert c.dates[0] == date(2026, 10, 16) and c.dates[-1] == date(2026, 12, 11)
    assert len(c.dates) == 6


def test_range_card_crosses_new_year(cards):
    assert cards["peligro-mortal-wystawa-mileny-krasnopiorko"].date_range == (date(2026, 12, 10), date(2027, 2, 26))
    assert cards["dolacz-do-zdolnej-oruni"].date_range == (date(2026, 1, 28), date(2026, 12, 31))


def test_card_dates_without_year():
    # lista styczniowa: grudzień to poprzedni rok
    assert parse_card_dates("10 grudzień - 26 luty", 2027, 1) == ([], (date(2026, 12, 10), date(2027, 2, 26)))
    assert parse_card_dates("28 grudzień , 04 styczeń", 2026, 12) == ([date(2026, 12, 28), date(2027, 1, 4)], None)


# --- strona wydarzenia ----------------------------------------------------------------------


def test_detail_fields(taniec):
    assert taniec.first_date == date(2026, 12, 11)
    assert taniec.time_raw == "17:00"
    assert taniec.entry == "bezpłatny, bez zapisów"
    assert taniec.address == "GAK. Stacja Orunia, ul. Dworcowa 9, Gdańsk-Orunia"
    assert taniec.audience == "Dorośli, Seniorzy"
    assert taniec.image == "https://gak.gda.pl/wp-content/uploads/2026/11/www-1-1.png"


def test_accessibility_text_verbatim(taniec, kosmos):
    assert taniec.accessibility == (
        "Sala widowiskowa znajduje się na parterze. Do budynku prowadzi podjazd. "
        "Na parterze dostępna jest toaleta dla OzN. "
        "Brak rozwiązań dla osób z niepełnosprawnością sensoryczną."
    )
    # sekcja „Uwaga" przed „Dostępność" nie trafia do tekstu dostępności
    assert kosmos.accessibility.startswith("Filmy zagraniczne wyświetlane są")
    assert "bez windy" in kosmos.accessibility
    assert "przemocy" not in kosmos.accessibility
    assert kosmos.entry == "10 zł"


def test_time_only_when_unambiguous():
    assert parse_time("17:00") == (time(17), None)
    assert parse_time("16:00–19:00") == (time(16), time(19))
    assert parse_time("wernisaż 18:00") == (None, None)
    assert parse_time("środy 15:30") == (None, None)
    assert parse_time(None) == (None, None)


# --- składanie rekordów ---------------------------------------------------------------------


def test_event_record(cards, taniec):
    (ev,) = build_events(cards["taniec-country-potancowka-w-klimacie-swiatecznym"], taniec, TODAY, LAST)
    assert ev.url == "https://gak.gda.pl/taniec-country-potancowka-w-klimacie-swiatecznym/"
    assert (ev.start_date, ev.start_time, ev.end_time) == (date(2026, 12, 11), time(17), None)
    assert ev.venue_name == "GAK. Stacja Orunia"
    assert ev.price_raw == "bezpłatny, bez zapisów"
    assert ev.audience_raw == "Dorośli, Seniorzy"
    assert ev.category_raw == "taniec"
    assert "podjazd" in ev.accessibility_raw
    assert ev.lat is None and ev.lng is None  # geokoduje pipeline


def test_date_window_keeps_only_dates_in_range(cards, kosmos):
    events = list(build_events(cards["klub-filmowy-kosmos-jesien-2026"], kosmos, TODAY, LAST))
    assert [e.start_date for e in events] == [date(2026, 12, 11)]  # z 6 seansów tylko grudniowy
    assert events[0].start_time == time(18)
    assert events[0].venue_name == "GAK Scena Muzyczna"
    assert events[0].category_raw == "kino"


def test_window_filter_on_cards(cards):
    assert cards["peligro-mortal-wystawa-mileny-krasnopiorko"].in_window(TODAY, LAST)
    assert not cards["skorupka-spektakl-dla-dzieci-archipelag-mlodego-widza"].in_window(TODAY, LAST)  # 20.12
    assert not cards["otwarta-pracownia-szycia"].in_window(date(2026, 12, 2), LAST)  # ostatni termin 1.12


def test_online_skipped(cards):
    online = next(c for c in cards.values() if c.category == "online")
    assert list(build_events(online, Detail(address="Gdańsk"), TODAY, LAST)) == []
    # kategoria stacjonarna, ale adres „online" na stronie wydarzenia
    webinar = cards["antropologia-pilota-bezplatne-warsztaty-medioznawcze-online"]
    assert list(build_events(webinar, Detail(address="online"), TODAY, LAST)) == []


class FakeHttp:
    def __init__(self):
        self.urls = []

    def get(self, url, meta=None, **_):
        self.urls.append(url)
        if "kalendarz-wydarzen" in url:
            body = read("list-2026-12.html")
        elif "taniec-country" in url:
            body = read("detail-taniec-country.html")
        elif "klub-filmowy-kosmos" in url:
            body = read("detail-klub-filmowy-kosmos.html")
        else:
            raise RuntimeError("brak fixture")
        return RawPage(url=url, status=200, content_type="text/html", body=body.encode(),
                       fetched_at=now_utc(), meta=meta or {})


def test_fetch_and_parse_flow():
    http = FakeHttp()
    adapter = GakAdapter()
    pages = list(adapter.fetch(FetchContext(http=http, today=TODAY, days_ahead=14)))
    assert http.urls[0] == "https://gak.gda.pl/kalendarz-wydarzen/?msc=12-2026"
    detail_urls = http.urls[1:]
    assert not any("radio-stogi" in u for u in detail_urls)  # online: bez pobierania szczegółów
    assert not any("skorupka-spektakl-dla-dzieci-archipelag-mlodego-widza/" in u for u in detail_urls)

    events = [e for p in pages for e in adapter.parse(p)]
    by_title = {e.title: e for e in events}
    assert by_title["Taniec Country | potańcówka w klimacie świątecznym"].start_time == time(17)
    # brak szczegółów (błąd pobierania) → rekord z samej karty, pola szczegółów None
    zgielk = by_title["Zgiełk | wystawa obrazów Filipa Rzodkiewicza"]
    assert (zgielk.start_date, zgielk.end_date) == (date(2026, 11, 5), date(2027, 1, 3))
    assert zgielk.price_raw is None and zgielk.address is None

    norm = normalize_event(adapter, by_title["Taniec Country | potańcówka w klimacie świątecznym"], now_utc(), TODAY)
    assert norm.category == "taniec" and norm.category_origin == "source"
    assert norm.price.kind == "free"
    assert norm.accessibility.step_free is True and norm.accessibility.toilet_accessible is True
