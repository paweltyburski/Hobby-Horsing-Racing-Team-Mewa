"""Wzbogacanie wydarzeń: dopasowanie do miejsca (indoor, dostępność, GPS) i geokodowanie."""

from __future__ import annotations

import re
from datetime import datetime
from functools import lru_cache

import yaml

from ..config import PACKAGE_DATA_DIR
from ..models import ACCESS_FLAGS, Accessibility, Event, Geo, Indoor, SourceRef, Venue, VenueAccessibility
from ..textutil import fold
from ..geo import district_of
from .geocode import Geocoder, NoGeocoder

MANUAL_SOURCE = "manual"


@lru_cache
def _manual_yaml() -> list[dict]:
    with open(PACKAGE_DATA_DIR / "venues_manual.yaml", encoding="utf-8") as f:
        return (yaml.safe_load(f) or {}).get("venues") or []


def load_manual_venues(loaded_at: datetime) -> list[tuple[Venue, list[str]]]:
    """Zwraca (Venue, lista fraz do dopasowania)."""
    out = []
    for item in _manual_yaml():
        acc = item.get("accessibility")
        geo = item.get("geo")
        venue = Venue(
            id=item["id"],
            name=item["name"],
            type=item.get("type"),
            address=item.get("address"),
            geo=Geo(lat=geo["lat"], lng=geo["lng"], origin="source") if geo else None,
            indoor=item.get("indoor"),
            opening_hours=item.get("opening_hours"),
            events_category=item.get("events_category"),
            accessibility=VenueAccessibility(**acc) if acc else None,
            sources=[
                SourceRef(name=s["name"], display_name=s["name"], url=s["url"],
                          fetched_at=loaded_at)
                for s in item.get("sources") or []
            ],
        )
        out.append((venue, [fold(m) for m in item.get("match") or []]))
    return out


class Enricher:
    def __init__(self, venues: list[tuple[Venue, list[str]]], geocoder: Geocoder | None = None):
        self._venues = venues
        self._geocoder = geocoder or NoGeocoder()

    def match_venue(self, ev: Event) -> Venue | None:
        """Pierwsze miejsce, którego fraza występuje w nazwie/adresie jako całe słowa
        („plac solidarnosci 1” nie pasuje do „plac solidarnosci 11”)."""
        haystack = fold(" ".join(filter(None, [ev.venue_name, ev.address])))
        if not haystack:
            return None
        for venue, phrases in self._venues:
            if any(p and re.search(r"(?<!\w)" + re.escape(p) + r"(?!\w)", haystack) for p in phrases):
                return venue
        return None

    @staticmethod
    def _apply_venue_accessibility(ev: Event, va: VenueAccessibility) -> None:
        """Dane budynku uzupełniają puste pola wydarzenia; tego, co podało źródło wydarzenia, nie nadpisujemy."""
        flags = {f: getattr(va, f, None) for f in ACCESS_FLAGS}
        known = {f: v for f, v in flags.items() if v is not None}
        if not known:
            return
        if ev.accessibility is None:
            ev.accessibility = Accessibility(
                **known, origin="venue", source_url=va.source_url, venue_fields=list(known),
                venue_source_url=va.source_url,
                evidence={f: e for f, e in va.evidence.items() if f in known},
            )
            return
        filled = [f for f, v in known.items() if getattr(ev.accessibility, f) is None]
        for f in filled:
            setattr(ev.accessibility, f, known[f])
            if f in va.evidence:
                ev.accessibility.evidence[f] = va.evidence[f]
        if filled:
            ev.accessibility.venue_fields = sorted(set(ev.accessibility.venue_fields) | set(filled))
            ev.accessibility.venue_source_url = va.source_url

    def enrich(self, ev: Event) -> Event:
        venue = self.match_venue(ev)
        if venue is not None:
            ev.venue_id = venue.id
            ev.venue_name = ev.venue_name or venue.name
            if ev.indoor.value is None and venue.indoor is not None:
                ev.indoor = Indoor(value=venue.indoor, origin="venue")
            if venue.accessibility is not None:
                self._apply_venue_accessibility(ev, venue.accessibility)
            if ev.geo is None and venue.geo is not None:
                ev.geo = Geo(lat=venue.geo.lat, lng=venue.geo.lng, origin="venue")
            ev.address = ev.address or venue.address
            if ev.category == "inne" and venue.events_category:
                # źródło nie podało kategorii, a tytuł nic nie mówi („Minotaur” w kinie): kategoria miejsca
                ev.category, ev.category_origin = venue.events_category, "derived"

        if ev.geo is None:
            candidates = [ev.address, venue.address if venue else None]
            for address in dict.fromkeys(a for a in candidates if a):
                hit = self._geocoder.geocode(address)
                if hit:
                    ev.geo = Geo(lat=hit[0], lng=hit[1], origin="derived")
                    break
        if ev.geo is not None and ev.district is None:
            ev.district = district_of(ev.geo.lat, ev.geo.lng)  # None = poza Gdańskiem
        return ev

    def enrich_venue(self, venue: Venue) -> Venue:
        if venue.geo is None and venue.address:
            hit = self._geocoder.geocode(venue.address)
            if hit:
                venue.geo = Geo(lat=hit[0], lng=hit[1], origin="derived")
        return venue
