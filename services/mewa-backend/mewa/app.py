"""Mewa API – jedyny backend, z którym rozmawia frontend (port 8000).

- własne funkcje: plan dnia, pogoda, konto i widoczność, wydarzenia organizatorów, punkty na mapie,
- dane o wydarzeniach: przekazywane z serwisu danych (data-service, domyślnie port 8001).
  Przy `/events` Mewa dokłada widoczność wynikającą z konta użytkownika.
"""

from __future__ import annotations

import threading
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from .config import Settings  # najpierw: wczytuje .env, zanim inne moduły czytają zmienne

from . import accounts, auth, landmarks, organizer, planner, tools, weather  # noqa: E402
from .auth import Viewer, get_viewer  # noqa: E402
from .contract import Event, EventList
from .datasource import DataService, get_data
from .users import UserStore
from .util import today_local

Data = Annotated[DataService, Depends(get_data)]
ViewerDep = Annotated[Viewer, Depends(get_viewer)]


def _forward(request: Request, drop: set[str] = frozenset()) -> list[tuple[str, str]]:
    return [(k, v) for k, v in request.query_params.multi_items() if k not in drop]


def create_app(settings: Settings | None = None, data: DataService | None = None,
               users: UserStore | None = None) -> FastAPI:
    settings = settings or Settings.from_env()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.users.seed_demo()
        # pogoda do cache od razu, żeby pierwsze pytanie do asystenta nie czekało na Open-Meteo
        threading.Thread(target=lambda: weather.get_weather(today_local()), daemon=True).start()
        yield
        app.state.data.close()
        app.state.users.close()

    app = FastAPI(
        title="Mewa API",
        version="0.2.0",
        description="Backend aplikacji Mewa. Wydarzenia pochodzą z serwisu danych (data-service); "
        "`null` w dowolnym polu = brak danych w źródle.",
        lifespan=lifespan,
    )
    app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
    app.state.settings = settings
    app.state.data = data or DataService(settings.data_service_url, settings.ingest_key)
    app.state.users = users or UserStore.default()

    for r in (auth.router, accounts.router, organizer.router, weather.router, landmarks.router, planner.router, tools.router):
        app.include_router(r)

    @app.get("/health")
    def health(data: Data) -> dict:
        try:
            data_status = data.get("/health").get("status", "?")
        except Exception:  # noqa: BLE001 – health ma odpowiedzieć zawsze
            data_status = "unreachable"
        return {"status": "ok", "data_service": data_status}

    # --- dane z serwisu danych (proxy) ----------------------------------------------

    @app.get("/events", response_model=EventList, tags=["dane"])
    def events(request: Request, data: Data, viewer: ViewerDep) -> EventList:
        """Jak `GET /events` serwisu danych (te same parametry) + widoczność wg konta."""
        params = _forward(request, drop={"visibility"}) + [("visibility", v) for v in viewer.allowed()]
        return EventList.model_validate(data.get("/events", params))

    @app.get("/events/{event_id}", response_model=Event, tags=["dane"])
    def event(event_id: str, data: Data, viewer: ViewerDep) -> Event:
        return Event.model_validate(data.get(f"/events/{event_id}", [("visibility", v) for v in viewer.allowed()]))

    @app.get("/sources", tags=["dane"])
    def sources(data: Data) -> list[dict]:
        return data.get("/sources")

    @app.get("/categories", tags=["dane"])
    def categories(data: Data) -> list[dict]:
        return data.get("/categories")

    @app.get("/venues", tags=["dane"])
    def venues(request: Request, data: Data) -> dict:
        return data.get("/venues", _forward(request))

    @app.get("/districts", tags=["mapa"])
    def districts(data: Data) -> list[dict]:
        """Dzielnice Gdańska z punktem środkowym (do wyboru „skąd ruszasz”)."""
        return data.districts()

    return app
