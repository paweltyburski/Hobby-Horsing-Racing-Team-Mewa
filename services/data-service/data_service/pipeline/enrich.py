"""Wzbogacanie wydarzeń: dopasowanie do miejsca (indoor, dostępność, GPS) i geokodowanie."""

from __future__ import annotations

from datetime import datetime
from functools import lru_cache

import yaml

from ..config import PACKAGE_DATA_DIR
from ..models import Accessibility, Event, Geo, Indoor, SourceRef, Venue, VenueAccessibility
from ..textutil import fold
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
        haystack = fold(" ".join(filter(None, [ev.venue_name, ev.address])))
        if not haystack:
            return None
        for venue, phrases in self._venues:
            if any(p and p in haystack for p in phrases):
                return venue
        return None

    def enrich(self, ev: Event) -> Event:
        venue = self.match_venue(ev)
        if venue is not None:
            ev.venue_id = venue.id
            ev.venue_name = ev.venue_name or venue.name
            if ev.indoor.value is None and venue.indoor is not None:
                ev.indoor = Indoor(value=venue.indoor, origin="venue")
            if ev.accessibility is None and venue.accessibility is not None:
                a = venue.accessibility
                if any(v is not None for v in (a.step_free, a.elevator,
                                                a.toilet_accessible, a.induction_loop)):
                    ev.accessibility = Accessibility(
                        step_free=a.step_free, elevator=a.elevator,
                        toilet_accessible=a.toilet_accessible,
                        induction_loop=a.induction_loop,
                        origin="venue", source_url=a.source_url,
                    )
            if ev.geo is None and venue.geo is not None:
                ev.geo = Geo(lat=venue.geo.lat, lng=venue.geo.lng, origin="venue")

        if ev.geo is None:
            address = ev.address or (venue.address if venue else None)
            if address:
                hit = self._geocoder.geocode(address)
                if hit:
                    ev.geo = Geo(lat=hit[0], lng=hit[1], origin="derived")
        # TODO: dzielnica z granic dzielnic (CKAN: granice-dzielnic-w-gdansku)
        return ev

    def enrich_venue(self, venue: Venue) -> Venue:
        if venue.geo is None and venue.address:
            hit = self._geocoder.geocode(venue.address)
            if hit:
                venue.geo = Geo(lat=hit[0], lng=hit[1], origin="derived")
        return venue
