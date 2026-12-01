"""Klient serwisu danych (data-service). Jedyne miejsce, przez które Mewa dostaje wydarzenia.

Serwis danych nie zna użytkowników: Mewa sama mówi, jakie poziomy widoczności pokazać
(`Viewer.allowed()`), a serwis danych tylko filtruje.
"""

from __future__ import annotations

from datetime import date
from typing import Any, Iterable

import httpx
from fastapi import HTTPException, Request

from .contract import Event

PAGE = 500


class DataServiceError(HTTPException):
    """Błąd po stronie serwisu danych, przekazywany dalej jako odpowiedź HTTP."""


class DataService:
    def __init__(self, base_url: str, ingest_key: str, transport: httpx.BaseTransport | None = None):
        self._c = httpx.Client(base_url=base_url, timeout=20, transport=transport)
        self._ingest_key = ingest_key
        self._districts: list[dict] | None = None

    # --- niskopoziomowo -------------------------------------------------------------

    def _call(self, method: str, path: str, **kw) -> Any:
        try:
            r = self._c.request(method, path, **kw)
        except httpx.TransportError as exc:
            raise DataServiceError(502, f"Serwis danych niedostępny: {exc}") from exc
        if r.status_code >= 400:
            try:
                detail = r.json().get("detail", r.text)
            except ValueError:
                detail = r.text
            raise DataServiceError(r.status_code if r.status_code < 500 else 502, detail)
        return r.json()

    def get(self, path: str, params: Iterable[tuple[str, Any]] | dict | None = None) -> Any:
        """Przekazanie zapytania 1:1 (proxy dla frontendu)."""
        return self._call("GET", path, params=params)

    # --- wydarzenia -----------------------------------------------------------------

    def events_for_day(self, day: date, visibility: list[str]) -> list[Event]:
        out: list[Event] = []
        offset = 0
        while True:
            params = [("date", day.isoformat()), ("limit", PAGE), ("offset", offset)]
            params += [("visibility", v) for v in visibility]
            page = self._call("GET", "/events", params=params)
            out += [Event.model_validate(e) for e in page["items"]]
            offset += PAGE
            if offset >= page["count"]:
                return out

    def ingest(self, payload: dict) -> Event:
        data = self._call("POST", "/ingest/events", json=payload,
                          headers={"X-Ingest-Key": self._ingest_key})
        return Event.model_validate(data)

    # --- geografia ------------------------------------------------------------------

    def districts(self) -> list[dict]:
        if self._districts is None:
            self._districts = self._call("GET", "/districts")
        return self._districts

    def locate(self, lat: float, lng: float) -> str | None:
        return self._call("GET", "/districts/locate", params={"lat": lat, "lng": lng})["district"]

    def close(self) -> None:
        self._c.close()


def get_data(request: Request) -> DataService:
    """Zależność FastAPI: klient serwisu danych z `app.state`."""
    return request.app.state.data
