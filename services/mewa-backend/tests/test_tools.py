"""Narzędzia głosowe i terminarz – scenariusze ze specyfikacji (bez bazy wydarzeń i sieci)."""

from __future__ import annotations

import json
from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from fakes import DAY, FakeData, forecast, make_event
from mewa import planner, tools, transit, weather
from mewa.app import create_app
from mewa.config import Settings
from mewa.contract import Accessibility
from mewa.users import Preferences, UserStore, normalize_phone
from mewa.util import TZ

D = DAY.isoformat()
STEP_FREE = Accessibility(step_free=True, origin="venue", source_url="https://example.test/deklaracja")

EVENTS = [
    # Orunia (dla pani Krystyny)
    make_event("oru1", "Warsztaty ceramiczne dla seniorów", 17, 54.3250, 18.6290, district="Orunia - Święty Wojciech - Lipce",
               category="warsztaty", accessibility=STEP_FREE, indoor=True, end_h=19),
    make_event("oru2", "Spotkanie klubu książki", 18, 54.3240, 18.6280, district="Orunia - Święty Wojciech - Lipce",
               category="literatura", indoor=True),
    make_event("oru3", "Poranna gimnastyka", 9, 54.3245, 18.6285, district="Orunia - Święty Wojciech - Lipce", category="sport"),
    # Śródmieście
    make_event("bieg", "Wtorkowe bieganie nad Motławą", 18, 54.3475, 18.6552, category="sport",
               description="Wspólny trening biegowy na 5 km."),
    make_event("nord", "Nordic walking w parku", 10, 54.3480, 18.6540, category="sport"),
    make_event("jazz", "Koncert jazzowy", 20, 54.3490, 18.6530, price=40, end_h=22, indoor=True),
    make_event("unk", "Koncert bez ceny", 19, 54.3491, 18.6531, price=None),
    make_event("paid", "Spektakl", 19, 54.3492, 18.6532, price=None, price_kind="paid", category="teatr"),
    make_event("wyst", "Wystawa malarstwa", 12, 54.3493, 18.6533, category="wystawa", end_h=18,
               day=DAY - timedelta(days=10), end_date=DAY + timedelta(days=20), indoor=True),
    make_event("noh", "Jarmark świąteczny", None, 54.3494, 18.6534, category="inne"),
    make_event("dzieci", "Bajki dla dzieci", 11, 54.3600, 18.5740, district="Piecki-Migowo",
               category="teatr", audience="dla dzieci", indoor=True, accessibility=STEP_FREE),
    make_event("stud", "Impreza studencka", 21, 54.3717, 18.6197, visibility="students"),
]


@pytest.fixture
def fake():
    return FakeData(list(EVENTS))


@pytest.fixture
def client(fake, monkeypatch):
    monkeypatch.setattr(weather, "fetch_forecast", lambda day: forecast(None))
    monkeypatch.setattr(transit, "route", lambda a, b, c, d, arrive_by, max_transfers=2: transit.estimate(
        a, b, c, d, arrive_by - timedelta(minutes=transit.estimate_minutes(a, b, c, d)[1])))
    monkeypatch.setattr(tools, "today_local", lambda: DAY)
    monkeypatch.setattr(tools, "now", lambda: datetime.combine(DAY, datetime.min.time(), tzinfo=TZ) + timedelta(hours=8))
    with TestClient(create_app(Settings("http://data.invalid", "k"), data=fake, users=UserStore(":memory:"))) as c:
        yield c


def search(client, **body):
    r = client.post("/api/tools/search-events", json={"date": D, **body})
    assert r.status_code == 200
    return r.json()


# --- search-events ---------------------------------------------------------------------

def test_case1_free_running_events(client):
    out = search(client, query="bieg", category="sport", max_budget=0, limit=3)
    assert out["status"] == "success"
    assert [e["id"] for e in out["events"]] == ["test:bieg"]
    e = out["events"][0]
    assert e["when"] == "Dziś, 18:00 (koniec: brak danych)"
    assert e["price"] == "0 zł (wstęp wolny)"
    assert e["indoor"] == "brak danych" and e["accessibility"] == "brak danych"
    assert e["source_url"] == "https://example.test/bieg"


def test_empty_result_suggests_real_alternatives(client):
    out = search(client, query="pływanie", category="sport", max_budget=0)
    assert out["status"] == "empty" and out["events"] == []
    assert "pływanie" in out["suggestion_note"]
    assert out["alternatives"] and all(a["id"].startswith("test:") for a in out["alternatives"])


def test_limit_never_above_five(client):
    out = search(client, limit=50)
    assert len(out["events"]) == 5 and out["total_found"] > 5


def test_district_alias_and_time_window(client):
    out = search(client, district="Orunia", time_from="16:30", limit=3)
    assert [e["id"] for e in out["events"]] == ["test:oru1", "test:oru2"]


def test_accessible_first_then_no_data(client):
    out = search(client, district="Orunia", time_from="16:30", accessible_only=True)
    ids = [e["id"] for e in out["events"]]
    assert ids[0] == "test:oru1"  # potwierdzona dostępność na początku
    assert "test:oru2" in ids  # bez danych – dalej, ale jest
    assert "wejście bez schodów" in out["events"][0]["accessibility"]
    assert "deklaracji" in out["events"][0]["accessibility"]
    assert "accessibility_note" in out



def test_accessible_only_skips_confirmed_barriers(client, fake):
    stairs = Accessibility(step_free=False, origin="venue", source_url="https://example.test/deklaracja")
    fake.events.append(make_event("schody", "Wieczór poezji", 18, 54.3242, 18.6281,
                                  district="Orunia - Święty Wojciech - Lipce", accessibility=stairs))
    ids = [e["id"] for e in search(client, district="Orunia", time_from="16:30", accessible_only=True)["events"]]
    assert "test:schody" not in ids
    ids = [e["id"] for e in search(client, district="Orunia", time_from="16:30")["events"]]
    assert "test:schody" in ids  # bez filtra dostępności nadal jest

def test_budget_excludes_unknown_prices(client):
    ids = {e["id"] for e in search(client, max_budget=100, limit=5)["events"]}
    assert "test:unk" not in ids and "test:paid" not in ids


def test_price_labels(client):
    ids = {e["id"]: e for e in search(client, time_from="19:00", limit=5)["events"]}
    assert ids["test:jazz"]["price"] == "40 zł"
    assert ids["test:unk"]["price"] == "brak danych"
    assert ids["test:paid"]["price"] == "płatne, cena: brak danych"


def test_indoor_only_and_multi_day(client):
    out = search(client, indoor_only=True, district="Śródmieście", limit=5)
    ids = [e["id"] for e in out["events"]]
    assert "test:bieg" not in ids
    wyst = next(e for e in out["events"] if e["id"] == "test:wyst")
    assert wyst["when"].startswith("Dziś, trwa do 22.12") and "12:00-18:00" in wyst["when"]


def test_no_time_in_source_is_said_plainly(client):
    out = search(client, query="jarmark")
    assert out["events"][0]["when"] == "Dziś, godzina: brak danych"


def test_category_rodzina_uses_audience(client):
    assert [e["id"] for e in search(client, category="rodzina", district="Morena")["events"]] == ["test:dzieci"]


def test_voice_tools_show_only_public_events(client):
    assert "test:stud" not in {e["id"] for e in search(client, limit=5, time_from="20:30")["events"]}


def test_unknown_district_and_bad_time(client):
    assert search(client, district="Atlantyda")["status"] == "error"
    assert search(client, time_from="25:99")["status"] == "error"


def test_weather_alert(client, monkeypatch):
    monkeypatch.setattr(weather, "_cache", {})
    monkeypatch.setattr(weather, "fetch_forecast", lambda day: forecast(17))
    out = search(client, time_from="12:00")
    assert out["weather_alert"].startswith("Prognozowany deszcz od 17:00")


# --- plan-day ----------------------------------------------------------------------------

def plan(client, **body):
    r = client.post("/api/tools/plan-day", json={"date": D, **body})
    assert r.status_code == 200
    return r.json()


def test_plan_day_timeline(client):
    p = plan(client, start_district="Zaspa", time_from="09:00", time_to="23:00", max_budget=50,
             interests=["muzyka", "sport"])
    assert p["status"] == "success" and p["start"] == "Zaspa-Młyniec"
    events = [s for s in p["timeline"] if s["type"] == "event"]
    assert events and all(s["source_url"].startswith("https://example.test/") for s in events)
    assert [s["step"] for s in p["timeline"]] == list(range(1, len(p["timeline"]) + 1))
    transit_steps = [s for s in p["timeline"] if s["type"] == "transit"]
    assert transit_steps and all("transfers" in s for s in transit_steps)
    assert p["total_cost_pln"] <= 50
    assert p["weather_plan_b_active"] is False


def test_wrong_year_from_voice_model_is_fixed(client):
    """Model potrafi podać zeszły rok; liczy się najbliższy taki dzień."""
    out = search(client, date=DAY.replace(year=DAY.year - 1).isoformat(), query="bieg", max_budget=0)
    assert [e["id"] for e in out["events"]] == ["test:bieg"]
    assert tools._coming(DAY - timedelta(days=1)) == DAY - timedelta(days=1)  # wczoraj zostaje wczoraj


def test_plan_day_for_one_chosen_event(client):
    """„Jak tam dojadę?”: dojazd na wybrane wydarzenie, także poza godzinami i budżetem z rozmowy."""
    p = plan(client, start_district="Zaspa", time_from="09:00", time_to="10:00", max_budget=0,
             interests=["teatr"], event_id="test:bieg")
    assert p["status"] == "success"
    assert [s["event_id"] for s in p["timeline"] if s["type"] == "event"] == ["test:bieg"]
    assert p["timeline"][0]["type"] == "transit"


def test_plan_day_modifier_no_evening(client):
    p = plan(client, start_district="Śródmieście", time_from="09:00", time_to="23:00", modifier="no_evening")
    assert all(s["time"] <= "18:00" for s in p["timeline"] if s["type"] == "event")


def test_plan_day_rain_forces_indoor(client, monkeypatch):
    monkeypatch.setattr(weather, "_cache", {})
    monkeypatch.setattr(weather, "fetch_forecast", lambda day: forecast(10))
    p = plan(client, start_district="Morena", time_from="10:00", time_to="20:00", interests=["rodzina"])
    assert p["weather_plan_b_active"] is True and p["weather_alert"]
    assert all(s["indoor"] is True for s in p["timeline"] if s["type"] == "event")


def test_plan_day_rain_plan_b_modifier(client):
    p = plan(client, start_district="Śródmieście", time_from="09:00", time_to="23:00", modifier="rain_plan_b")
    assert p["weather_plan_b_active"] is True
    assert all(s["indoor"] is True for s in p["timeline"] if s["type"] == "event")


def test_plan_day_uses_user_preferences(client):
    p = plan(client, user_pin="4821", time_from="16:00", time_to="20:00")  # dzielnica z konta: Orunia
    assert p["user_name"] == "Pani Krystyna"
    assert p["start"].startswith("Orunia")


def _legacy_user(client, pin="9999"):
    """Konto z preferencjami zapisanymi przez starą wersję (budżet, godziny, pod dachem w profilu)."""
    store = client.app.state.users
    u = store.create("Ola", pin, None, Preferences(home_district="Zaspa"))
    old = {"home_district": "Zaspa", "free_only": True, "day_budget_pln": 0, "max_price_pln": 5,
           "indoor_preferred": True, "time_from": "10:00", "time_to": "11:00"}
    store._conn.execute("UPDATE users SET preferences=? WHERE user_id=?", (json.dumps(old), u.user_id))
    store._conn.commit()
    return u


def test_plan_day_takes_only_stable_profile_fields(client, monkeypatch):
    """Budżet, godziny i „pod dachem” nie przychodzą z profilu, tylko z rozmowy."""
    _legacy_user(client)
    seen = []
    real = planner.build_plan
    monkeypatch.setattr(planner, "build_plan", lambda data, p, viewer, keep=None: seen.append(p) or real(data, p, viewer))
    out = plan(client, user_pin="9999", time_from="09:00", time_to="23:00")
    assert out["user_name"] == "Ola" and out["start"] == "Zaspa-Młyniec"
    p = seen[-1]
    assert p.budget_pln is None and not p.prefer_indoor and not p.indoor_only and not p.reduced_ticket
    assert (p.from_time.hour, p.to_time.hour) == (9, 23)
    plan(client, user_pin="9999", max_budget=20, indoor_only=True)
    assert seen[-1].budget_pln == 20 and seen[-1].indoor_only


def test_plan_day_student_gets_reduced_ticket(client):
    u = _legacy_user(client)
    fares = lambda p: [s["cost_pln"] for s in p["timeline"] if s.get("cost_pln")]  # noqa: E731
    full = plan(client, user_pin="9999", time_from="09:00", time_to="23:00")
    assert fares(full) and set(fares(full)) == {transit.TICKET_PLN}
    client.app.state.users.set_student(u.user_id, "declared")
    reduced = plan(client, user_pin="9999", time_from="09:00", time_to="23:00")
    assert set(fares(reduced)) == {transit.TICKET_REDUCED_PLN}


def test_plan_day_errors(client):
    assert plan(client)["status"] == "error"  # brak startu
    assert plan(client, start_district="Atlantyda")["status"] == "error"


# --- manage-schedule ---------------------------------------------------------------------

def sched(client, **body):
    r = client.post("/api/tools/manage-schedule", json={"date": D, **body})
    assert r.status_code == 200
    return r.json()


def test_case2_krystyna_check_book_and_sync(client):
    out = sched(client, action="check_slots", user_pin="4821")
    assert out["user_name"] == "Pani Krystyna" and out["busy_slots"] == []
    assert out["free_windows"] == ["08:00 - 22:00"]

    booked = sched(client, action="book", user_pin="4821", event_id="test:oru1")
    assert booked["status"] == "booked" and booked["conflict"] is False
    assert "17:00" in booked["message"]

    out = sched(client, action="check_slots", caller_phone="500 600 700")  # Caller ID zamiast PIN-u
    assert out["busy_slots"][0]["time"] == "17:00 - 19:00"
    assert out["free_windows"] == ["08:00 - 17:00", "19:00 - 22:00"]

    web = client.get("/api/user/schedule", params={"pin": "4821", "date": D}).json()
    assert [i["event_id"] for i in web["schedule"]] == ["test:oru1"]
    assert web["schedule"][0]["source_url"] == "https://example.test/oru1"


def test_book_conflict_and_duplicate(client):
    sched(client, action="book", user_pin="4821", event_id="test:oru1")  # 17–19
    again = sched(client, action="book", user_pin="4821", event_id="test:oru1")
    assert again["status"] == "already_booked"
    clash = sched(client, action="book", user_pin="4821", event_id="test:oru2")  # 18:00
    assert clash["status"] == "conflict" and clash["conflict"] is True
    assert "17:00 - 19:00" in clash["message"]


def test_book_assumed_end_and_no_time(client):
    out = sched(client, action="book", user_pin="1357", event_id="test:bieg")
    assert out["status"] == "booked" and "90 minut" in out["message"]
    out = sched(client, action="book", user_pin="1357", event_id="test:noh")
    assert out["status"] == "error" and "godziny" in out["message"]


def test_book_multi_day_on_requested_day(client):
    out = sched(client, action="book", user_pin="2468", event_id="test:wyst")
    assert out["status"] == "booked"
    web = client.get("/api/user/schedule", params={"pin": "2468"}).json()["schedule"][0]
    assert web["start_time"].startswith(D + "T12:00") and web["end_time"].startswith(D + "T18:00")


def test_cancel(client):
    slot = sched(client, action="book", user_pin="3690", event_id="test:jazz")["slot_id"]
    assert sched(client, action="cancel", user_pin="3690", slot_id=slot)["status"] == "cancelled"
    assert client.get("/api/user/schedule", params={"pin": "3690"}).json()["schedule"] == []


def test_unauthorized_and_unknown_event(client):
    assert sched(client, action="check_slots", user_pin="0000")["status"] == "unauthorized"
    assert sched(client, action="book", user_pin="4821", event_id="test:nie-ma")["status"] == "error"
    assert sched(client, action="book", user_pin="4821", event_id="test:stud")["status"] == "error"  # niepubliczne
    assert client.get("/api/user/schedule", params={"pin": "0000"}).status_code == 401


def test_register_user(client):
    r = client.post("/api/users", json={"name": "Ania", "pin": "7777", "phone_number": "+48 600 100 200",
                                        "preferences": {"step_free": True}})
    assert r.status_code == 201 and r.json()["phone_number"] == "+48600100200"
    assert client.post("/api/users", json={"name": "Ktoś", "pin": "7777"}).status_code == 409
    assert client.post("/api/users", json={"name": "Ktoś", "pin": "12"}).status_code == 422
    assert sched(client, action="check_slots", caller_phone="600100200")["user_name"] == "Ania"


def test_where_label_without_repeats():
    ev = make_event("w", "X", 10, 54.35, 18.65, district="Jasień")
    ev = ev.model_copy(update={"venue_name": "Park, ul. Zwierzyniecka 6", "address": "Park, ul. Zwierzyniecka 6 (Jasień)"})
    assert tools.where_label(ev) == "Park, ul. Zwierzyniecka 6 (Jasień)"
    ev = ev.model_copy(update={"venue_name": "Dom Sztuki", "address": "Stryjewskiego 25"})
    assert tools.where_label(ev) == "Jasień, Dom Sztuki, Stryjewskiego 25"
    assert tools.where_label(ev.model_copy(update={"venue_name": None, "address": None, "district": None})) == "brak danych"


def test_normalize_phone():
    assert normalize_phone("500 600 700") == "+48500600700"
    assert normalize_phone("0048500600700") == "+48500600700"
    assert normalize_phone("+48 500-600-700") == "+48500600700"
    assert normalize_phone(None) is None


def test_accessibility_label_says_what_is_missing():
    ev = make_event("acc", "X", 10, 54.35, 18.65, accessibility=Accessibility(
        step_free=True, elevator=False, origin="venue", source_url="https://example.test/d"))
    label = tools.accessibility_label(ev)
    assert label.startswith("wejście bez schodów, brak windy (wg deklaracji dostępności budynku)")
    assert label.endswith("pozostałe: brak danych")
    mixed = ev.model_copy(update={"accessibility": Accessibility(
        induction_loop=True, step_free=True, origin="source", venue_fields=["step_free"])})
    assert "część danych z deklaracji" in tools.accessibility_label(mixed)


def test_pjm_from_venue_is_not_event_translation():
    venue = make_event("pjm", "X", 10, 54.35, 18.65, accessibility=Accessibility(
        sign_language=True, origin="venue", source_url="https://example.test/d"))
    assert "w budynku dostępny tłumacz PJM" in tools.accessibility_label(venue)
    source = venue.model_copy(update={"accessibility": Accessibility(sign_language=True, origin="source")})
    assert "tłumaczenie na PJM" in tools.accessibility_label(source)


# --- rozpoznanie po numerze z połączenia (bez PIN-u) ---------------------------------------

OURS = "+18623621248"


def test_person_number_skips_our_twilio_number(monkeypatch):
    monkeypatch.setenv("MEWA_AGENT_PHONE_NUMBERS", OURS)
    assert tools.person_number(OURS, "+48 500 600 700") == "+48500600700"  # Mewa dzwoni (Outbound call)
    assert tools.person_number("500600700", OURS) == "+48500600700"  # ktoś dzwoni na Mewę
    assert tools.person_number("{{system__caller_id}}", "") is None  # rozmowa w przeglądarce
    assert tools.person_number(OURS, None) is None


def test_identify_caller_by_number_in_both_directions(client, monkeypatch):
    monkeypatch.setenv("MEWA_AGENT_PHONE_NUMBERS", OURS)
    out = client.post("/api/tools/identify-caller", json={"caller_phone": OURS, "called_phone": "500 600 700"}).json()
    assert out["status"] == "success" and out["first_name"] == "Pani"
    assert "Imię: Pani" in out["profile_text"] and "dzielnica" in out["profile_text"]
    unknown = client.post("/api/tools/identify-caller", json={"caller_phone": "+48 111 222 333", "called_phone": OURS}).json()
    assert unknown["status"] == "unknown"


def test_schedule_and_plan_without_pin_when_number_known(client, monkeypatch):
    monkeypatch.setenv("MEWA_AGENT_PHONE_NUMBERS", OURS)
    out = sched(client, action="check_slots", caller_phone=OURS, called_phone="500600700")
    assert out["user_name"] == "Pani Krystyna"
    plan = client.post("/api/tools/plan-day", json={"caller_phone": OURS, "called_phone": "500600700",
                                                    "time_from": "16:00", "time_to": "20:00", "date": D}).json()
    assert plan.get("user_name") == "Pani Krystyna"
    stranger = sched(client, action="check_slots", caller_phone="+48 111 222 333", called_phone=OURS)
    assert stranger["status"] == "unknown_number"


def test_conversation_init_webhook_greets_by_name(client, monkeypatch):
    monkeypatch.setenv("MEWA_AGENT_PHONE_NUMBERS", OURS)
    out = client.post("/api/elevenlabs/init", json={"caller_id": "+48500600700", "called_number": OURS,
                                                    "agent_id": "a", "call_sid": "CA1"}).json()
    assert out["type"] == "conversation_initiation_client_data"
    v = out["dynamic_variables"]
    assert v["user_greeting"] == ", Pani" and v["user_profile"].startswith("Imię: Pani")
    empty = client.post("/api/elevenlabs/init", content=b"").json()["dynamic_variables"]
    assert empty["user_greeting"] == "" and empty["today"]


def test_route_without_transfers_keeps_only_direct(monkeypatch):
    """Transitous dla maxTransfers=0 oddaje pustą listę, więc pytamy o 1 i sami odrzucamy przesiadki."""
    from datetime import datetime, timedelta

    from mewa import transit as real
    arrive = datetime(2026, 12, 30, 18, 0, tzinfo=real.TZ)

    def itinerary(line, transfers, start):
        t = lambda m: (start + timedelta(minutes=m)).isoformat()  # noqa: E731
        leg = {"mode": "TRAM", "routeShortName": line, "from": {"name": "Oliwa"}, "to": {"name": "Hucisko"},
               "startTime": t(0), "endTime": t(30)}
        return {"legs": [leg], "transfers": transfers, "duration": 1800, "startTime": t(0), "endTime": t(30)}

    asked = {}

    class Reply:
        def raise_for_status(self): ...
        def json(self):
            return {"itineraries": [itinerary("99", 1, arrive - timedelta(minutes=31)),
                                    itinerary("6", 0, arrive - timedelta(minutes=40))]}

    monkeypatch.undo()
    monkeypatch.setattr(real.httpx, "get", lambda url, params, **kw: asked.update(params) or Reply())
    real._cache.clear()
    leg = real.route(54.41, 18.56, 54.35, 18.65, arrive_by=arrive, max_transfers=0)
    assert asked["maxTransfers"] == 1
    assert (leg.estimated, leg.transfers) == (False, 0) and "tramwaj 6" in leg.summary
    real._cache.clear()
