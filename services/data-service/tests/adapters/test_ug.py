from datetime import date, time

from data_service.adapters.ug import UgAdapter
from tests.conftest import load_page


def parse_fixture():
    return list(UgAdapter().parse(load_page("ug", "events.json")))


def test_parses_all_occurrences():
    events = parse_fixture()
    # 6 węzłów, w tym jeden z dwoma terminami
    assert len(events) == 7
    assert len({e.source_event_id for e in events}) == 7


def test_every_event_links_to_ug():
    for e in parse_fixture():
        assert e.url.startswith("https://ug.edu.pl/news/pl/event/")


def test_multi_occurrence_event():
    mug = [e for e in parse_fixture() if e.source_event_id.startswith("10894@")]
    assert [e.start_date for e in mug] == [date(2026, 11, 25), date(2026, 12, 16)]
    assert all(e.start_time == time(17, 30) for e in mug)
    # end_value == value → źródło nie podaje końca
    assert all(e.end_date is None and e.end_time is None for e in mug)


def test_exhibition_range_and_place():
    ex = next(e for e in parse_fixture() if e.source_event_id.startswith("10881@"))
    assert ex.start_date == date(2026, 11, 5)
    assert ex.end_date == date(2026, 12, 14)
    assert "Wita Stwosza 53" in ex.address


def test_no_invented_fields():
    for e in parse_fixture():
        assert e.price_raw is None
        assert e.category_raw is None
        assert e.accessibility_raw is None
