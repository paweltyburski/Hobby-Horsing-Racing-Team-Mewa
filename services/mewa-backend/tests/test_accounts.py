"""Konta: rejestracja, logowanie, reset hasła, profil, filtry z preferencji, status studenta."""

from __future__ import annotations

import sqlite3

import pytest
from fastapi.testclient import TestClient

from fakes import DAY, FakeData, forecast, make_event
from mewa import accounts, weather
from mewa.app import create_app
from mewa.config import Settings
from mewa.users import DEMO_PASSWORD, UserStore

EVENTS = [
    make_event("pub", "Koncert", 18, 54.3485, 18.6533),
    make_event("stud", "Impreza studencka", 21, 54.3717, 18.6197, visibility="students"),
    make_event("ver", "Tylko zweryfikowani", 22, 54.3717, 18.6197, visibility="students_verified"),
]


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(weather, "fetch_forecast", lambda day: forecast(None))
    accounts._fails.clear()
    app = create_app(Settings("http://data.invalid", "k"), data=FakeData(list(EVENTS)), users=UserStore(":memory:"))
    with TestClient(app) as c:
        yield c


def register(client, email="ania@example.com", password="tajne-haslo", **kw):
    r = client.post("/auth/register", json={"email": email, "password": password, "name": "Ania", **kw})
    assert r.status_code == 201, r.text
    return r.json()


def auth(token):
    return {"Authorization": f"Bearer {token}"}


# --- rejestracja i logowanie -------------------------------------------------------

def test_register_login_and_me(client):
    s = register(client, email=" Ania@Example.com ")
    assert s["user"]["email"] == "ania@example.com" and s["viewer"]["user_id"] == s["user"]["user_id"]
    assert client.get("/me", headers=auth(s["token"])).json()["name"] == "Ania"
    login = client.post("/auth/login", json={"email": "ANIA@example.com", "password": "tajne-haslo"})
    assert login.status_code == 200
    assert client.get("/auth/me", headers=auth(login.json()["token"])).json()["name"] == "Ania"


def test_register_rejects_duplicates_and_weak_password(client):
    register(client)
    assert client.post("/auth/register", json={"email": "ania@example.com", "password": "inne-haslo",
                                               "name": "Bea"}).status_code == 400
    assert client.post("/auth/register", json={"email": "b@example.com", "password": "krotkie",
                                               "name": "Bea"}).status_code == 422
    assert client.post("/auth/register", json={"email": "nie-mail", "password": "dlugie-haslo",
                                               "name": "Bea"}).status_code == 400


def test_login_wrong_password_and_lockout(client):
    register(client)
    for _ in range(accounts.MAX_FAILS):
        assert client.post("/auth/login", json={"email": "ania@example.com", "password": "zle"}).status_code == 401
    r = client.post("/auth/login", json={"email": "ania@example.com", "password": "tajne-haslo"})
    assert r.status_code == 429


def test_me_requires_login(client):
    assert client.get("/me").status_code == 401
    assert client.get("/me", headers=auth("smieci")).status_code == 401


def test_demo_personas_can_log_in_and_share_account_with_phone(client):
    s = client.post("/auth/login", json={"email": "krystyna@mewa.demo", "password": DEMO_PASSWORD}).json()
    assert s["user"]["has_pin"] and s["user"]["preferences"]["step_free"]
    # to samo konto widzi agent telefoniczny (PIN 4821)
    out = client.post("/api/tools/manage-schedule", json={"action": "check_slots", "user_pin": "4821",
                                                          "date": DAY.isoformat()}).json()
    assert out["user_name"] == s["user"]["name"]


# --- hasło ---------------------------------------------------------------------------

def test_password_reset_flow_logs_out_everywhere(client):
    old = register(client)["token"]
    r = client.post("/auth/password/forgot", json={"email": "ania@example.com"}).json()
    assert r["demo_reset_token"]
    # nieznany e-mail: ta sama odpowiedź, bez tokenu
    other = client.post("/auth/password/forgot", json={"email": "nikt@example.com"}).json()
    assert other["message"] == r["message"] and other["demo_reset_token"] is None

    s = client.post("/auth/password/reset", json={"token": r["demo_reset_token"], "new_password": "nowe-haslo-1"})
    assert s.status_code == 200
    assert client.get("/me", headers=auth(old)).status_code == 401  # stary token nieważny
    assert client.get("/me", headers=auth(s.json()["token"])).status_code == 200
    # token jednorazowy
    again = client.post("/auth/password/reset", json={"token": r["demo_reset_token"], "new_password": "inne-haslo-2"})
    assert again.status_code == 400
    assert client.post("/auth/login", json={"email": "ania@example.com", "password": "nowe-haslo-1"}).status_code == 200


def test_change_password_needs_current(client):
    t = register(client)["token"]
    bad = client.put("/me/password", headers=auth(t), json={"current_password": "zle", "new_password": "nowe-haslo"})
    assert bad.status_code == 400
    ok = client.put("/me/password", headers=auth(t), json={"current_password": "tajne-haslo", "new_password": "nowe-haslo"})
    assert ok.status_code == 200
    assert client.get("/me", headers=auth(t)).status_code == 401
    assert client.get("/me", headers=auth(ok.json()["token"])).status_code == 200


# --- profil i filtry -----------------------------------------------------------------

def test_profile_update_and_validation(client):
    t = register(client)["token"]
    r = client.patch("/me", headers=auth(t), json={"name": "Anna", "phone_number": "500 111 222",
                                                   "preferences": {"home_district": "Orunia", "interests": ["Muzyka"]}})
    assert r.status_code == 200, r.text
    u = r.json()
    assert u["name"] == "Anna" and u["phone_number"] == "+48500111222"
    assert u["preferences"]["interests"] == ["muzyka"]
    assert client.patch("/me", headers=auth(t), json={"preferences": {"home_district": "Sopot"}}).status_code == 400
    assert client.patch("/me", headers=auth(t), json={"preferences": {"interests": ["golf"]}}).status_code == 400
    assert client.patch("/me", headers=auth(t), json={"preferences": {"time_from": "18:00", "time_to": "10:00"}}).status_code == 400
    # numer zajęty przez personę demo
    assert client.patch("/me", headers=auth(t), json={"phone_number": "+48500600700"}).status_code == 400


def test_filters_from_preferences(client):
    t = register(client, preferences={"home_district": "Wrzeszcz", "interests": ["muzyka", "teatr"],
                                      "max_price_pln": 30, "step_free": True, "max_distance_km": 3,
                                      "time_from": "16:00", "time_to": "22:00", "reduced_ticket": True})["token"]
    f = client.get("/me/filters", headers=auth(t)).json()
    assert f["app"] == {"only_free": False, "only_indoor": False, "only_accessible": True}
    q = f["events_query"]
    assert q["max_price"] == 30 and q["category"] == ["muzyka", "teatr"]
    assert (q["lat"], q["lng"], q["radius_km"], q["sort"]) == (54.3717, 18.6197, 3, "distance")
    p = f["plan"]
    assert p["district"] == "Wrzeszcz Górny" and p["from_time"] == "16:00" and p["accessible_first"]
    assert p["reduced_ticket"] and p["interests"] == ["muzyka", "teatr"]


def test_filters_skip_category_when_interest_has_none(client):
    t = register(client, preferences={"interests": ["muzyka", "rodzina"], "free_only": True})["token"]
    f = client.get("/me/filters", headers=auth(t)).json()
    assert "category" not in f["events_query"] and f["events_query"]["free"] is True
    assert f["plan"]["budget_pln"] == 0 and f["notes"]


def test_profile_options_public(client):
    o = client.get("/profile/options").json()
    assert {"muzyka", "rodzina"} <= {i["id"] for i in o["interests"]}
    assert "Śródmieście" in o["districts"]


def test_pin_and_delete_account(client):
    t = register(client)["token"]
    assert client.put("/me/pin", headers=auth(t), json={"pin": "4821"}).status_code == 400  # zajęty
    assert client.put("/me/pin", headers=auth(t), json={"pin": "7777"}).json()["has_pin"]
    assert client.request("DELETE", "/me", headers=auth(t), json={"password": "zle"}).status_code == 400
    assert client.request("DELETE", "/me", headers=auth(t), json={"password": "tajne-haslo"}).status_code == 204
    assert client.get("/me", headers=auth(t)).status_code == 401
    assert client.post("/auth/login", json={"email": "ania@example.com", "password": "tajne-haslo"}).status_code == 401


# --- status studenta ---------------------------------------------------------------

def ids(client, token):
    return {e["id"] for e in client.get("/events", headers=auth(token), params={"date": DAY.isoformat()}).json()["items"]}


def test_student_status_on_account_controls_visibility(client):
    t = register(client)["token"]
    assert client.get("/me/student", headers=auth(t)).json() == {
        "status": "none", "email_domain": None, "can_verify": True, "demo_mode": True}
    assert ids(client, t) == {"test:pub"}

    assert client.post("/me/student/declare", headers=auth(t)).json()["status"] == "declared"
    assert ids(client, t) == {"test:pub", "test:stud"}  # ten sam token, status czytany z konta

    code = client.post("/me/student/start", headers=auth(t), json={"email": "s1@student.pg.edu.pl"}).json()["demo_code"]
    v = client.post("/me/student/verify", headers=auth(t), json={"email": "s1@student.pg.edu.pl", "code": code}).json()
    assert v["status"] == "verified" and v["email_domain"] == "student.pg.edu.pl" and not v["can_verify"]
    assert ids(client, t) == {"test:pub", "test:stud", "test:ver"}
    assert client.post("/me/student/start", headers=auth(t), json={"email": "a@gmail.com"}).status_code == 400


def test_anonymous_student_tokens_still_work(client):
    tok = client.post("/auth/declare", json={"student": True}).json()["token"]
    assert ids(client, tok) == {"test:pub", "test:stud"}


# --- migracja bazy sprzed kont ------------------------------------------------------

def test_migrates_pin_only_database(tmp_path):
    path = tmp_path / "old.sqlite"
    con = sqlite3.connect(path)
    con.executescript("""
        CREATE TABLE users (user_id TEXT PRIMARY KEY, name TEXT NOT NULL, pin_hash TEXT NOT NULL UNIQUE,
            phone_number TEXT UNIQUE, preferences TEXT NOT NULL, created_at TEXT NOT NULL);
        INSERT INTO users VALUES ('usr_krystyna', 'Pani Krystyna', 'h', '+48500600700', '{"step_free": true}', '2026-12-01');
        INSERT INTO users VALUES ('usr_x', 'X', 'h2', NULL, '{}', '2026-12-01');
    """)
    con.commit()
    con.close()
    store = UserStore(path)
    store.seed_demo()
    assert store.get("usr_x").name == "X"
    assert store.authenticate("krystyna@mewa.demo", DEMO_PASSWORD).user_id == "usr_krystyna"
    store.close()
