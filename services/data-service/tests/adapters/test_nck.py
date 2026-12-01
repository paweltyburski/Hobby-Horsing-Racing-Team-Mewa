from datetime import date, time

import pytest

from data_service.adapters.nck import NckAdapter
from data_service.pipeline.normalize import normalize_event
from data_service.timeutil import now_utc
from tests.conftest import TODAY, load_page


@pytest.fixture(scope="module")
def events():
    return list(NckAdapter().parse(load_page("nck", "events.json")))


def by_title(events, fragment):
    return [e for e in events if fragment in e.title]


def test_links_point_to_nck(events):
    assert events
    assert all(e.url.startswith("https://nck.org.pl/pl/wydarzenie/") for e in events)


def test_skips_events_outside_gdansk(events):
    assert not by_title(events, "Haft powiślański")  # Kwidzyn
    assert not by_title(events, "BGSW")  # Ustka


def test_skips_series_without_concrete_dates(events):
    # „terminy: 6 .10-18.12" – nie wiadomo, których dni
    assert not by_title(events, "HISTORIA SZTUKI")


def test_time_comes_from_termin_not_from_field(events):
    # pole field_date_start ma 13:47:00 (czas utworzenia wpisu), „Termin:" mówi 16:00-18:00
    (ev,) = by_title(events, "Anne Carson")
    assert ev.start_date == date(2026, 12, 10)
    assert (ev.start_time, ev.end_time) == (time(16), time(18))


def test_textual_date(events):
    (ev,) = by_title(events, "bešeda")
    assert (ev.start_date, ev.start_time) == (date(2026, 12, 6), time(19))


def test_short_range_with_two_shows_is_expanded(events):
    shows = by_title(events, "Actus Humanus")
    assert len(shows) == 5 * 2  # 9–13.12, 18:00 i 20:00
    assert {s.start_time for s in shows} == {time(18), time(20)}
    assert len({s.source_event_id for s in shows}) == 10


def test_long_exhibition_kept_as_range(events):
    (ev,) = by_title(events, "AUTY-BIOGRAFIA")
    assert (ev.start_date, ev.end_date) == (date(2026, 11, 20), date(2027, 1, 24))
    assert (ev.start_time, ev.end_time) == (time(9), time(18))
    assert ev.category_raw == "Wystawa"


def test_price_accessibility_and_category(events):
    (euro,) = by_title(events, "EUROSHORTS")
    assert euro.price_raw == "Wstęp: wolny"
    assert euro.accessibility_raw == "Udogodnienia: pętla indukcyjna"

    (jazz,) = by_title(events, "Mazolewski")
    assert "80/100 zł" in jazz.price_raw
    assert jazz.category_raw == "Koncerty"

    (panel,) = by_title(events, "Maskowanie")
    assert "PJM" in panel.accessibility_raw


def test_normalized_values(events):
    adapter = NckAdapter()
    norm = {e.title: normalize_event(adapter, e, now_utc(), TODAY) for e in events}

    jazz = next(v for k, v in norm.items() if "Mazolewski" in k)
    assert (jazz.price.kind, jazz.price.min, jazz.price.max) == ("paid", 80, 100)
    assert jazz.category == "muzyka" and jazz.category_origin == "source"

    panel = next(v for k, v in norm.items() if "Maskowanie" in k)
    assert panel.accessibility.sign_language is True
    assert panel.accessibility.induction_loop is True
    assert panel.price.kind == "free"

    gala = next(v for k, v in norm.items() if "Gala Wolontariatu" in k)
    assert gala.price.kind == "unknown"  # „Wstęp: zapisy online"
