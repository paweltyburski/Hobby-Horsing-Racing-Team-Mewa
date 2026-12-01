"""Atrapa serwisu danych i fabryka wydarzeń do testów (bez bazy i sieci)."""

from __future__ import annotations

from datetime import date, datetime, time

from fastapi import HTTPException

from mewa.contract import Accessibility, Event, Geo, Indoor, Price, SourceRef
from mewa.util import TZ

DAY = date(2026, 12, 2)
NOW = datetime(2026, 12, 1, 12, tzinfo=TZ)

DISTRICTS = [
    {"name": "Orunia - Święty Wojciech - Lipce", "lat": 54.3247, "lng": 18.6286},
    {"name": "Piecki-Migowo", "lat": 54.3593, "lng": 18.5730},
    {"name": "Wrzeszcz Górny", "lat": 54.3717, "lng": 18.6197},
    {"name": "Zaspa-Młyniec", "lat": 54.3929, "lng": 18.5918},
    {"name": "Śródmieście", "lat": 54.3485, "lng": 18.6533},
]


def make_event(eid: str, title: str, hh: int | None, lat: float, lng: float, *, price: float | None = 0.0,
               indoor=None, visibility="public", end_h: int | None = None, district="Śródmieście",
               category="muzyka", accessibility: Accessibility | None = None, day: date = DAY,
               end_date: date | None = None, price_kind: str | None = None, description: str | None = None,
               audience: str | None = None) -> Event:
    start = datetime.combine(day, time(hh, 0), tzinfo=TZ) if hh is not None else None
    if price is None:
        pr = Price(kind=price_kind or "unknown")
    elif price == 0:
        pr = Price(kind="free", min=0, max=0)
    else:
        pr = Price(kind="paid", min=price, max=price)
    return Event(
        id=f"test:{eid}", title=title, start_date=day, start=start, end_date=end_date,
        end=datetime.combine(end_date or day, time(end_h, 0), tzinfo=TZ) if end_h else None,
        all_day=start is None, venue_name="Miejsce", address="ul. Testowa 1",
        geo=Geo(lat=lat, lng=lng, origin="source"), district=district, price=pr,
        category=category, category_origin="source",
        indoor=Indoor(value=indoor, origin="source" if indoor is not None else None),
        accessibility=accessibility, visibility=visibility, description_short=description,
        audience_raw=audience,
        sources=[SourceRef(name="test", display_name="Test", url=f"https://example.test/{eid}", fetched_at=NOW)],
    )


class FakeData:
    """Atrapa `DataService`: te same metody, dane w pamięci."""

    def __init__(self, events: list[Event]):
        self.events = events
        self.ingested: list[dict] = []

    def _on_day(self, e: Event, day: date) -> bool:
        return e.start_date <= day <= (e.end_date or e.start_date)

    def events_for_day(self, day, visibility):
        return [e for e in self.events if self._on_day(e, day) and e.visibility in visibility]

    def get(self, path, params=None):
        params = list(params.items()) if isinstance(params, dict) else list(params or [])
        if path == "/events":
            vis = [v for k, v in params if k == "visibility"] or ["public"]
            items = [e.model_dump(mode="json") for e in self.events if e.visibility in vis]
            return {"count": len(items), "items": items}
        if path.startswith("/events/"):
            ev = next((e for e in self.events if e.id == path.split("/", 2)[2] and e.visibility == "public"), None)
            if ev is None:
                raise HTTPException(404, "Nie ma takiego wydarzenia")
            return ev.model_dump(mode="json")
        if path == "/health":
            return {"status": "ok"}
        raise HTTPException(404, path)

    def districts(self):
        return DISTRICTS

    def locate(self, lat, lng):
        return None if lat > 54.42 else "Śródmieście"  # na północ od Oliwy: Sopot

    def ingest(self, payload):
        if self.locate(payload["lat"], payload["lng"]) is None:
            raise HTTPException(400, "Miejsce poza Gdańskiem")
        self.ingested.append(payload)
        return make_event("org", payload["title"], 20, payload["lat"], payload["lng"],
                          visibility=payload["visibility"]).model_copy(update={"added_by": "organizator"})

    def close(self):
        pass


def forecast(rain_from: int | None = None) -> dict:
    """Odpowiedź Open-Meteo na jeden dzień; deszcz od podanej godziny."""
    hours = range(24)
    return {
        "hourly": {
            "time": [f"2026-12-02T{h:02d}:00" for h in hours],
            "temperature_2m": [3.0] * 24,
            "precipitation": [1.2 if rain_from is not None and h >= rain_from else 0.0 for h in hours],
            "precipitation_probability": [80 if rain_from is not None and h >= rain_from else 5 for h in hours],
        },
        "daily": {"sunset": ["2026-12-02T15:30"]},
    }
