"""Tabela miejsc: dopasowanie wydarzeń, uzupełnianie dostępności i pilnowanie pochodzenia danych."""

from __future__ import annotations

from datetime import date

import yaml

from data_service.config import PACKAGE_DATA_DIR
from data_service.models import ACCESS_FLAGS, Accessibility, Event, Evidence, Indoor, Price, SourceRef, Venue, VenueAccessibility
from data_service.pipeline.enrich import Enricher, load_manual_venues
from data_service.textutil import fold
from data_service.timeutil import now_utc

DECL = "https://example.test/deklaracja"


def venue(**acc) -> tuple[Venue, list[str]]:
    va = VenueAccessibility(**acc, source_url=DECL,
                            evidence={k: Evidence(quote=f"cytat {k}", url=DECL) for k, v in acc.items() if v is not None})
    v = Venue(id="ecs", name="Europejskie Centrum Solidarności", address="Plac Solidarności 1, Gdańsk",
              indoor=True, accessibility=va)
    return v, ["europejskie centrum solidarnosci", "plac solidarnosci 1"]


def event(venue_name=None, address=None, accessibility=None) -> Event:
    return Event(id="t:1", title="X", start_date=date(2026, 12, 5), all_day=True, venue_name=venue_name,
                 address=address, price=Price(kind="unknown"), category="inne", category_origin="derived",
                 accessibility=accessibility,
                 sources=[SourceRef(name="t", display_name="T", url="https://e.test/1", fetched_at=now_utc())])


def test_match_whole_words_only():
    enr = Enricher([venue(step_free=True)])
    assert enr.match_venue(event(address="Plac Solidarności 1")) is not None
    assert enr.match_venue(event(address="Plac Solidarności 11")) is None
    assert enr.match_venue(event(venue_name="Europejskie Centrum Solidarności, sala BHP")) is not None


def test_venue_fills_accessibility_with_evidence():
    ev = Enricher([venue(step_free=True, elevator=True, induction_loop=None)]).enrich(event(address="Plac Solidarności 1"))
    a = ev.accessibility
    assert a.origin == "venue" and a.step_free is True and a.elevator is True and a.induction_loop is None
    assert a.venue_fields == ["step_free", "elevator"] and a.venue_source_url == DECL
    assert a.evidence["elevator"].quote == "cytat elevator"
    assert ev.indoor == Indoor(value=True, origin="venue") and ev.venue_id == "ecs"


def test_event_source_wins_venue_only_fills_gaps():
    own = Accessibility(induction_loop=True, elevator=False, origin="source", raw="Udogodnienia: pętla, bez windy")
    ev = Enricher([venue(step_free=True, elevator=True, induction_loop=False)]).enrich(
        event(venue_name="Europejskie Centrum Solidarności", accessibility=own))
    a = ev.accessibility
    assert a.origin == "source" and a.induction_loop is True and a.elevator is False  # nie nadpisujemy źródła wydarzenia
    assert a.step_free is True and a.venue_fields == ["step_free"]


# --- sam plik tabeli ----------------------------------------------------------------------

def _items() -> list[dict]:
    return yaml.safe_load((PACKAGE_DATA_DIR / "venues_manual.yaml").read_text(encoding="utf-8"))["venues"]


def test_yaml_loads_and_ids_unique():
    venues = load_manual_venues(now_utc())
    ids = [v.id for v, _ in venues]
    assert len(ids) == len(set(ids))
    for v, phrases in venues:
        assert phrases, v.id
        assert all(p == fold(p) for p in phrases), v.id  # frazy bez polskich znaków, małe litery


def test_every_accessibility_fact_has_quote_and_link():
    """Zasada „zero zmyślonych danych”: każda wartość True/False w tabeli ma cytat i link."""
    for item in _items():
        acc = item.get("accessibility") or {}
        known = [f for f in ACCESS_FLAGS if acc.get(f) is not None]
        if known:
            assert acc.get("source_url"), item["id"]
        for f in known:
            ev = (acc.get("evidence") or {}).get(f)
            assert ev and ev.get("quote") and ev.get("url", "").startswith("http"), f"{item['id']}: {f}"
        assert item.get("sources"), item["id"]


def test_real_table_matches_branches_not_neighbours():
    enr = Enricher(load_manual_venues(now_utc()))
    m = lambda **kw: (enr.match_venue(event(**kw)) or Venue(id="-", name="-")).id  # noqa: E731
    # Westerplatte to oddział muzeum na otwartym terenie: nie dziedziczy dostępności budynku głównego
    assert m(venue_name="Muzeum II Wojny Światowej – Westerplatte") == "westerplatte"
    assert m(venue_name="Muzeum II Wojny Światowej", address="pl. Bartoszewskiego 1") == "muzeum-ii-wojny-swiatowej"


def test_venue_category_only_for_uncategorised_events():
    kino = Venue(id="kino", name="Kino Kameralne Cafe", events_category="film")
    enr = Enricher([(kino, ["kino kameralne"])])
    assert enr.enrich(event(venue_name="Kino Kameralne Cafe")).category == "film"
    concert = event(venue_name="Kino Kameralne Cafe").model_copy(update={"category": "muzyka", "category_origin": "source"})
    assert enr.enrich(concert).category == "muzyka"  # kategoria ze źródła/tytułu wygrywa


def test_events_category_values_are_known_categories():
    from data_service.pipeline.normalize import load_categories
    known = {c["id"] for c in load_categories()}
    for item in _items():
        assert item.get("events_category") in known | {None}, item["id"]
