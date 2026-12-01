from datetime import date, time

import pytest

from data_service.parsing import html_to_lines, labeled_value, parse_date_range, parse_times


@pytest.mark.parametrize(
    "text, expected",
    [
        ("03.12.2026, godz. 12:00–15:00", (date(2026, 12, 3), None)),
        ("4.12.2026, godz. 18:00-20:00", (date(2026, 12, 4), None)),
        ("20.11.2026-24.01.2027, godz. 9:00-18:00", (date(2026, 11, 20), date(2027, 1, 24))),
        ("4.12.2026 – 24.01.2027", (date(2026, 12, 4), date(2027, 1, 24))),
        ("9-13.12.2026, godz. 18:00 i 20:00", (date(2026, 12, 9), date(2026, 12, 13))),
        ("28.12-3.01.2027", (date(2026, 12, 28), date(2027, 1, 3))),
        ("6 grudnia 2026, godz. 19:00", (date(2026, 12, 6), None)),
        ("9-13 grudnia 2026", (date(2026, 12, 9), date(2026, 12, 13))),
        ("30 listopada - 2 grudnia 2026", (date(2026, 11, 30), date(2026, 12, 2))),
        ("terminy: 6 .10-18.12", None),  # bałagan bez roku → nie zgadujemy
        ("31.02.2026", None),
        (None, None),
    ],
)
def test_parse_date_range(text, expected):
    assert parse_date_range(text) == expected


def test_parse_date_range_default_year_only_for_text_months():
    assert parse_date_range("6 grudnia", default_year=2026) == (date(2026, 12, 6), None)
    assert parse_date_range("6 grudnia") is None


@pytest.mark.parametrize(
    "text, expected",
    [
        ("03.12.2026, godz. 12:00–15:00", [(time(12), time(15))]),
        ("6 grudnia 2026, godz. 19:00", [(time(19), None)]),
        ("9-13.12.2026, godz. 18:00 i 20:00", [(time(18), None), (time(20), None)]),
        ("12.12.2026, godz. 17.30", [(time(17, 30), None)]),
        ("03.12.2026", []),  # data nie jest godziną
        ("od 10:00 do 12:00", [(time(10), time(12))]),
        ("Godzina: 12:00 do 14:00", [(time(12), time(14))]),
    ],
)
def test_parse_times(text, expected):
    assert parse_times(text) == expected


def test_html_lines_and_labels():
    lines = html_to_lines(
        "<p><strong>Termin:</strong> 5.12.2026, godz. 18:00<br>"
        "<strong>Wstęp:</strong>&nbsp;wolny</p><p>Opis</p>"
    )
    assert lines == ["Termin: 5.12.2026, godz. 18:00", "Wstęp: wolny", "Opis"]
    assert labeled_value(lines, "Wstęp") == "wolny"
    assert labeled_value(lines, "wstep") == "wolny"
    assert labeled_value(lines, "Udogodnienia") is None
