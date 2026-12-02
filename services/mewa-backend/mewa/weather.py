"""Pogoda godzinowa dla Gdańska z Open-Meteo (bez klucza), z trybem symulacji deszczu na demo."""

from __future__ import annotations

import threading
import time as _time
from datetime import date as Date, date
from typing import Annotated

import httpx
from fastapi import APIRouter, Query
from pydantic import BaseModel, Field

from .util import today_local

router = APIRouter(tags=["pogoda"])

URL = "https://api.open-meteo.com/v1/forecast"
LAT, LNG = 54.352, 18.646  # Gdańsk, Śródmieście
RAIN_MM = 0.3  # od tej wartości godzinę traktujemy jako deszczową
SIM_HOURS = 3
_cache: dict[str, tuple[float, dict]] = {}
_lock = threading.Lock()  # równoległe /weather na zimnym cache: jedno pobranie, reszta czeka


class Hour(BaseModel):
    hour: int
    temperature_c: float | None
    precipitation_mm: float | None
    precipitation_probability: int | None
    rain: bool
    simulated: bool = False


class Weather(BaseModel):
    date: Date
    source: str = "Open-Meteo (open-meteo.com)"
    source_url: str = "https://open-meteo.com/"
    sunset: str | None = None
    hours: list[Hour]
    simulated_rain_from: int | None = Field(None, description="Godzina początku symulowanego deszczu (demo)")


HOURLY = "temperature_2m,precipitation,precipitation_probability"
FORECAST_DAYS = 16  # tyle dni prognozy Open-Meteo daje jednym zapytaniem
CACHE_S = 1800


def _get(params: dict) -> dict:
    r = httpx.get(URL, params={
        "latitude": LAT, "longitude": LNG, "timezone": "Europe/Warsaw",
        "hourly": HOURLY, "daily": "sunset", **params,
    }, timeout=15)
    r.raise_for_status()
    return r.json()


def _cached(key: str, params: dict) -> dict:
    with _lock:
        hit = _cache.get(key)
        if hit and _time.time() - hit[0] < CACHE_S:
            return hit[1]
        data = _get(params)
        _cache[key] = (_time.time(), data)
        return data


def _slice(data: dict, day: date) -> dict:
    """Z prognozy na wiele dni wycina jeden dzień (ten sam kształt co odpowiedź na jeden dzień)."""
    key = day.isoformat()
    h = data["hourly"]
    idx = [i for i, t in enumerate(h["time"]) if t.startswith(key)]
    if not idx:
        raise ValueError(f"brak prognozy na {key}")
    daily = data.get("daily", {})
    sunset = [s for t, s in zip(daily.get("time", []), daily.get("sunset", [])) if t == key]
    return {
        "hourly": {k: [v[i] for i in idx] for k, v in h.items()},
        "daily": {"time": [key], "sunset": sunset or [None]},
    }


def fetch_forecast(day: date) -> dict:
    """Prognoza na dzień. Najbliższe 16 dni pobieramy jednym zapytaniem i trzymamy w cache:
    pasek tygodnia (7 zapytań /weather) to wtedy jedno wywołanie Open-Meteo zamiast siedmiu."""
    today = today_local()
    if 0 <= (day - today).days < FORECAST_DAYS:
        window = _cached(f"window:{today.isoformat()}", {"forecast_days": FORECAST_DAYS})
        return _slice(window, day)
    key = day.isoformat()
    return _cached(key, {"start_date": key, "end_date": key})


def get_weather(day: date, simulate_rain: int | None = None) -> Weather:
    try:
        data = fetch_forecast(day)
        h = data["hourly"]
        hours = [
            Hour(
                hour=int(t[11:13]),
                temperature_c=h["temperature_2m"][i],
                precipitation_mm=h["precipitation"][i],
                precipitation_probability=h["precipitation_probability"][i],
                rain=(h["precipitation"][i] or 0) >= RAIN_MM,
            )
            for i, t in enumerate(h["time"])
        ]
        sunset = (data.get("daily", {}).get("sunset") or [None])[0]
    except (httpx.HTTPError, KeyError, ValueError):
        hours = [Hour(hour=i, temperature_c=None, precipitation_mm=None,
                      precipitation_probability=None, rain=False) for i in range(24)]
        sunset = None
    if simulate_rain is not None:
        for x in hours:
            if simulate_rain <= x.hour < simulate_rain + SIM_HOURS:
                x.rain, x.simulated, x.precipitation_mm = True, True, 2.5
    return Weather(date=day, sunset=sunset[11:16] if sunset else None, hours=hours,
                   simulated_rain_from=simulate_rain)


@router.get("/weather", response_model=Weather)
def weather(
    date_: Annotated[date | None, Query(alias="date")] = None,
    simulate_rain: Annotated[int | None, Query(ge=0, le=23, description="Symuluj deszcz od tej godziny (demo)")] = None,
) -> Weather:
    return get_weather(date_ or today_local(), simulate_rain)
