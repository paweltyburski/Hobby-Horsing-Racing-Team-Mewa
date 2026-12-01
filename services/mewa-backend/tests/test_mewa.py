"""Funkcje Mewy: konto studenta, widoczność, wydarzenia organizatorów, plan dnia.

Serwis danych jest tu atrapą (FakeData): Mewa korzysta z niego wyłącznie przez `DataService`,
więc testy nie potrzebują bazy ani sieci.
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from mewa import planner, transit, weather
from mewa.app import create_app
from mewa.auth import Viewer
from mewa.config import Settings
from mewa.contract import Event, Geo, Indoor, Price, SourceRef
from mewa.organizer import OrganizerEventIn, to_ingest
from mewa.util import TZ

DAY = date(2026, 12, 2)
NOW = datetime(2026, 12, 1, 12, tzinfo=TZ)

DISTRICTS = [
    {"name": "Śródmieście", "lat": 54.3485, "lng": 18.6533},
    {"name": "Wrzeszcz Górny", "lat": 54.3717, "lng": 18.6197},
]


def make_event(eid: str, title: str, hh: int, lat: float, lng: float, *, price=0.0, indoor=None,
               visibility="public", end_h: int | None = None) -> Event:
    start = datetime.combine(DAY, time(hh, 0), tzinfo=TZ)
    return Event(
        id=f"test:{eid}", title=title, start_date=DAY, start=start,
        end=datetime.combine(DAY, time(end_h, 0), tzinfo=TZ) if end_h else None, all_day=False,
        venue_name="Miejsce", address="ul. Testowa 1", geo=Geo(lat=lat, lng=lng, origin="source"),
        district="Śródmieście",
        price=Price(kind="free", min=0, max=0) if price == 0 else Price(kind="paid", min=price, max=price),
        category="muzyka", category_origin="source",
        indoor=Indoor(value=indoor, origin="source" if indoor is not None else None),
        visibility=visibility,
        sources=[SourceRef(name="test", display_name="Test", url=f"https://example.test/{eid}", fetched_at=NOW)],
    )


class FakeData:
    """Atrapa `DataService`: te same metody, dane w pamięci."""

    def __init__(self, events: list[Event]):
        self.events = events
        self.ingested: list[dict] = []

    def events_for_day(self, day, visibility):
        return [e for e in self.events if e.start_date == day and e.visibility in visibility]

    def get(self, path, params=None):
        params = list(params.items()) if isinstance(params, dict) else list(params or [])
        if path == "/events":
            vis = [v for k, v in params if k == "visibility"] or ["public"]
            items = [e.model_dump(mode="json") for e in self.events if e.visibility in vis]
            return {"count": len(items), "items": items}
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


@pytest.fixture
def fake():
    return FakeData([
        make_event("a", "Koncert w Śródmieściu", 13, 54.3485, 18.6533, end_h=14),
        make_event("b", "Warsztaty na Wrzeszczu", 16, 54.3717, 18.6197, price=20, indoor=True, end_h=17),
        make_event("c", "Wieczorny koncert jazz", 19, 54.3497, 18.6532, price=30, end_h=21),
        make_event("s", "Impreza tylko dla studentów", 21, 54.3717, 18.6197, visibility="students_verified"),
    ])


@pytest.fixture
def client(fake, monkeypatch):
    # bez sieci: pogoda bez deszczu, dojazd szacunkiem
    monkeypatch.setattr(weather, "fetch_forecast", lambda day: (_ for _ in ()).throw(ValueError("offline")))
    monkeypatch.setattr(transit, "route", lambda a, b, c, d, arrive_by: transit.estimate(
        a, b, c, d, arrive_by - timedelta(minutes=transit.estimate_minutes(a, b, c, d)[1])))
    settings = Settings(data_service_url="http://data.invalid", ingest_key="k")
    with TestClient(create_app(settings, data=fake)) as c:
        yield c


# --- konto i widoczność ---------------------------------------------------------------

def test_viewer_visibility_rules():
    anon, declared, verified = Viewer(), Viewer(student=True), Viewer(student=True, student_verified=True)
    assert anon.can_see("public") and not anon.can_see("students")
    assert declared.can_see("students") and not declared.can_see("students_verified")
    assert verified.can_see("students_verified")
    assert anon.allowed() == ["public"]
    assert verified.allowed() == ["public", "students", "students_verified"]


def test_hidden_event_only_for_verified_students(client):
    ids = {e["id"] for e in client.get("/events", params={"date": DAY.isoformat()}).json()["items"]}
    assert "test:s" not in ids
    start = client.post("/auth/student/start", json={"email": "s123456@student.pg.edu.pl"}).json()
    assert start["demo_code"]
    tok = client.post("/auth/student/verify", json={"email": "s123456@student.pg.edu.pl", "code": start["demo_code"]}).json()["token"]
    ids = {e["id"] for e in client.get("/events", params={"date": DAY.isoformat()},
                                       headers={"Authorization": f"Bearer {tok}"}).json()["items"]}
    assert "test:s" in ids


def test_client_cannot_ask_for_hidden_visibility(client):
    r = client.get("/events", params=[("date", DAY.isoformat()), ("visibility", "students_verified")])
    assert "test:s" not in {e["id"] for e in r.json()["items"]}


def test_student_domain_rejected(client):
    assert client.post("/auth/student/start", json={"email": "ktos@gmail.com"}).status_code == 400


def test_health_reports_data_service(client):
    assert client.get("/health").json() == {"status": "ok", "data_service": "ok"}


# --- organizator ----------------------------------------------------------------------

ORG = {"organizer": "Pub", "title": "Impreza", "date": DAY.isoformat(), "start_time": "20:00",
       "lat": 54.3717, "lng": 18.6197, "url": "https://example.test/fb", "visibility": "students", "price_pln": 0}


def test_organizer_event_requires_key_and_gdansk(client, fake):
    assert client.post("/organizer/events", json=ORG).status_code == 401
    r = client.post("/organizer/events", json=ORG, headers={"X-Organizer-Key": "demo"})
    assert r.status_code == 201
    assert r.json()["added_by"] == "organizator"
    assert fake.ingested[0]["source"]["name"] == "organizator"
    sopot = {**ORG, "lat": 54.4416, "lng": 18.5601}
    assert client.post("/organizer/events", json=sopot, headers={"X-Organizer-Key": "demo"}).status_code == 400


def test_organizer_payload_price_text():
    assert to_ingest(OrganizerEventIn(**ORG))["price_raw"] == "bezpłatne (wg organizatora)"
    assert to_ingest(OrganizerEventIn(**{**ORG, "price_pln": 15}))["price_raw"] == "15 zł (wg organizatora)"
    assert to_ingest(OrganizerEventIn(**{**ORG, "price_pln": None}))["price_raw"] is None


# --- plan dnia ------------------------------------------------------------------------

def test_plan_orders_without_overlap_and_respects_budget(client):
    r = client.post("/plan", json={"district": "Wrzeszcz Górny", "date": DAY.isoformat(),
                                   "from_time": "12:00", "to_time": "22:00", "budget_pln": 35, "interests": ["muzyka"]})
    assert r.status_code == 200
    p = r.json()
    evs = [i for i in p["items"] if i["kind"] == "event"]
    assert evs, p
    times = [i["start"] for i in p["items"]]
    assert times == sorted(times)
    assert p["total_cost_pln"] <= 35
    assert all(i["event"]["id"] != "test:s" for i in evs)  # ukryte wydarzenie niewidoczne dla anonima


def test_plan_change_no_evening(client):
    p = client.post("/plan", json={"district": "Śródmieście", "date": DAY.isoformat(),
                                   "from_time": "12:00", "to_time": "22:00"}).json()
    q = client.post(f"/plan/{p['id']}/change", json={"command": "no_evening"}).json()
    assert all(i["start"] <= "18:00" for i in q["items"] if i["kind"] == "event")
    assert q["change_summary"]


def test_plan_rejects_start_outside_gdansk(client):
    r = client.post("/plan", json={"start": {"lat": 54.4416, "lng": 18.5601}, "date": DAY.isoformat()})
    assert r.status_code == 400


def test_plan_b_offers_indoor_alternative():
    c_out = planner.Cand(make_event("x", "Plener", 16, 54.35, 18.65), datetime.combine(DAY, time(16), tzinfo=TZ),
                         datetime.combine(DAY, time(17), tzinfo=TZ), False, 0.0, 1, 1.0)
    c_in = planner.Cand(make_event("y", "Pod dachem", 16, 54.36, 18.64, indoor=True), datetime.combine(DAY, time(16, 30), tzinfo=TZ),
                        datetime.combine(DAY, time(17, 30), tzinfo=TZ), False, 0.0, 1, 1.0)
    out = planner._plan_b([c_out, c_in], [c_out], {16})
    assert out and out[0].alternative.id == "test:y" and "deszcz" in out[0].reason


# --- dostępność i pogoda tygodniowa -------------------------------------------------

def test_accessible_field_passes_through_proxy(client, fake):
    from mewa.contract import Accessibility
    fake.events[0] = fake.events[0].model_copy(update={"accessibility": Accessibility(origin="source", step_free=True)})
    items = {e["id"]: e for e in client.get("/events", params={"date": DAY.isoformat()}).json()["items"]}
    assert items["test:a"]["accessible"] is True
    assert items["test:b"]["accessible"] is None


def test_week_of_weather_is_one_open_meteo_call(monkeypatch):
    calls = []
    today = date(2026, 12, 1)
    times = [f"{(today + timedelta(days=d)).isoformat()}T{h:02d}:00" for d in range(16) for h in range(24)]

    def fake_get(params):
        calls.append(params)
        return {
            "hourly": {"time": times, "temperature_2m": [float(i % 24) for i in range(len(times))],
                       "precipitation": [0.0] * len(times), "precipitation_probability": [0] * len(times)},
            "daily": {"time": [(today + timedelta(days=d)).isoformat() for d in range(16)],
                      "sunset": [f"{(today + timedelta(days=d)).isoformat()}T15:2{d % 10}" for d in range(16)]},
        }

    monkeypatch.setattr(weather, "_get", fake_get)
    monkeypatch.setattr(weather, "today_local", lambda: today)
    monkeypatch.setattr(weather, "_cache", {})
    week = [weather.get_weather(today + timedelta(days=d)) for d in range(7)]
    assert len(calls) == 1
    assert [len(w.hours) for w in week] == [24] * 7
    assert week[3].hours[10].temperature_c == 10.0 and week[3].sunset == "15:23"
