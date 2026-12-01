from datetime import date, time

import pytest

from data_service.adapters.ug import UgAdapter
from data_service.models import RawEvent
from data_service.pipeline.geocode import address_query, poi_query
from data_service.pipeline.normalize import classify, normalize_event, parse_accessibility, parse_price
from data_service.timeutil import now_utc


@pytest.mark.parametrize(
    "raw, kind, lo, hi",
    [
        (None, "unknown", None, None),
        ("Wstęp wolny", "free", 0, 0),
        ("Wstęp: bezpłatny", "free", 0, 0),
        ("20 zł", "paid", 20, 20),
        ("Bilety: 25-40 zł", "paid", 25, 40),
        ("bilety 80/100 zł do nabycia online", "paid", 80, 100),
        ("bilet pojedyncze spotkanie: 20,00 złotych", "paid", 20, 20),
        ("Wstęp: wolny, obowiązują zapisy", "free", 0, 0),
        ("Wstęp: zapisy online", "unknown", None, None),
        ("normalny 30 zł, ulgowy 15 zł", "paid", 15, 30),
        ("Wstęp: 20 zł / ulgowy 0 zł", "paid", 0, 20),
        ("bilety w kasie", "unknown", None, None),
        ("Wstęp płatny; Wstęp Płatny", "paid", None, None),
        ("Wstęp bezpłatny; Wstęp Bezpłatny", "free", 0, 0),
    ],
)
def test_parse_price(raw, kind, lo, hi):
    p = parse_price(raw)
    assert (p.kind, p.min, p.max) == (kind, lo, hi)
    assert p.raw == raw


def test_classify_prefers_source_map():
    assert classify("Koncert", "Cokolwiek", {"koncert": "muzyka"}) == ("muzyka", "source")


def test_classify_title_fallback_is_marked_derived():
    assert classify(None, "Wystawa malarstwa", {}) == ("wystawa", "derived")
    assert classify(None, "Spotkanie autorskie i promocja książki", {})[0] == "literatura"
    assert classify(None, "Tanie bilety na coś", {}) == ("inne", "derived")


def test_accessibility_only_positive_mentions():
    a = parse_accessibility("Udogodnienia: pętla indukcyjna", "https://x.test")
    assert a.induction_loop is True
    assert a.elevator is None and a.step_free is None


def test_address_query():
    assert address_query("Aula 021 w Budynku Neofilologii UG, ul. Wita Stwosza 51") == \
        "Wita Stwosza 51, Gdańsk"
    assert address_query("Muzeum UG, ul. Bielańska 5") == "Bielańska 5, Gdańsk"
    assert address_query("online") is None
    assert address_query("Stary Maneż") is None
    assert poi_query("Stary Maneż") == "Stary Maneż, Gdańsk"
    assert poi_query("online") is None


def _raw(**kw):
    base = dict(source_event_id="1", url="https://ug.edu.pl/x", title="Test")
    return RawEvent(**(base | kw))


def test_normalize_without_time_is_all_day():
    ev = normalize_event(UgAdapter(), _raw(start_date=date(2026, 12, 2)), now_utc(),
                         date(2026, 12, 1))
    assert ev.all_day and ev.start is None
    assert ev.price.kind == "unknown"


def test_normalize_skips_past_and_dateless():
    today = date(2026, 12, 1)
    assert normalize_event(UgAdapter(), _raw(start_date=date(2026, 11, 30)), now_utc(), today) is None
    assert normalize_event(UgAdapter(), _raw(), now_utc(), today) is None


def test_normalize_keeps_ongoing_exhibition():
    ev = normalize_event(
        UgAdapter(),
        _raw(start_date=date(2026, 11, 5), start_time=time(18), end_date=date(2026, 12, 14)),
        now_utc(), date(2026, 12, 1),
    )
    assert ev is not None and ev.id == "ug:1"
    assert ev.start.utcoffset().total_seconds() == 3600  # Europe/Warsaw, zima


def test_accessibility_negations_are_false_not_flags():
    from data_service.pipeline.normalize import parse_accessibility
    a = parse_accessibility("Budynek bez windy. Brak audiodeskrypcji i tłumaczenia PJM. "
                            "Wydarzenie nie będzie tłumaczone na polski język migowy (PJM). "
                            "Do budynku prowadzi podjazd. Na parterze dostępna jest toaleta dla OzN.", "https://x.test")
    # źródło mówi wprost, że nie ma → False (a nie udogodnienie)
    assert a.elevator is False and a.audio_description is False and a.sign_language is False
    assert a.step_free is True and a.toilet_accessible is True
    b = parse_accessibility("Sala bez barier architektonicznych, pętla indukcyjna", "https://x.test")
    assert b.step_free is True and b.induction_loop is True


def test_far_negation_is_unknown_not_false():
    from data_service.pipeline.normalize import parse_accessibility
    a = parse_accessibility("Wydarzenie nie wymaga wcześniejszych zapisów i odbywa się w sali z pętlą indukcyjną",
                            "https://x.test")
    assert a.induction_loop is None
    b = parse_accessibility("Budynek nie posiada barier architektonicznych", "https://x.test")
    assert b.step_free is True
