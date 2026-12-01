from __future__ import annotations

from datetime import date, time, timedelta

from data_service.adapters.gos import GosAdapter, parse_schedule
from tests.conftest import load_page

HTML = "harmonogram.html"


def test_schedule_has_all_weekdays():
    s = parse_schedule(load_page("gos", HTML).text())
    assert sum(len(v) for v in s.values()) >= 50
    assert all(s[d] for d in range(7))
    tue = s[1]
    chelm = next(x for x in tue if "Chałubińskiego" in (x["place"] or ""))
    assert chelm["time"] == time(13, 0) and chelm["district"] == "Chełm"


def test_note_attached_to_previous_entry():
    s = parse_schedule(load_page("gos", HTML).text())
    noted = [x for v in s.values() for x in v if x["note"]]
    assert any("zbiórka" in x["note"].lower() for x in noted)


def test_parse_expands_weekly_schedule_into_days():
    page = load_page("gos", HTML)
    page.meta = {"today": "2026-12-01", "until": (date(2026, 12, 1) + timedelta(days=7)).isoformat()}
    events = list(GosAdapter().parse(page))
    days = {e.start_date for e in events}
    assert len(days) == 7
    e = events[0]
    assert e.price_raw and "bezpłatne" in e.price_raw
    assert e.end_time is None  # harmonogram nie podaje końca
    assert e.url.startswith("https://sportgdansk.pl/")
    assert len({e.source_event_id for e in events}) == len(events)
