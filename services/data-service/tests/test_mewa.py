"""Funkcje Mewy: granice Gdańska, konto studenta, widoczność, wydarzenia organizatorów, plan dnia."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta

import pytest
from fastapi.testclient import TestClient

from data_service import db
from data_service.api import create_app
from data_service.geo import district_of, mentions_other_city
from data_service.mewa import planner, transit, weather
from data_service.mewa.auth import Viewer
from data_service.models import Event, Geo, Indoor, Price, SourceRef
from data_service.pipeline.dedup import dedup_key
from data_service.timeutil import TZ, now_utc

DAY = date(2026, 12, 2)


# --- granice --------------------------------------------------------------------------

def test_district_of_gdansk_and_outside():
    assert district_of(54.3485, 18.6533) == "Śródmieście"  # Neptun
    assert district_of(54.3717, 18.6197) == "Wrzeszcz Górny"  # Politechnika
    assert district_of(54.4416, 18.5601) is None  # Sopot
    assert district_of(54.5189, 18.5305) is None  # Gdynia


def test_mentions_other_city():
    assert mentions_other_city("al. Niepodległości 737, Sopot")
    assert not mentions_other_city("Długa 46")


# --- pomocnicze -----------------------------------------------------------------------

def make_event(eid: str, title: str, hh: int, lat: float, lng: float, *, price=0.0, indoor=None,
               visibility="public", end_h: int | None = None) -> Event:
    start = datetime.combine(DAY, time(hh, 0), tzinfo=TZ)
    return Event(
        id=f"test:{eid}", title=title, start_date=DAY, start=start,
        end=datetime.combine(DAY, time(end_h, 0), tzinfo=TZ) if end_h else None, all_day=False,
        venue_name="Miejsce", address="ul. Testowa 1", geo=Geo(lat=lat, lng=lng, origin="source"),
        district=district_of(lat, lng),
        price=Price(kind="free", min=0, max=0) if price == 0 else Price(kind="paid", min=price, max=price),
        category="muzyka", category_origin="source", indoor=Indoor(value=indoor, origin="source" if indoor is not None else None),
        visibility=visibility,
        sources=[SourceRef(name="test", display_name="Test", url=f"https://example.test/{eid}", fetched_at=now_utc())],
    )


@pytest.fixture
def seeded(settings):
    conn = db.connect(settings.db_path)
    evs = [
        make_event("a", "Koncert w Śródmieściu", 13, 54.3485, 18.6533, end_h=14),
        make_event("b", "Warsztaty na Wrzeszczu", 16, 54.3717, 18.6197, price=20, indoor=True, end_h=17),
        make_event("c", "Wieczorny koncert jazz", 19, 54.3497, 18.6532, price=30, end_h=21),
        make_event("s", "Impreza tylko dla studentów", 21, 54.3717, 18.6197, visibility="students_verified"),
    ]
    for e in evs:
        db.upsert_event(conn, e, "test", dedup_key(e), now_utc())
    conn.commit()
    conn.close()
    return evs


@pytest.fixture
def client(settings, seeded, monkeypatch):
    # bez sieci: pogoda bez deszczu, dojazd szacunkiem
    monkeypatch.setattr(weather, "fetch_forecast", lambda day: (_ for _ in ()).throw(ValueError("offline")))
    monkeypatch.setattr(transit, "route", lambda a, b, c, d, arrive_by: transit.estimate(
        a, b, c, d, arrive_by - timedelta(minutes=transit.estimate_minutes(a, b, c, d)[1])))
    with TestClient(create_app(settings)) as c:
        yield c


# --- konto i widoczność ---------------------------------------------------------------

def test_viewer_visibility_rules():
    anon, declared, verified = Viewer(), Viewer(student=True), Viewer(student=True, student_verified=True)
    assert anon.can_see("public") and not anon.can_see("students")
    assert declared.can_see("students") and not declared.can_see("students_verified")
    assert verified.can_see("students_verified")


def test_hidden_event_only_for_verified_students(client):
    ids = {e["id"] for e in client.get("/events", params={"date": DAY.isoformat()}).json()["items"]}
    assert "test:s" not in ids
    start = client.post("/auth/student/start", json={"email": "s123456@student.pg.edu.pl"}).json()
    assert start["demo_code"]
    tok = client.post("/auth/student/verify", json={"email": "s123456@student.pg.edu.pl", "code": start["demo_code"]}).json()["token"]
    ids = {e["id"] for e in client.get("/events", params={"date": DAY.isoformat()},
                                       headers={"Authorization": f"Bearer {tok}"}).json()["items"]}
    assert "test:s" in ids


def test_student_domain_rejected(client):
    assert client.post("/auth/student/start", json={"email": "ktos@gmail.com"}).status_code == 400


# --- organizator ----------------------------------------------------------------------

def test_organizer_event_requires_key_and_gdansk(client):
    body = {"organizer": "Pub", "title": "Impreza", "date": DAY.isoformat(), "start_time": "20:00",
            "lat": 54.3717, "lng": 18.6197, "url": "https://example.test/fb", "visibility": "students", "price_pln": 0}
    assert client.post("/organizer/events", json=body).status_code == 401
    r = client.post("/organizer/events", json=body, headers={"X-Organizer-Key": "demo"})
    assert r.status_code == 201
    ev = r.json()
    assert ev["added_by"] == "organizator" and ev["sources"][0]["url"] == "https://example.test/fb"
    sopot = {**body, "lat": 54.4416, "lng": 18.5601}
    assert client.post("/organizer/events", json=sopot, headers={"X-Organizer-Key": "demo"}).status_code == 400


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
