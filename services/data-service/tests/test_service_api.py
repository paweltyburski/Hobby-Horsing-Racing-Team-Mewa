"""Kontrakt serwisu danych dla innych serwisów: dzielnice, widoczność, dosyłanie wydarzeń."""

from __future__ import annotations

from dataclasses import replace
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from data_service.api import create_app
from data_service.geo import district_of, mentions_other_city
from data_service.timeutil import today_local

KEY = {"X-Ingest-Key": "dev-ingest-key"}


@pytest.fixture
def client(settings):
    with TestClient(create_app(replace(settings, ingest_key="dev-ingest-key"))) as c:
        yield c


def organizer_event(**kw) -> dict:
    day = (today_local() + timedelta(days=1)).isoformat()
    body = {
        "source": {"name": "organizator", "display_name": "Pub Pod Politechniką (organizator)"},
        "url": "https://example.test/fb", "title": "Wieczór planszówek",
        "start_date": day, "start_time": "19:00", "organizer": "Pub Pod Politechniką",
        "lat": 54.3717, "lng": 18.6197, "price_raw": "bezpłatne (wg organizatora)",
        "visibility": "students",
    }
    return body | kw


# --- geografia ------------------------------------------------------------------------

def test_district_of_gdansk_and_outside():
    assert district_of(54.3485, 18.6533) == "Śródmieście"  # Neptun
    assert district_of(54.3717, 18.6197) == "Wrzeszcz Górny"  # Politechnika
    assert district_of(54.4416, 18.5601) is None  # Sopot
    assert district_of(54.5189, 18.5305) is None  # Gdynia


def test_mentions_other_city():
    assert mentions_other_city("al. Niepodległości 737, Sopot")
    assert not mentions_other_city("Długa 46")


def test_districts_endpoints(client):
    names = [d["name"] for d in client.get("/districts").json()]
    assert "Śródmieście" in names and names == sorted(names)
    assert client.get("/districts/locate", params={"lat": 54.3485, "lng": 18.6533}).json() == {"district": "Śródmieście"}
    assert client.get("/districts/locate", params={"lat": 54.4416, "lng": 18.5601}).json() == {"district": None}


# --- dosyłanie i widoczność -----------------------------------------------------------

def test_ingest_requires_key(client):
    assert client.post("/ingest/events", json=organizer_event()).status_code == 401
    assert client.post("/ingest/events", json=organizer_event(), headers={"X-Ingest-Key": "zly"}).status_code == 401


def test_ingest_runs_pipeline(client):
    r = client.post("/ingest/events", json=organizer_event(), headers=KEY)
    assert r.status_code == 201, r.text
    ev = r.json()
    assert ev["id"].startswith("organizator:")
    assert ev["added_by"] == "organizator" and ev["visibility"] == "students"
    assert ev["district"] == "Wrzeszcz Górny"  # wyliczone przez pipeline
    assert ev["price"]["kind"] == "free"
    assert ev["sources"][0]["url"] == "https://example.test/fb"


def test_ingest_rejects_outside_gdansk_and_past(client):
    sopot = organizer_event(lat=54.4416, lng=18.5601)
    assert client.post("/ingest/events", json=sopot, headers=KEY).status_code == 400
    past = organizer_event(start_date=(today_local() - timedelta(days=3)).isoformat())
    assert client.post("/ingest/events", json=past, headers=KEY).status_code == 400


def test_visibility_is_chosen_by_caller(client):
    ev = client.post("/ingest/events", json=organizer_event(), headers=KEY).json()
    day = ev["start_date"]
    public = {e["id"] for e in client.get("/events", params={"date": day}).json()["items"]}
    assert ev["id"] not in public  # domyślnie tylko publiczne
    both = client.get("/events", params=[("date", day), ("visibility", "public"), ("visibility", "students")]).json()
    assert ev["id"] in {e["id"] for e in both["items"]}
    assert client.get(f"/events/{ev['id']}").status_code == 404
    assert client.get(f"/events/{ev['id']}", params={"visibility": "students"}).status_code == 200
