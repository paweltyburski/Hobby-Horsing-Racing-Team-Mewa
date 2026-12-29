"""Narzędzia dla asystenta głosowego ElevenAgents (Mewa) i terminarz użytkowników.

Specyfikacja: specyfikacja_backend_api_smartapp_gda_sk_na_dzi.md (w katalogu głównym repozytorium).

Zasady:
- tylko prawdziwe wydarzenia z serwisu danych, każde z `source_url`,
- brak informacji w źródle → tekst „brak danych” (nigdy zgadywanie),
- krótkie odpowiedzi: najwyżej 5 wyników, bez HTML-a,
- szybko: bez scrapowania i bez zapytań o rozkład jazdy w trakcie rozmowy (dojazd szacujemy;
  wyjątek: „bez przesiadek” sprawdzamy w prawdziwym rozkładzie),
- narzędzia zawsze odpowiadają 200 OK, a wynik opisuje pole `status`.
"""

from __future__ import annotations

import os
import re
import secrets
from datetime import date, date as Date, datetime, time, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import AfterValidator, BaseModel, Field

from . import planner, weather
from .contract import Event
from .datasource import DataService, get_data
from .auth import Viewer
from .planner import PlanIn, StartPoint, is_accessible
from .users import Preferences, ScheduleItem, User, UserStore, effective_reduced_ticket, normalize_phone
from .util import DISTRICT_ALIASES, TZ, fold, haversine_km, resolve_district, today_local  # noqa: F401

router = APIRouter(prefix="/api", tags=["narzędzia głosowe (ElevenAgents)"])

NO_DATA = "brak danych"
MAX_RESULTS = 5
NEAR_KM = 2.0  # „blisko dzielnicy”: w dzielnicy albo do 2 km od jej środka
ASSUMED_MIN = 90
RAIN_PROB = 50  # % – od tego prawdopodobieństwa godzina liczy się jako deszczowa

# Kategorie ze specyfikacji → nasze kategorie i słowa kluczowe
CATEGORIES: dict[str, dict] = {
    "sport": {"cats": {"sport", "taniec", "spacer"},
              "words": ["sport", "bieg", "joga", "fitness", "trening", "mecz", "nordic", "rower", "zumba", "aktywn"]},
    "kultura": {"cats": {"wystawa", "teatr", "film", "literatura", "spotkanie", "taniec"},
                "words": ["wystaw", "teatr", "spektakl", "kino", "film", "galeri", "muzeum"]},
    "edukacja": {"cats": {"wyklad", "warsztaty"},
                 "words": ["wyklad", "warsztat", "kurs", "nauk", "lekcj", "szkolen"]},
    "kulinaria": {"cats": set(),
                  "words": ["jarmark", "kulinar", "smak", "degustac", "food", "kuchni", "gotowan", "kawiar"]},
    "muzyka": {"cats": {"muzyka"},
               "words": ["koncert", "muzyk", "jazz", "recital", "chopin", "piano", "fortepian"]},
    "rodzina": {"cats": set(),
                "words": ["dla dzieci", "dzieci", "rodzin", "familij", "maluch", "przedszkol"]},
}
# Kategorie ze specyfikacji → zainteresowania planera
PLAN_INTERESTS: dict[str, list[str]] = {
    "sport": ["ruch"], "ruch": ["ruch"], "kultura": ["sztuka", "teatr", "film"],
    "edukacja": ["nauka", "warsztaty"], "kulinaria": ["jedzenie"], "rodzina": ["rodzina"],
    "muzyka": ["muzyka"],
}
_STOP = {"dla", "i", "w", "na", "z", "do", "oraz", "albo", "lub", "jakies", "cos", "jakis"}
_WEEKDAYS = ["pon.", "wt.", "śr.", "czw.", "pt.", "sob.", "niedz."]


def now() -> datetime:
    return datetime.now(TZ)


def _coming(d: date | None) -> date | None:
    """Model głosowy myli rok na przełomie: „ósmego stycznia” powiedziane w grudniu to styczeń następnego roku.
    Data sprzed ponad 60 dni wraca jako najbliższy taki dzień w przyszłości."""
    if d is None or d >= today_local() - timedelta(days=60):
        return d
    for year in range(today_local().year, today_local().year + 5):
        try:
            if (c := d.replace(year=year)) >= today_local():
                return c
        except ValueError:  # 29 lutego
            continue
    return d


VoiceDate = Annotated[Date | None, AfterValidator(_coming)]


# --- zależności ----------------------------------------------------------------------

Data = Annotated[DataService, Depends(get_data)]


def get_users(request: Request) -> UserStore:
    return request.app.state.users


Users = Annotated[UserStore, Depends(get_users)]


# --- rozpoznanie rozmówcy po numerze z połączenia ------------------------------------------
#
# ElevenLabs podaje dwa numery z połączenia (zmienne systemowe, nie z rozmowy): system__caller_id
# i system__called_number. Przy połączeniu przychodzącym nasz numer Twilio jest wybierany, przy
# „Outbound call” to nasz numer dzwoni. Rozmówca to ten numer, który nie jest naszym.
# Na potrzeby demo numer z połączenia wystarcza do rozpoznania (bez PIN-u; decyzja Pawła 2026-12-02).


def agent_numbers() -> set[str]:
    raw = os.getenv("MEWA_AGENT_PHONE_NUMBERS", "+18623621248")
    return {n for n in (normalize_phone(x) for x in raw.split(",")) if n}


def person_number(*numbers: str | None) -> str | None:
    ours = agent_numbers()
    for raw in numbers:
        n = normalize_phone(raw)
        if n and n not in ours and len(n) >= 10:  # „{{system__caller_id}}” bez numeru (przeglądarka) → None
            return n
    return None


def first_name(user: User) -> str:
    return user.name.split()[0] if user.name.strip() else user.name


def profile_text(user: User) -> str:
    """Krótki opis profilu dla agenta: na nim opiera propozycje, nie czyta go na głos w całości."""
    p = user.preferences
    parts = [f"Imię: {first_name(user)}"]
    parts.append(f"dzielnica: {p.home_district}" if p.home_district else "dzielnica: brak danych")
    parts.append(f"zainteresowania: {', '.join(p.interests)}" if p.interests else "zainteresowania: brak danych")
    if p.step_free:
        parts.append("potrzebuje miejsc bez barier")
    if p.no_transfers:
        parts.append("dojazdy bez przesiadek")
    if effective_reduced_ticket(user):
        parts.append("bilet ulgowy")
    if p.language and p.language != "pl":
        parts.append(f"język: {p.language}")
    return "; ".join(parts)


# --- pomocnicze: dzielnice, czas, formatowanie --------------------------------------------


def _parse_hhmm(value: str | None) -> time | None:
    if not value:
        return None
    m = re.fullmatch(r"\s*(\d{1,2})[:.](\d{2})\s*", value)
    if not m or int(m.group(1)) > 23 or int(m.group(2)) > 59:
        raise ValueError(f"Godzina „{value}” nie jest w formacie HH:MM")
    return time(int(m.group(1)), int(m.group(2)))


def _day_label(d: date, today: date) -> str:
    if d == today:
        return "Dziś"
    if d == today + timedelta(days=1):
        return "Jutro"
    return f"{_WEEKDAYS[d.weekday()]} {d.day}.{d.month:02d}"


def _local(dt: datetime | None) -> datetime | None:
    return dt.astimezone(TZ) if dt else None


def is_multi_day(ev: Event) -> bool:
    return bool(ev.end_date and ev.end_date > ev.start_date)


def when_label(ev: Event, day: date) -> str:
    label = _day_label(day, today_local())
    s, e = _local(ev.start), _local(ev.end)
    if is_multi_day(ev):
        hours = f", godz. {s:%H:%M}-{e:%H:%M}" if s and e and e.time() > s.time() else ""
        return f"{label}, trwa do {ev.end_date.day}.{ev.end_date.month:02d}{hours}"
    if s is None:
        return f"{label}, godzina: {NO_DATA}"
    if e and e > s:
        return f"{label}, {s:%H:%M} - {e:%H:%M}"
    return f"{label}, {s:%H:%M} (koniec: {NO_DATA})"


def where_label(ev: Event) -> str:
    """„Dzielnica, miejsce, adres” bez powtórzeń (część zawarta w innej jest pomijana)."""
    parts = [p.strip() for p in (ev.district, ev.venue_name, ev.address) if p and p.strip()]
    keep = [p for i, p in enumerate(parts)
            if not any(fold(p) in fold(q) for j, q in enumerate(parts) if j != i and (len(q) > len(p) or j < i))]
    return ", ".join(keep) or NO_DATA


def price_value(ev: Event) -> float | None:
    if ev.price.kind == "free":
        return 0.0
    return float(ev.price.min) if ev.price.min is not None else None


def price_label(ev: Event) -> str:
    p = ev.price
    if p.kind == "free":
        return "0 zł (wstęp wolny)"
    if p.min is not None:
        lo, hi = f"{p.min:g}", f"{(p.max if p.max is not None else p.min):g}"
        return f"{lo} zł" if lo == hi else f"{lo}–{hi} zł"
    if p.kind == "paid":
        return f"płatne, cena: {NO_DATA}"
    return NO_DATA


def indoor_value(ev: Event) -> bool | str:
    return ev.indoor.value if ev.indoor.value is not None else NO_DATA


# pole → (gdy True, gdy False)
_ACCESS_LABELS = [
    ("step_free", "wejście bez schodów", "wejście ze schodami"),
    ("elevator", "winda", "brak windy"),
    ("toilet_accessible", "toaleta dla osób z niepełnosprawnością", "brak toalety dla osób z niepełnosprawnością"),
    ("induction_loop", "pętla indukcyjna", "brak pętli indukcyjnej"),
    ("sign_language", "tłumaczenie na PJM", "bez tłumaczenia na PJM"),
    ("audio_description", "audiodeskrypcja", "bez audiodeskrypcji"),
    ("declared_accessible", "dostępne dla osób z niepełnosprawnością (wg źródła)", None),
    ("parking_disabled", "miejsca parkingowe dla osób z niepełnosprawnością", "brak miejsc parkingowych dla osób z niepełnosprawnością"),
]


def accessibility_label(ev: Event) -> str:
    """Tylko to, co mówi źródło albo deklaracja dostępności budynku; reszta „brak danych”."""
    a = ev.accessibility
    if a is None:
        return NO_DATA
    known = []
    venue_fields = set(getattr(a, "venue_fields", None) or ([] if a.origin == "source" else ["sign_language"]))
    for f, yes, no in _ACCESS_LABELS:
        v = getattr(a, f, None)
        if f == "sign_language" and "sign_language" in venue_fields:
            # deklaracja budynku mówi o tłumaczu dla odwiedzających, nie o tłumaczeniu tego wydarzenia
            yes, no = "w budynku dostępny tłumacz PJM", "w budynku brak tłumacza PJM"
        if v is True or (v is False and no):
            known.append(yes if v else no)
    if not known:
        return NO_DATA
    text = ", ".join(known)
    if a.origin == "venue" or getattr(a, "venue_fields", None):
        text += " (część danych z deklaracji dostępności budynku)" if a.origin == "source" else \
                " (wg deklaracji dostępności budynku)"
    missing = sum(getattr(a, f, None) is None for f, _, _ in _ACCESS_LABELS if f != "declared_accessible")
    return text + (f"; pozostałe: {NO_DATA}" if missing else "")


def voice_event(ev: Event, day: date) -> dict:
    out = {
        "id": ev.id,
        "title": ev.title,
        "when": when_label(ev, day),
        "where": where_label(ev),
        "price": price_label(ev),
        "indoor": indoor_value(ev),
        "accessibility": accessibility_label(ev),
        "source_url": ev.sources[0].url,
    }
    if ev.description_short:
        d = ev.description_short
        out["description"] = d if len(d) <= 140 else d[:140].rsplit(" ", 1)[0] + "…"
    if ev.added_by == "organizator":
        out["added_by"] = "organizator"
    return out


def rain_hours(day: date) -> list[int]:
    w = weather.get_weather(day)
    return [h.hour for h in w.hours
            if h.rain or (h.precipitation_probability or 0) > RAIN_PROB]


def weather_alert(day: date, from_hour: int, to_hour: int, indoor_only: bool) -> str | None:
    hours = [h for h in rain_hours(day) if from_hour <= h <= to_hour]
    if day == today_local():
        hours = [h for h in hours if h >= now().hour]
    if not hours:
        return None
    if indoor_only:
        return f"Prognozowany deszcz od {hours[0]}:00 — pokazuję tylko miejsca pod dachem."
    return f"Prognozowany deszcz od {hours[0]}:00 — jeśli chcesz, mogę pokazać tylko opcje pod dachem."


# --- wyszukiwanie --------------------------------------------------------------------------


class SearchIn(BaseModel):
    query: str | None = Field(None, examples=["bieganie"])
    category: str | None = Field(None, description="sport, kultura, edukacja, kulinaria, muzyka, rodzina")
    district: str | None = Field(None, examples=["Orunia"])
    time_from: str | None = Field(None, examples=["16:30"])
    time_to: str | None = Field(None, examples=["22:00"])
    max_budget: float | None = Field(None, ge=0, description="0 = tylko bezpłatne")
    indoor_only: bool = False
    accessible_only: bool = False
    limit: int = Field(4, ge=1)
    date: VoiceDate = Field(None, description="Domyślnie dziś")


def _text(ev: Event) -> str:
    return fold(" ".join(filter(None, [ev.title, ev.category_raw, ev.audience_raw,
                                       ev.description_short, ev.venue_name])))


def _query_tokens(query: str) -> list[str]:
    toks = [t for t in re.findall(r"\w+", fold(query)) if len(t) >= 3 and t not in _STOP]
    # rdzeń: „bieganie” → „biega”, „biegowe” → „biego”; dopasowanie po początku słowa
    return [t[: max(4, len(t) - 3)] for t in toks]


def matches_query(ev: Event, query: str) -> bool:
    text = _text(ev)
    return all(re.search(r"\b" + re.escape(t), text) for t in _query_tokens(query))


def matches_category(ev: Event, category: str) -> bool:
    spec = CATEGORIES.get(fold(category).strip())
    if spec is None:
        return matches_query(ev, category)
    text = _text(ev)
    return ev.category in spec["cats"] or any(w in text for w in spec["words"])


def _window_ok(ev: Event, day: date, t_from: time | None, t_to: time | None) -> bool:
    s, e = _local(ev.start), _local(ev.end)
    if is_multi_day(ev) or s is None:
        if s and e and e.time() > s.time() and (t_from or t_to):  # codzienne godziny otwarcia
            return (t_to is None or s.time() < t_to) and (t_from is None or e.time() > t_from)
        return True
    if t_from and s.time() < t_from:
        return False
    if t_to and s.time() > t_to:
        return False
    if day == today_local() and s < now() - timedelta(minutes=15):
        return False  # już się zaczęło
    return True


def _filter(events: list[Event], body: SearchIn, day: date, districts: list[dict],
            district_names: list[str] | None, drop: set[str] = frozenset()) -> list[Event]:
    t_from, t_to = _parse_hhmm(body.time_from), _parse_hhmm(body.time_to)
    centers = [(d["lat"], d["lng"]) for d in districts if district_names and d["name"] in district_names]
    out = []
    for ev in events:
        if body.query and "query" not in drop and not matches_query(ev, body.query):
            continue
        if body.category and "category" not in drop and not matches_category(ev, body.category):
            continue
        if district_names and "district" not in drop:
            near = ev.geo and any(haversine_km(lat, lng, ev.geo.lat, ev.geo.lng) <= NEAR_KM for lat, lng in centers)
            if ev.district not in district_names and not near:
                continue
        if "time" not in drop and not _window_ok(ev, day, t_from, t_to):
            continue
        if body.max_budget is not None:
            pv = price_value(ev)
            if pv is None or pv > body.max_budget:
                continue  # cena nieznana: nie obiecujemy, że zmieści się w budżecie
        if body.indoor_only and ev.indoor.value is not True:
            continue
        if body.accessible_only and ev.accessible is False:
            continue  # potwierdzone bariery: nie proponujemy
        out.append(ev)

    def key(ev: Event):
        s = _local(ev.start)
        timed = s is not None and not is_multi_day(ev)
        return (body.accessible_only and not is_accessible(ev), not timed, s or datetime.max.replace(tzinfo=TZ))

    return sorted(out, key=key)


def search(data: DataService, body: SearchIn) -> dict:
    day = body.date or today_local()
    limit = min(body.limit, MAX_RESULTS)
    districts = data.districts()
    names = None
    if body.district:
        names = resolve_district(body.district, districts)
        if not names:
            return {"status": "error", "message": f"Nie znam dzielnicy „{body.district}” w Gdańsku."}
    try:
        t_from, t_to = _parse_hhmm(body.time_from), _parse_hhmm(body.time_to)
    except ValueError as exc:
        return {"status": "error", "message": str(exc)}

    events = data.events_for_day(day, ["public"])
    found = _filter(events, body, day, districts, names)
    alert = weather_alert(day, t_from.hour if t_from else 0, t_to.hour if t_to else 23, body.indoor_only)
    out: dict = {"status": "success", "weather_alert": alert, "total_found": len(found),
                 "events": [voice_event(e, day) for e in found[:limit]]}
    if body.accessible_only and found:
        confirmed = sum(is_accessible(e) for e in found[:limit])
        if confirmed < len(found[:limit]):
            out["accessibility_note"] = (
                f"Potwierdzoną dostępność ma {confirmed} z {len(found[:limit])} propozycji; "
                "przy pozostałych źródło nie podaje informacji o barierach.")
    if found:
        return out

    # pusto: luzujemy po kolei warunki i mówimy wprost, co jest zamiast (tylko prawdziwe wydarzenia)
    labels = {"query": f"„{body.query}”", "category": f"kategorii {body.category}",
              "district": f"okolicy {body.district}", "time": "tych godzin"}
    for drop in ("query", "category", "district", "time"):
        if drop == "query" and not body.query or drop == "category" and not body.category \
                or drop == "district" and not body.district or drop == "time" and not (body.time_from or body.time_to):
            continue
        alt = _filter(events, body, day, districts, names, drop={drop})
        if alt:
            first = voice_event(alt[0], day)
            return {"status": "empty", "weather_alert": alert, "total_found": 0, "events": [],
                    "suggestion_note": f"Brak wydarzeń pasujących do {labels[drop]} na {_day_label(day, today_local()).lower()}. "
                                       f"Bez tego warunku jest {len(alt)}, np. „{first['title']}” ({first['when']}).",
                    "alternatives": [voice_event(e, day) for e in alt[:2]]}
    return {"status": "empty", "weather_alert": alert, "total_found": 0, "events": [],
            "suggestion_note": "Brak wydarzeń spełniających te warunki w naszych źródłach."}


@router.post("/tools/search-events")
def search_events(body: SearchIn, data: Data) -> dict:
    """Wyszukiwanie prawdziwych wydarzeń (maks. 5, skrócone opisy dla głosu)."""
    return search(data, body)


# --- plan dnia ------------------------------------------------------------------------------


class PlanDayIn(BaseModel):
    start_district: str | None = Field(None, examples=["Zaspa"])
    start_lat: float | None = None
    start_lon: float | None = None
    time_from: str = "12:00"
    time_to: str = "20:00"
    max_budget: float | None = Field(None, ge=0)
    interests: list[str] = Field(default_factory=list, examples=[["muzyka", "sport"]])
    indoor_only: bool = False
    accessible_only: bool = False
    no_transfers: bool = False
    modifier: Literal["none", "closer", "no_evening", "rain_plan_b"] = "none"
    event_id: str | None = Field(None, description="Dojazd na jedno wybrane wydarzenie (id z find_events)")
    date: VoiceDate = None
    user_pin: str | None = Field(None, description="Opcjonalnie: preferencje zapisane na koncie")
    caller_phone: str | None = None
    called_phone: str | None = None


def _step_time(start: str, end: str | None) -> str:
    return f"{start} - {end}" if end else f"{start} - (koniec: {NO_DATA})"


def plan_day(data: DataService, users: UserStore, body: PlanDayIn) -> dict:
    day = body.date or today_local()
    phone = person_number(body.caller_phone, body.called_phone)
    user = users.find(body.user_pin, phone) if (body.user_pin or phone) else None
    prefs = user.preferences if user else Preferences()
    try:
        t_from, t_to = _parse_hhmm(body.time_from), _parse_hhmm(body.time_to)
    except ValueError as exc:
        return {"status": "error", "message": str(exc)}

    start = None
    district = None
    if body.start_lat is not None and body.start_lon is not None:
        start = StartPoint(lat=body.start_lat, lng=body.start_lon, label="wskazany punkt")
    else:
        name = body.start_district or prefs.home_district
        if not name:
            return {"status": "error", "message": "Podaj, skąd ruszasz (dzielnica Gdańska)."}
        names = resolve_district(name, data.districts())
        if not names:
            return {"status": "error", "message": f"Nie znam dzielnicy „{name}” w Gdańsku."}
        district = names[0]

    indoor_only = body.indoor_only or body.modifier == "rain_plan_b"
    rainy = [h for h in rain_hours(day) if t_from.hour <= h <= t_to.hour]
    plan_b_active = body.modifier == "rain_plan_b" or bool(rainy)
    if rainy:
        indoor_only = True  # plan B: przy deszczu w oknie planu tylko miejsca pod dachem
    if body.modifier == "no_evening":
        t_to = min(t_to, time(18, 0))

    # Z profilu bierzemy tylko stałe cechy: zainteresowania (gdy rozmówca ich nie podał), dzielnicę,
    # bez barier, bez przesiadek i ulgę (też ze statusu studenta). Budżet, godziny i „pod dachem”
    # pochodzą wyłącznie z rozmowy / zapytania.
    asked = body.interests or prefs.interests
    interests = list(dict.fromkeys(i for x in asked for i in PLAN_INTERESTS.get(fold(x), [x])))
    p = PlanIn(
        start=start, district=district, date=day, from_time=t_from, to_time=t_to,
        budget_pln=body.max_budget, interests=interests, reduced_ticket=effective_reduced_ticket(user),
        indoor_only=indoor_only, prefer_indoor=indoor_only,
        accessible_first=body.accessible_only or prefs.step_free,
        no_transfers=body.no_transfers or prefs.no_transfers,
        max_distance_km=2.5 if body.modifier == "closer" else None,
    )
    if body.event_id:  # rozmówca już wybrał: liczy się dojazd, a nie godziny, budżet i zainteresowania
        p = p.model_copy(update={"only_ids": [body.event_id], "include_ids": [body.event_id],
                                 "from_time": time(0, 0), "to_time": time(23, 59),
                                 "budget_pln": None, "interests": [], "indoor_only": False, "max_distance_km": None})
    viewer = Viewer()  # narzędzia głosowe: tylko wydarzenia publiczne
    try:
        plan = planner.build_plan(data, p, viewer)
        if body.modifier == "closer" and not any(i.kind == "event" for i in plan.items):
            plan = planner.build_plan(data, p.model_copy(update={"max_distance_km": 4.0}), viewer)
    except HTTPException as exc:
        return {"status": "error", "message": exc.detail}

    timeline = []
    for i in plan.items:
        step: dict = {"step": len(timeline) + 1, "type": {"travel": "transit"}.get(i.kind, i.kind),
                      "time": _step_time(i.start, i.end)}
        if i.kind == "event" and i.event:
            ev = i.event
            step |= {"event_id": ev.id, "title": ev.title, "where": where_label(ev),
                     "price": price_label(ev), "indoor": indoor_value(ev),
                     "accessibility": accessibility_label(ev), "source_url": ev.sources[0].url}
        elif i.kind == "travel":
            step |= {"summary": i.detail or i.title,
                     "transfers": i.transfers if i.transfers is not None else NO_DATA,
                     "estimated": i.estimated}
            if i.cost_pln:
                step["cost_pln"] = i.cost_pln
        else:
            step |= {"title": i.title, "summary": i.detail}
        timeline.append(step)

    events = [s for s in timeline if s["type"] == "event"]
    out = {
        "status": "success" if events else "empty",
        "plan_id": plan.id,
        "start": plan.start_label,
        "total_cost_pln": plan.total_cost_pln,
        "unknown_prices": plan.unknown_cost_titles,
        "weather_plan_b_active": plan_b_active,
        "weather_alert": (None if not rainy else f"Prognozowany deszcz od {rainy[0]}:00." if body.event_id
                          else f"Prognozowany deszcz od {rainy[0]}:00 — plan zawiera tylko miejsca pod dachem."),
        "summary": plan.summary,
        "timeline": timeline,
        "warnings": plan.warnings,
    }
    if user:
        out["user_name"] = user.name
    if p.no_transfers and any(s.get("transfers") not in (0, NO_DATA) for s in timeline if s["type"] == "transit"):
        out["warnings"] = [*out["warnings"], "Nie dla każdego odcinka jest połączenie bez przesiadek."]
    return out


@router.post("/tools/plan-day")
def plan_day_tool(body: PlanDayIn, data: Data, users: Users) -> dict:
    """Plan dnia: kolejność bez nakładania, dojazd z rozkładu ZTM (szacunek, gdy rozkład nie odpowie), przerwy, plan B."""
    return plan_day(data, users, body)


# --- terminarz -----------------------------------------------------------------------------


class ScheduleIn(BaseModel):
    action: Literal["check_slots", "book", "cancel"]
    user_pin: str | None = None
    caller_phone: str | None = None
    called_phone: str | None = None
    event_id: str | None = None
    slot_id: str | None = None
    date: VoiceDate = None
    day_from: str = Field("08:00", description="Okno dnia dla wolnych godzin")
    day_to: str = Field("22:00")


def _hm(dt: datetime) -> str:
    return dt.astimezone(TZ).strftime("%H:%M")


def free_windows(busy: list[ScheduleItem], day: date, day_from: time, day_to: time) -> list[str]:
    cur = datetime.combine(day, day_from, tzinfo=TZ)
    end = datetime.combine(day, day_to, tzinfo=TZ)
    out = []
    for b in sorted(busy, key=lambda x: x.start_time):
        s, e = b.start_time.astimezone(TZ), b.end_time.astimezone(TZ)
        if s - cur >= timedelta(minutes=30):
            out.append(f"{_hm(cur)} - {_hm(min(s, end))}")
        cur = max(cur, e)
    if end - cur >= timedelta(minutes=30):
        out.append(f"{_hm(cur)} - {_hm(end)}")
    return out


def occurrence(ev: Event, day: date | None) -> tuple[datetime, datetime, bool] | str:
    """Godziny wydarzenia w danym dniu albo komunikat, dlaczego nie da się go wpisać."""
    s, e = _local(ev.start), _local(ev.end)
    if s is None:
        return "Źródło nie podaje godziny tego wydarzenia, więc nie mogę wpisać go do terminarza z godziną."
    last = ev.end_date or ev.start_date
    day = day or (ev.start_date if not is_multi_day(ev) else max(ev.start_date, today_local()))
    if not ev.start_date <= day <= last:
        return f"To wydarzenie nie odbywa się {day.day}.{day.month:02d}."
    start = datetime.combine(day, s.time(), tzinfo=TZ)
    if e and e.time() > s.time():
        return start, datetime.combine(day, e.time(), tzinfo=TZ), False
    return start, start + timedelta(minutes=ASSUMED_MIN), True


def manage(data: DataService, users: UserStore, body: ScheduleIn) -> dict:
    phone = person_number(body.caller_phone, body.called_phone)
    user = users.find(body.user_pin, phone)
    if user is None:
        if phone:  # telefon z numerem, którego nie ma w żadnym koncie
            return {"status": "unknown_number",
                    "message": "Ten numer nie jest przypisany do konta Mewy. Terminarz działa po dodaniu "
                               "numeru telefonu w profilu w aplikacji."}
        return {"status": "unauthorized",
                "message": "Nie rozpoznaję numeru ani kodu. Podaj proszę swój 4-cyfrowy kod."}

    if body.action == "check_slots":
        day = body.date or today_local()
        try:
            d_from, d_to = _parse_hhmm(body.day_from), _parse_hhmm(body.day_to)
        except ValueError as exc:
            return {"status": "error", "message": str(exc)}
        busy = users.schedule(user.user_id, day)
        return {"status": "success", "user_name": user.name, "date": day.isoformat(),
                "busy_slots": [{"time": f"{_hm(b.start_time)} - {_hm(b.end_time)}", "title": b.title,
                                "event_id": b.event_id, "slot_id": b.slot_id} for b in busy],
                "free_windows": free_windows(busy, day, d_from, d_to)}

    if body.action == "cancel":
        items = users.schedule(user.user_id)
        target = next((i for i in items if i.slot_id == body.slot_id
                       or (body.event_id and i.event_id == body.event_id)), None)
        if target is None or not users.remove(user.user_id, target.slot_id):
            return {"status": "error", "user_name": user.name, "message": "Nie znalazłam tego wpisu w terminarzu."}
        return {"status": "cancelled", "user_name": user.name,
                "message": f"Usunięto z terminarza: '{target.title}' ({_hm(target.start_time)})."}

    # book
    if not body.event_id:
        return {"status": "error", "message": "Podaj, które wydarzenie zapisać (event_id)."}
    try:
        ev = Event.model_validate(data.get(f"/events/{body.event_id}"))
    except HTTPException:
        return {"status": "error", "user_name": user.name, "message": "Nie znalazłam takiego wydarzenia."}
    occ = occurrence(ev, body.date)
    if isinstance(occ, str):
        return {"status": "error", "user_name": user.name, "message": occ}
    start, end, assumed = occ

    existing = users.schedule(user.user_id, start.date())
    if any(b.event_id == ev.id and b.start_time == start for b in existing):
        return {"status": "already_booked", "conflict": False, "user_name": user.name,
                "message": f"'{ev.title}' o {_hm(start)} jest już w Twoim terminarzu."}
    clash = [b for b in existing if b.start_time < end and start < b.end_time]
    if clash:
        c = clash[0]
        return {"status": "conflict", "conflict": True, "user_name": user.name,
                "message": f"Masz już zaplanowane inne wydarzenie w tych godzinach "
                           f"({_hm(c.start_time)} - {_hm(c.end_time)}). Czy zaproponować inną godzinę?",
                "conflicting": {"title": c.title, "time": f"{_hm(c.start_time)} - {_hm(c.end_time)}"}}

    item = ScheduleItem(slot_id="sch_" + secrets.token_hex(4), event_id=ev.id, title=ev.title,
                        start_time=start, end_time=end, end_assumed=assumed,
                        lat=ev.geo.lat if ev.geo else None, lng=ev.geo.lng if ev.geo else None,
                        where=where_label(ev), source_url=ev.sources[0].url)
    users.add(user.user_id, item)
    msg = f"Zapisano wydarzenie '{ev.title}' na godzinę {_hm(start)} w Twoim terminarzu."
    if assumed:
        msg += f" Źródło nie podaje godziny końca, więc zarezerwowałam {ASSUMED_MIN} minut."
    return {"status": "booked", "conflict": False, "user_name": user.name, "slot_id": item.slot_id,
            "message": msg}


@router.post("/tools/manage-schedule")
def manage_schedule(body: ScheduleIn, data: Data, users: Users) -> dict:
    """Terminarz: wolne godziny (check_slots), zapis z kontrolą kolizji (book), usunięcie (cancel).
    Logowanie PIN-em albo numerem dzwoniącego (Twilio Caller ID)."""
    return manage(data, users, body)


class IdentifyIn(BaseModel):
    caller_phone: str | None = None
    called_phone: str | None = None


def identify(users: UserStore, caller: str | None, called: str | None) -> dict:
    phone = person_number(caller, called)
    user = users.find(None, phone) if phone else None
    if user is None:
        return {"status": "unknown",
                "message": "Nie znam tego rozmówcy (brak numeru albo numer bez konta). Rozmawiaj bez profilu."}
    p = user.preferences
    return {"status": "success", "first_name": first_name(user), "user_name": user.name,
            "home_district": p.home_district or NO_DATA, "interests": p.interests,
            "step_free": p.step_free, "no_transfers": p.no_transfers,
            "reduced_ticket": effective_reduced_ticket(user), "language": p.language,
            "profile_text": profile_text(user)}


@router.post("/tools/identify-caller")
def identify_caller(body: IdentifyIn, users: Users) -> dict:
    """Kto dzwoni: imię i preferencje z konta przypisanego do numeru z połączenia (bez PIN-u)."""
    return identify(users, body.caller_phone, body.called_phone)


@router.post("/elevenlabs/init", tags=["narzędzia głosowe (ElevenAgents)"])
async def conversation_init(request: Request, users: Users) -> dict:
    """Webhook startu rozmowy telefonicznej (ElevenLabs „conversation initiation client data”).
    ElevenLabs wysyła caller_id, called_number, agent_id i call_sid; odpowiadamy zmiennymi do pierwszego
    zdania i promptu, żeby Mewa od razu przywitała rozmówcę po imieniu."""
    try:
        body = await request.json()
    except Exception:  # noqa: BLE001 – pusty albo zły JSON: rozmowa i tak ma ruszyć
        body = {}
    info = identify(users, body.get("caller_id"), body.get("called_number"))
    n = now()
    known = info["status"] == "success"
    return {
        "type": "conversation_initiation_client_data",
        "dynamic_variables": {
            "user_greeting": f", {info['first_name']}" if known else "",
            "user_name": info["first_name"] if known else "",
            "user_profile": info["profile_text"] if known else "nieznany rozmówca (bez konta)",
            "today": n.date().isoformat(),
            "weekday": ["poniedziałek", "wtorek", "środa", "czwartek", "piątek", "sobota", "niedziela"][n.weekday()],
            "now_time": n.strftime("%H:%M"),
            "profile": "telefon",
        },
    }


# --- dla aplikacji -------------------------------------------------------------------------


class ScheduleOut(BaseModel):
    user_name: str
    schedule: list[ScheduleItem]


@router.get("/user/schedule", response_model=ScheduleOut, tags=["terminarz"])
def user_schedule(users: Users, pin: str | None = None, phone: str | None = None,
                  date_: Annotated[date | None, Query(alias="date")] = None) -> ScheduleOut:
    """Terminarz użytkownika do podglądu na żywo w aplikacji (odpytywanie co kilka sekund)."""
    user = users.find(pin, phone)
    if user is None:
        raise HTTPException(401, "Nieznany PIN albo numer")
    return ScheduleOut(user_name=user.name, schedule=users.schedule(user.user_id, date_))


class RegisterIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    pin: str = Field(pattern=r"^\d{4}$")
    phone_number: str | None = None
    preferences: Preferences = Preferences()


@router.post("/users", response_model=User, status_code=201, tags=["terminarz"])
def register(body: RegisterIn, users: Users) -> User:
    try:
        return users.create(body.name, body.pin, body.phone_number, body.preferences)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
