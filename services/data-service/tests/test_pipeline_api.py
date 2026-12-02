"""Pełna ścieżka: adapter UG (na fixture, bez sieci) → pipeline → SQLite → REST API."""

from __future__ import annotations

import httpx
import pytest
from fastapi.testclient import TestClient

from data_service import db
from data_service.adapters.ug import UgAdapter
from data_service.api import create_app
from data_service.http import HttpClient
from data_service.pipeline.run import run_source
from tests.conftest import FIXTURES, TODAY


def fixture_transport() -> httpx.MockTransport:
    body = (FIXTURES / "ug" / "events.json").read_bytes()

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.host == "ug.edu.pl"
        return httpx.Response(200, content=body,
                              headers={"content-type": "application/vnd.api+json"})

    return httpx.MockTransport(handler)


@pytest.fixture
def loaded(settings):
    conn = db.connect(settings.db_path)
    http = HttpClient("test", 0, transport=fixture_transport())
    result = run_source(UgAdapter(), conn, settings, http=http, today=TODAY)
    conn.close()
    return result


@pytest.fixture
def client(settings, loaded):
    with TestClient(create_app(settings)) as c:
        yield c


def test_run_result(loaded):
    assert loaded.status == "ok"
    assert loaded.pages == 1
    assert loaded.records == 6  # 7 terminów, 1 (25.11) już minął
    assert loaded.skipped == 1


def test_events_for_day(client):
    r = client.get("/events", params={"date": "2026-12-04"})
    assert r.status_code == 200
    body = r.json()
    titles = [e["title"] for e in body["items"]]
    assert any("Republika zaimków" in t for t in titles)
    assert any("Nieikony" in t for t in titles)  # wystawa trwa do 14.12


def test_event_contract_has_source_and_no_invented_price(client):
    ev = client.get("/events", params={"from": "2026-12-01", "to": "2026-12-31"}).json()["items"][0]
    assert ev["sources"][0]["url"].startswith("https://ug.edu.pl/")
    assert ev["price"]["kind"] == "unknown" and ev["price"]["min"] is None


def test_venue_match_gives_indoor(client):
    items = client.get("/events", params={"from": "2026-12-01", "to": "2026-12-31",
                                          "q": "Taranek"}).json()["items"]
    assert items[0]["venue_id"] == "ug-biblioteka"
    assert items[0]["indoor"] == {"value": True, "origin": "venue"}


def test_free_filter_excludes_unknown_price(client):
    r = client.get("/events", params={"from": "2026-12-01", "to": "2026-12-31", "free": "true"})
    assert r.json()["count"] == 0


def test_sources_endpoint(client):
    ug = next(s for s in client.get("/sources").json() if s["name"] == "ug")
    assert ug["last_run_status"] == "ok"
    assert ug["records"] == 6


def test_categories_and_venues(client):
    assert any(c["id"] == "muzyka" for c in client.get("/categories").json())
    assert client.get("/venues").json()["count"] >= 2
