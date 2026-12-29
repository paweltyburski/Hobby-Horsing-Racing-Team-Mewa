"""Dojazd komunikacją miejską przez Transitous (MOTIS, dane GTFS ZTM Gdańsk), bez klucza.

`estimate()` to szybki szacunek do wyboru wydarzeń; `route()` pyta Transitous o prawdziwe
połączenie dla wybranego odcinka. Gdy Transitous nie odpowie, zostaje szacunek z oznaczeniem.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta

import httpx

from .util import TZ, haversine_km

URL = "https://api.transitous.org/api/v1/plan"
WALK_KMH = 4.5
WALK_MAX_KM = 1.2  # do tej odległości idziemy pieszo
DETOUR = 1.35  # ulice nie są w linii prostej
_cache: dict[tuple, "Leg"] = {}
UA = {"User-Agent": "mewa-hackathon/0.1 (BEST Coding Marathon Gdansk; https://github.com/paweltyburski/Hobby-Horsing-Racing-Team-Mewa)"}

# Ceny biletów ZTM Gdańsk (bilet 75-minutowy). Źródło: https://ztm.gda.pl/bilety/bilety-jednorazowe,a,3019 (cennik od 3.04.2023)
TICKET_PLN = 6.0
TICKET_REDUCED_PLN = 3.0
TICKET_SOURCE = "https://ztm.gda.pl/bilety/bilety-jednorazowe,a,3019"


@dataclass
class Step:
    mode: str  # WALK | TRAM | BUS | RAIL ...
    line: str | None
    from_name: str
    to_name: str
    depart: str  # HH:MM
    arrive: str


@dataclass
class Leg:
    mode: str  # "walk" | "transit"
    minutes: int
    depart: datetime
    arrive: datetime
    distance_km: float
    steps: list[Step] = field(default_factory=list)
    estimated: bool = True  # True = szacunek, nie rozkład
    summary: str = ""
    transfers: int | None = None  # None = nie wiemy (szacunek)

    @property
    def needs_ticket(self) -> bool:
        return self.mode == "transit"


def estimate_minutes(lat1: float, lng1: float, lat2: float, lng2: float) -> tuple[str, int, float]:
    km = haversine_km(lat1, lng1, lat2, lng2) * DETOUR
    if km <= WALK_MAX_KM:
        return "walk", max(2, round(km / WALK_KMH * 60)), km
    # dojście + czekanie + jazda (ok. 18 km/h średnio z przystankami)
    return "transit", round(10 + km / 18 * 60), km


def estimate(lat1, lng1, lat2, lng2, depart: datetime) -> Leg:
    mode, minutes, km = estimate_minutes(lat1, lng1, lat2, lng2)
    label = "pieszo" if mode == "walk" else "komunikacją miejską"
    return Leg(mode=mode, minutes=minutes, depart=depart, arrive=depart + timedelta(minutes=minutes),
               distance_km=round(km, 2), estimated=True,
               summary=f"ok. {minutes} min {label} (szacunek)")


def estimate_arrive_by(lat1, lng1, lat2, lng2, arrive_by: datetime) -> Leg:
    """Szybki szacunek bez zapytań do sieci (np. dla asystenta głosowego)."""
    mode, minutes, km = estimate_minutes(lat1, lng1, lat2, lng2)
    leg = estimate(lat1, lng1, lat2, lng2, arrive_by - timedelta(minutes=minutes))
    if mode == "walk":
        leg.transfers = 0
    return leg


def _hhmm(iso: str) -> str:
    return datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(TZ).strftime("%H:%M")


def route(lat1, lng1, lat2, lng2, arrive_by: datetime, max_transfers: int = 2) -> Leg:
    """Połączenie, które dowozi przed `arrive_by`. Pieszo, gdy blisko.
    `max_transfers=0`: tylko połączenia bez przesiadek (gdy brak – szacunek z `transfers=None`)."""
    mode, minutes, km = estimate_minutes(lat1, lng1, lat2, lng2)
    if mode == "walk":
        dep = arrive_by - timedelta(minutes=minutes)
        return Leg(mode="walk", minutes=minutes, depart=dep, arrive=arrive_by, distance_km=round(km, 2),
                   estimated=True, summary=f"{minutes} min pieszo ({km:.1f} km)", transfers=0)
    key = (round(lat1, 4), round(lng1, 4), round(lat2, 4), round(lng2, 4), arrive_by.isoformat(), max_transfers)
    if key in _cache:
        return _cache[key]
    try:
        r = httpx.get(URL, params={
            "fromPlace": f"{lat1},{lng1}", "toPlace": f"{lat2},{lng2}",
            "time": arrive_by.isoformat(), "arriveBy": "true",
            "maxTransfers": max(1, max_transfers),  # 0 zwraca pustą listę; połączenia bezpośrednie wybieramy niżej
            "transitModes": "TRAM,BUS",  # bilet ZTM nie obejmuje SKM/PKM
        }, headers=UA, timeout=8)
        r.raise_for_status()
        its = [i for i in r.json().get("itineraries", [])
               if i.get("legs") and i.get("transfers", 0) <= max_transfers]
        if not its:
            raise ValueError("brak połączeń")
        # najpóźniejszy odjazd, który zdąży; przy remisie mniej przesiadek
        its.sort(key=lambda i: (i["startTime"], -i.get("transfers", 0)), reverse=True)
        it = its[0]
        steps = [Step(mode=l["mode"], line=l.get("routeShortName"),
                      from_name=l["from"]["name"].replace("START", "start"),
                      to_name=l["to"]["name"].replace("END", "cel"),
                      depart=_hhmm(l["startTime"]), arrive=_hhmm(l["endTime"]))
                 for l in it["legs"]]
        dep = datetime.fromisoformat(it["startTime"].replace("Z", "+00:00")).astimezone(TZ)
        arr = datetime.fromisoformat(it["endTime"].replace("Z", "+00:00")).astimezone(TZ)
        rides = [s for s in steps if s.mode != "WALK"]
        if not rides:
            leg_mode, summary = "walk", f"{round(it['duration'] / 60)} min pieszo"
        else:
            leg_mode = "transit"
            first = rides[0]
            lines = ", ".join(f"{s.mode.lower().replace('tram', 'tramwaj').replace('bus', 'autobus')} {s.line}" for s in rides if s.line)
            summary = f"{lines}: {first.from_name} {first.depart} → {rides[-1].to_name} {rides[-1].arrive}"
        leg = Leg(mode=leg_mode, minutes=round(it["duration"] / 60), depart=dep, arrive=arr,
                  distance_km=round(km, 2), steps=steps, estimated=False, summary=summary,
                  transfers=max(0, len(rides) - 1))
    except (httpx.HTTPError, ValueError, KeyError):
        # szacunku nie zapamiętujemy: chwilowy błąd (np. 429) nie może zostać do końca życia procesu
        return estimate(lat1, lng1, lat2, lng2, arrive_by - timedelta(minutes=minutes))
    _cache[key] = leg
    return leg
