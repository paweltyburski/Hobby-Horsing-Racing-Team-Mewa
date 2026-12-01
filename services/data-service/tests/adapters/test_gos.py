from __future__ import annotations

from datetime import date, time, timedelta

import pytest

from data_service.adapters.gos import GosAdapter, clean_location, parse_schedule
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


@pytest.mark.parametrize("place, district, expected", [
    ("Salka fitness, ul. Traugutta 29", "Aniołki",
     ("Salka fitness", "ul. Traugutta 29, Aniołki, Gdańsk", None)),
    ("ul. Hoża 14", "Stogi", (None, "ul. Hoża 14, Stogi, Gdańsk", None)),
    ("Park, ul. Zwierzyniecka 6", "Jasień – Budżet Obywatelski",
     ("Park", "ul. Zwierzyniecka 6, Jasień, Gdańsk", "Zajęcia z Budżetu Obywatelskiego.")),
    ("Park im. R. Reagana", "LOKALIZACJA ZAJĘĆ", ("Park im. R. Reagana", "Park im. R. Reagana, Gdańsk", None)),
    ("Ul. Dworska 27, Gdańsk Brzeźno – Siedziba Rady Dzielnicy Brzeźno", None,
     ("Siedziba Rady Dzielnicy Brzeźno", "ul. Dworska 27, Gdańsk", None)),
    ("zbiórka przy kościele, skrzyżowanie ul. Gomółki i Kiepury", "Strzyża",
     (None, "ul. Gomółki i Kiepury, Strzyża, Gdańsk", "Zbiórka przy kościele.")),
    ("sala Pucharowa Stadion Polsat Plus Arena Gdańsk. Wejście główne, zbiórka przy recepcji", "Letnica",
     ("Sala Pucharowa Stadion Polsat Plus Arena Gdańsk",
      "sala Pucharowa Stadion Polsat Plus Arena Gdańsk, Letnica, Gdańsk", "Wejście główne, zbiórka przy recepcji.")),
    ("Szkoła Podstawowa nr 50 ul. Grobla IV 8", "Śródmieście",
     ("Szkoła Podstawowa nr 50", "ul. Grobla IV 8, Śródmieście, Gdańsk", None)),
    ("Plac zabaw Leśny zakątek w Gdańsku przy ul. Harfowa", "Matarnia",
     ("Plac zabaw Leśny zakątek", "ul. Harfowa, Matarnia, Gdańsk", None)),
    ("Szkoła Podstawowa nr 30", "Morena", ("Szkoła Podstawowa nr 30", "Szkoła Podstawowa nr 30, Morena, Gdańsk", None)),
])
def test_clean_location(place, district, expected):
    assert clean_location(place, district) == expected
