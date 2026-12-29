"""Plan całego dnia (C1) z planem B na deszcz (C4).

Wejście: skąd ruszasz, od-do, budżet, zainteresowania. Wyjście: harmonogram bez nakładania,
z dojazdem (Transitous), przerwami i kosztem. Plan zmienia się prostym poleceniem
(`closer`, `no_evening`, `cheaper`, `indoor`, `more_active`, `replace:<id>`).

Zasady uczciwości:
- bierzemy tylko wydarzenia z godziną rozpoczęcia ze źródła i ze współrzędnymi,
- gdy źródło nie podaje końca, do układania przyjmujemy 90 min i mówimy to wprost („koniec: brak danych”),
- cena nieznana nie jest liczona do budżetu, tylko wypisana jako „sprawdź w źródle”.
"""

from __future__ import annotations

import secrets
from dataclasses import dataclass, replace
from datetime import date as Date, date, datetime, time, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from . import transit
from .contract import Event
from .datasource import DataService, get_data
from .util import TZ, fold, haversine_km, today_local
from .auth import Viewer, get_viewer
from .weather import get_weather

router = APIRouter(tags=["plan dnia"])

ASSUMED_MIN = 90
FLEX_MIN_WINDOW = 150  # okno od 2,5 h = punkt elastyczny (wizyta w dowolnym momencie)
FLEX_VISIT_MIN = 75
MAX_ITEMS = 4
MIN_BREAK_MIN = 30
MEAL_BREAK_MIN = 45

# słowa kluczowe zainteresowań → kategorie i frazy w tytule/tagach
INTERESTS: dict[str, dict] = {
    "muzyka": {"cats": {"muzyka"}, "words": ["koncert", "muzyk", "jazz", "piano", "fortepian", "chopin", "queen", "recital", "opera", "filharmon", "chór", "chor", "dj", "rock", "piosenk", "prywatk"]},
    "ruch": {"cats": {"sport", "taniec", "spacer"}, "words": ["bieg", "joga", "yoga", "taniec", "spacer", "rower", "fitness", "trening", "cyrk", "nordic", "pływ", "aktywn"]},
    "sztuka": {"cats": {"wystawa"}, "words": ["wystaw", "galeri", "sztuk", "muzeum", "malar", "fotograf"]},
    "teatr": {"cats": {"teatr"}, "words": ["teatr", "spektakl", "kabaret", "stand-up", "standup"]},
    "film": {"cats": {"film"}, "words": ["film", "kino", "seans", "pokaz"]},
    "warsztaty": {"cats": {"warsztaty"}, "words": ["warsztat", "ceramik", "rękodzie", "rekodziel", "zajęcia", "zajecia", "kurs"]},
    "nauka": {"cats": {"wyklad", "literatura"}, "words": ["wykład", "wyklad", "spotkanie autorskie", "nauk", "książ", "ksiaz", "dyskusj"]},
    "rodzina": {"cats": set(), "words": ["dzieci", "rodzin", "familij", "mikołaj", "mikolaj", "bajk"]},
    "seniorzy": {"cats": set(), "words": ["senior", "60+", "60 +"]},
    "jedzenie": {"cats": set(), "words": ["jarmark", "kulinar", "smak", "food", "degustac"]},
}


# --- modele ---------------------------------------------------------------------------


class StartPoint(BaseModel):
    lat: float
    lng: float
    label: str | None = Field(None, examples=["Zaspa"])


class PlanIn(BaseModel):
    start: StartPoint | None = None
    district: str | None = Field(None, description="Zamiast `start`: nazwa dzielnicy, np. „Zaspa-Młyniec”")
    date: Date | None = None
    from_time: time = time(12, 0)
    to_time: time = time(20, 0)
    budget_pln: float | None = Field(None, ge=0, description="Puste = bez limitu")
    interests: list[str] = Field(default_factory=list, examples=[["muzyka", "ruch"]])
    reduced_ticket: bool = Field(False, description="Bilet ulgowy (student, senior)")
    max_distance_km: float | None = Field(None, gt=0)
    prefer_indoor: bool = False
    indoor_only: bool = Field(False, description="Tylko wydarzenia pod dachem wg źródła (plan B na deszcz)")
    accessible_first: bool = Field(False, description="Wydarzenia z potwierdzoną dostępnością mają pierwszeństwo")
    no_transfers: bool = Field(False, description="Dojazdy tylko bez przesiadek (sprawdzane w rozkładzie)")
    routing: Literal["live", "estimate"] = Field("live", description="estimate = szybki szacunek bez sieci (głos)")
    simulate_rain: int | None = Field(None, ge=0, le=23, description="Demo: deszcz od tej godziny")
    exclude_ids: list[str] = Field(default_factory=list)
    include_ids: list[str] = Field(default_factory=list, description="Wydarzenia, które użytkownik chce mieć w planie („Do planu”)")
    only_ids: list[str] = Field(default_factory=list, description="Plan tylko z tych wydarzeń (np. sam dojazd na wybrane)")


class PlanItem(BaseModel):
    kind: Literal["travel", "event", "break"]
    start: str  # HH:MM
    end: str | None
    title: str
    detail: str | None = None
    event: Event | None = None
    cost_pln: float | None = None
    cost_known: bool = True
    assumed_end: bool = False
    estimated: bool = False
    rain_risk: bool = False
    transfers: int | None = None
    lat: float | None = None
    lng: float | None = None
    steps: list[dict] = Field(default_factory=list)


class PlanBItem(BaseModel):
    instead_of: str  # id wydarzenia z planu
    instead_of_title: str
    alternative: Event
    reason: str


class Plan(BaseModel):
    id: str
    params: PlanIn
    start_label: str
    items: list[PlanItem]
    total_cost_pln: float
    unknown_cost_titles: list[str]
    tickets: int
    ticket_price_pln: float
    ticket_source: str = transit.TICKET_SOURCE
    plan_b: list[PlanBItem]
    rain_hours: list[int]
    rain_simulated: bool
    summary: str
    change_summary: str | None = None
    warnings: list[str] = Field(default_factory=list)


class ChangeIn(BaseModel):
    command: str = Field(examples=["closer", "no_evening", "cheaper", "indoor", "more_active", "replace:jestemzgdanska:123"])


_plans: dict[str, Plan] = {}


# --- logika ---------------------------------------------------------------------------


@dataclass
class Cand:
    ev: Event
    start: datetime
    end: datetime
    assumed_end: bool
    price: float | None  # None = nieznana
    interest: int
    dist_km: float
    flexible: bool = False  # wystawa/jarmark: można przyjść w dowolnym momencie okna start..end
    visit_min: int = 0


def _interest_score(ev: Event, interests: list[str]) -> int:
    if not interests:
        return 1
    text = fold(" ".join(filter(None, [ev.title, ev.category_raw, ev.audience_raw, ev.description_short])))
    score = 0
    if "senior" in text and "seniorzy" not in [fold(i) for i in interests]:
        score -= 1  # zajęcia dla seniorów tylko, gdy ktoś o nie prosi
    for key in interests:
        spec = INTERESTS.get(fold(key)) or {"cats": set(), "words": [key]}
        if ev.category in spec["cats"] and ev.category_origin == "source":
            score += 3
        elif any(fold(w) in text for w in spec["words"]):
            score += 2
        elif ev.category in spec["cats"]:
            score += 1
    return score


def _price(ev: Event) -> float | None:
    if ev.price.kind == "free":
        return 0.0
    if ev.price.min is not None:
        return float(ev.price.min)
    return None


def _candidates(data: DataService, p: PlanIn, day: date, viewer: Viewer,
                start_lat: float, start_lng: float) -> list[Cand]:
    out = []
    win_from = datetime.combine(day, p.from_time, tzinfo=TZ)
    win_to = datetime.combine(day, p.to_time, tzinfo=TZ)
    for ev in data.events_for_day(day, viewer.allowed()):
        if ev.id in p.exclude_ids or not viewer.can_see(ev.visibility):
            continue
        if p.only_ids and ev.id not in p.only_ids:
            continue
        if ev.geo is None or ev.start is None:
            continue  # bez godziny ze źródła nie układamy (nie zgadujemy)
        if p.indoor_only and ev.indoor.value is not True:
            continue
        s_local = ev.start.astimezone(TZ)
        e_local = ev.end.astimezone(TZ) if ev.end else None
        multi_day = s_local.date() != day
        if multi_day:
            # wydarzenie wielodniowe: godziny dnia jak w źródle (np. wystawa 12:00–19:00)
            # (źródło pokazuje je na liście tego dnia z tą godziną)
            start = datetime.combine(day, s_local.time(), tzinfo=TZ)
            daily_end = e_local and e_local.time() > s_local.time()
            if not daily_end and not any(s.name == "jestemzgdanska" for s in ev.sources):
                continue  # godzina startu z pierwszego dnia (np. wernisaż), nie codzienna
            if daily_end:
                end, assumed = datetime.combine(day, e_local.time(), tzinfo=TZ), False
            else:
                end, assumed = start + timedelta(minutes=ASSUMED_MIN), True
        else:
            start = s_local
            assumed = e_local is None or e_local <= s_local
            end = start + timedelta(minutes=ASSUMED_MIN) if assumed else e_local
        flexible = not assumed and (end - start) >= timedelta(minutes=FLEX_MIN_WINDOW)
        if flexible:
            start, end = max(start, win_from), min(end, win_to)
            if end - start < timedelta(minutes=FLEX_VISIT_MIN):
                continue
        elif start < win_from or end > win_to + timedelta(minutes=15):
            continue
        price = _price(ev)
        if p.budget_pln is not None and price is not None and price > p.budget_pln:
            continue
        dist = haversine_km(start_lat, start_lng, ev.geo.lat, ev.geo.lng)
        if p.max_distance_km and dist > p.max_distance_km:
            continue
        out.append(Cand(ev, start, end, assumed, price, _interest_score(ev, p.interests), dist,
                        flexible=flexible, visit_min=FLEX_VISIT_MIN if flexible else 0))
    return out


def _score(c: Cand, p: PlanIn, rain_hours: set[int], wait_min: float, travel_min: float) -> float:
    s = c.interest * 10.0
    if p.interests and c.interest == 0:
        s -= 5  # nie pasuje do zainteresowań: tylko jako wypełnienie dnia
    if c.price == 0:
        s += 2
    if c.price is None:
        s -= 2  # nieznana cena: lepiej coś pewnego
    in_rain = any(h in rain_hours for h in range(c.start.hour, c.end.hour + 1))
    if in_rain or p.prefer_indoor:
        if c.ev.indoor.value is True:
            s += 6
        elif c.ev.indoor.value is None:
            s -= 4
    s -= travel_min / 12
    s -= max(0.0, wait_min) / 25
    if p.max_distance_km:
        s -= c.dist_km
    if c.ev.added_by == "organizator":
        s += 1
    if p.accessible_first and is_accessible(c.ev):
        s += 6
    elif p.accessible_first and c.ev.accessible is False:
        s -= 6  # źródło lub deklaracja miejsca mówi o barierach
    return s


def is_accessible(ev: Event) -> bool:
    """Potwierdzone ze źródła lub z tabeli miejsc (reguła w kontrakcie: `Event.accessible`)."""
    return ev.accessible is True


# Środek dzielnicy bywa w lesie albo w porcie, daleko od przystanku, i rozkład nie znajduje wtedy trasy.
# Dla tych dzielnic ruszamy z głównego przystanku (współrzędne z rozkładu ZTM przez Transitous).
START_STOPS = {
    "Oliwa": (54.41001, 18.56712),                             # Oliwa (pętla)
    "Orunia - Święty Wojciech - Lipce": (54.32327, 18.63179),  # Gościnna
    "Młyniska": (54.37456, 18.63132),                          # Twarda
    "Przeróbka": (54.35746, 18.68345),                         # Przeróbka
    "Krakowiec - Górki Zachodnie": (54.35477, 18.78216),       # Górki Zachodnie
}


def build_plan(data: DataService, p: PlanIn, viewer: Viewer, keep: list[str] | None = None) -> Plan:
    day = p.date or today_local()
    if p.start:
        s_lat, s_lng, label = p.start.lat, p.start.lng, p.start.label or "start"
    elif p.district:
        d = next((x for x in data.districts() if fold(x["name"]) == fold(p.district)
                  or fold(p.district) in fold(x["name"])), None)
        if d is None:
            raise HTTPException(400, f"Nie znam dzielnicy „{p.district}”")
        s_lat, s_lng = START_STOPS.get(d["name"], (d["lat"], d["lng"]))
        label = d["name"]
    else:
        raise HTTPException(400, "Podaj, skąd ruszasz: `start` albo `district`")
    if data.locate(s_lat, s_lng) is None:
        raise HTTPException(400, "Punkt startu poza Gdańskiem (zakres: tylko Gdańsk)")
    if p.to_time <= p.from_time:
        raise HTTPException(400, "Godzina końca musi być po godzinie startu")

    weather = get_weather(day, p.simulate_rain)
    rain_hours = {h.hour for h in weather.hours if h.rain}
    cands = _candidates(data, p, day, viewer, s_lat, s_lng)

    ticket_price = transit.TICKET_REDUCED_PLN if p.reduced_ticket else transit.TICKET_PLN
    tickets = 0
    start_t = datetime.combine(day, p.from_time, tzinfo=TZ)
    if day == today_local():
        start_t = max(start_t, datetime.now(TZ) + timedelta(minutes=10))
    chosen = _best_sequence(cands, p, rain_hours, start_t, s_lat, s_lng, ticket_price, list(keep or []) + p.include_ids)

    # składanie harmonogramu z prawdziwymi połączeniami
    items: list[PlanItem] = []
    cur_t = start_t
    cur_lat, cur_lng, cur_name = s_lat, s_lng, label
    total = 0.0
    unknown: list[str] = []
    for c in chosen:
        arrive_by = c.start - timedelta(minutes=5)
        if p.no_transfers:
            leg = transit.route(cur_lat, cur_lng, c.ev.geo.lat, c.ev.geo.lng, arrive_by=arrive_by, max_transfers=0)
        elif p.routing == "estimate":
            leg = transit.estimate_arrive_by(cur_lat, cur_lng, c.ev.geo.lat, c.ev.geo.lng, arrive_by)
        else:
            leg = transit.route(cur_lat, cur_lng, c.ev.geo.lat, c.ev.geo.lng, arrive_by=arrive_by)
        gap = (leg.depart - cur_t).total_seconds() / 60
        if gap >= MIN_BREAK_MIN and items:
            meal = 12 <= cur_t.hour <= 15 or 17 <= cur_t.hour <= 19
            items.append(PlanItem(kind="break", start=cur_t.strftime("%H:%M"), end=leg.depart.strftime("%H:%M"),
                                  title="Przerwa na posiłek" if meal and gap >= MEAL_BREAK_MIN else "Przerwa",
                                  detail=f"{round(gap)} min w okolicy: {cur_name}", lat=cur_lat, lng=cur_lng))
        cost = 0.0
        if leg.needs_ticket:
            cost = ticket_price
            tickets += 1
        total += cost
        items.append(PlanItem(kind="travel", start=leg.depart.strftime("%H:%M"), end=leg.arrive.strftime("%H:%M"),
                              title="Pieszo" if leg.mode == "walk" else "Komunikacja miejska",
                              detail=leg.summary, cost_pln=cost if cost else None, estimated=leg.estimated,
                              transfers=leg.transfers, steps=[s.__dict__ for s in leg.steps]))
        price_known = c.price is not None
        if price_known:
            total += c.price
        else:
            unknown.append(c.ev.title)
        in_rain = any(h in rain_hours for h in range(c.start.hour, c.end.hour + 1))
        items.append(PlanItem(kind="event", start=c.start.strftime("%H:%M"),
                              end=None if c.assumed_end else c.end.strftime("%H:%M"),
                              title=c.ev.title, event=c.ev, cost_pln=c.price, cost_known=price_known,
                              assumed_end=c.assumed_end, rain_risk=in_rain and c.ev.indoor.value is not True,
                              lat=c.ev.geo.lat, lng=c.ev.geo.lng,
                              detail=(c.ev.venue_name or c.ev.address or "")
                              + (" · wizyta ok. 75 min w godzinach podanych przez źródło" if c.flexible else "")))
        cur_t, cur_lat, cur_lng, cur_name = c.end, c.ev.geo.lat, c.ev.geo.lng, c.ev.venue_name or c.ev.address or "miejsce"

    plan_b = _plan_b(cands, chosen, rain_hours)
    warnings = []
    if not chosen:
        warnings.append("Nie znalazłam wydarzeń pasujących do tych warunków. Spróbuj szerszych godzin, większego budżetu albo innych zainteresowań.")
    if any(i.assumed_end for i in items if i.kind == "event"):
        warnings.append(f"Część źródeł nie podaje godziny końca; do układania planu przyjęłam {ASSUMED_MIN} min.")
    if unknown:
        warnings.append("Nie wliczam cen, których źródło nie podaje: sprawdź je pod linkiem.")
    chosen_ids = {c.ev.id for c in chosen}
    for ev_id in p.include_ids:
        if ev_id not in chosen_ids:
            c = next((c for c in cands if c.ev.id == ev_id), None)
            name = f"„{c.ev.title}”" if c else "Wybrane wydarzenie"
            warnings.append(f"{name} nie mieści się w tym planie (godziny, budżet albo dzień). Zmień godziny albo dzień.")

    plan = Plan(
        id=secrets.token_hex(4), params=p, start_label=label, items=items,
        total_cost_pln=round(total, 2), unknown_cost_titles=unknown, tickets=tickets,
        ticket_price_pln=ticket_price, plan_b=plan_b, rain_hours=sorted(rain_hours),
        rain_simulated=p.simulate_rain is not None,
        summary=_summary(items, total, unknown, label), warnings=warnings,
    )
    _plans[plan.id] = plan
    return plan


def _best_sequence(cands: list[Cand], p: PlanIn, rain_hours: set[int], start_t: datetime,
                   s_lat: float, s_lng: float, ticket_price: float, keep: list[str]) -> list[Cand]:
    """Przeszukanie w głąb: najlepsza kolejność do MAX_ITEMS wydarzeń bez nakładania, w budżecie.
    Wartość = suma ocen + premia za każde wydarzenie (pełniejszy dzień), kara za czekanie i dojazd."""
    cands = sorted(cands, key=lambda c: c.start)
    best: tuple[float, list[Cand]] = (float("-inf"), [])

    def go(cur_t, lat, lng, spent, seq, value, titles):
        nonlocal best
        if value > best[0]:
            best = (value, list(seq))
        if len(seq) >= MAX_ITEMS:
            return
        tried = 0
        for c in cands:
            if fold(c.ev.title) in titles or (not c.flexible and c.start < cur_t):
                continue
            mode, travel, _ = transit.estimate_minutes(lat, lng, c.ev.geo.lat, c.ev.geo.lng)
            arrive = cur_t + timedelta(minutes=travel + 5)
            if c.flexible:
                s = max(c.start, _ceil15(arrive))
                if s + timedelta(minutes=c.visit_min) > c.end:
                    continue
                slot = replace(c, start=s, end=s + timedelta(minutes=c.visit_min))
            else:
                if arrive > c.start + timedelta(minutes=5):
                    continue
                slot = c
            cost = (c.price or 0) + (ticket_price if mode == "transit" else 0)
            if p.budget_pln is not None and spent + cost > p.budget_pln:
                continue
            wait = (slot.start - cur_t).total_seconds() / 60 - travel
            gain = _score(slot, p, rain_hours, wait, travel) + 10 + (40 if c.ev.id in keep else 0)
            if c.flexible:
                gain -= 3  # wydarzenie o konkretnej godzinie jest ciekawsze niż „otwarte cały dzień”
            if gain <= 0 and c.ev.id not in keep:
                continue
            seq.append(slot)
            go(slot.end, c.ev.geo.lat, c.ev.geo.lng, spent + cost, seq, value + gain, titles | {fold(c.ev.title)})
            seq.pop()
            tried += 1
            if tried >= 10:
                break

    go(start_t, s_lat, s_lng, 0.0, [], 0.0, frozenset())
    return best[1]


def _ceil15(t: datetime) -> datetime:
    m = (15 - t.minute % 15) % 15
    return (t + timedelta(minutes=m)).replace(second=0, microsecond=0)


def _plan_b(cands: list[Cand], chosen: list[Cand], rain_hours: set[int]) -> list[PlanBItem]:
    out = []
    taken = {c.ev.id for c in chosen}
    for c in chosen:
        if c.ev.indoor.value is True:
            continue
        alts = [a for a in cands if a.ev.id not in taken and a.ev.indoor.value is True
                and abs((a.start - c.start).total_seconds()) <= 75 * 60]
        if not alts:
            continue
        alts.sort(key=lambda a: (-a.interest, abs((a.start - c.start).total_seconds()), a.dist_km))
        a = alts[0]
        taken.add(a.ev.id)
        reason = "pod dachem (wg źródła)"
        if any(h in rain_hours for h in range(c.start.hour, c.end.hour + 1)):
            reason += "; w tym czasie prognoza pokazuje deszcz"
        out.append(PlanBItem(instead_of=c.ev.id, instead_of_title=c.ev.title, alternative=a.ev, reason=reason))
    return out


def _summary(items: list[PlanItem], total: float, unknown: list[str], label: str) -> str:
    evs = [i for i in items if i.kind == "event"]
    if not evs:
        return "Brak planu dla tych warunków."
    parts = [f"{i.start} {i.title}" for i in evs]
    cost = f"{total:.0f} zł" + (" + ceny do sprawdzenia" if unknown else "")
    return f"Start: {label}. " + "; potem ".join(parts) + f". Koszt: {cost}."


def apply_change(data: DataService, plan: Plan, command: str, viewer: Viewer) -> Plan:
    p = plan.params.model_copy(deep=True)
    keep: list[str] = []
    ev_ids = [i.event.id for i in plan.items if i.kind == "event" and i.event]
    cmd = command.strip()
    if cmd == "closer":
        far = max((i.event.geo and haversine_km(*_start(plan, data), i.event.geo.lat, i.event.geo.lng)) or 0
                  for i in plan.items if i.kind == "event") if ev_ids else 5
        p.max_distance_km = max(1.0, round(far * 0.6, 1))
        what = f"szukam bliżej startu (do {p.max_distance_km} km)"
    elif cmd == "no_evening":
        p.to_time = min(p.to_time, time(18, 0))
        what = "plan kończy się najpóźniej o 18:00"
        keep = ev_ids
    elif cmd == "cheaper":
        cur = plan.total_cost_pln
        p.budget_pln = max(0.0, (min(p.budget_pln, cur) if p.budget_pln is not None else cur) - 10)
        what = f"budżet obniżony do {p.budget_pln:.0f} zł"
    elif cmd == "indoor":
        p.prefer_indoor = True
        what = "wybieram miejsca pod dachem"
        keep = ev_ids
    elif cmd == "more_active":
        p.interests = list(dict.fromkeys(["ruch", *p.interests]))
        what = "dodaję więcej ruchu"
    elif cmd.startswith("replace:"):
        rid = cmd.split(":", 1)[1]
        p.exclude_ids = [*p.exclude_ids, rid]
        keep = [i for i in ev_ids if i != rid]
        what = "wymieniam jeden punkt planu"
    else:
        raise HTTPException(400, "Nieznane polecenie. Dostępne: closer, no_evening, cheaper, indoor, more_active, replace:<id>")
    new = build_plan(data, p, viewer, keep=keep)
    if cmd == "closer" and not any(i.kind == "event" for i in new.items) and p.max_distance_km:
        for factor in (1.4, 1.8):  # nic bliżej: luzujemy promień, ale wciąż bliżej niż wcześniej
            p.max_distance_km = round(p.max_distance_km * factor, 1)
            new = build_plan(data, p, viewer, keep=keep)
            if any(i.kind == "event" for i in new.items):
                what = f"szukam bliżej startu (do {p.max_distance_km} km)"
                break
    old_t = {i.event.id: i.title for i in plan.items if i.kind == "event" and i.event}
    new_t = {i.event.id: i.title for i in new.items if i.kind == "event" and i.event}
    removed = [t for k, t in old_t.items() if k not in new_t]
    added = [t for k, t in new_t.items() if k not in old_t]
    diff = []
    if removed:
        diff.append("usunięte: " + ", ".join(removed))
    if added:
        diff.append("dodane: " + ", ".join(added))
    new.change_summary = what.capitalize() + (". " + "; ".join(diff) + "." if diff else ". Plan bez zmian w wydarzeniach.")
    _plans[new.id] = new
    return new


def _start(plan: Plan, data: DataService) -> tuple[float, float]:
    p = plan.params
    if p.start:
        return p.start.lat, p.start.lng
    d = next(x for x in data.districts() if x["name"] == plan.start_label)
    return START_STOPS.get(d["name"], (d["lat"], d["lng"]))


# --- API ------------------------------------------------------------------------------


Data = Annotated[DataService, Depends(get_data)]


@router.post("/plan", response_model=Plan)
def plan(body: PlanIn, data: Data, viewer: Annotated[Viewer, Depends(get_viewer)]) -> Plan:
    return build_plan(data, body, viewer)


@router.get("/plan/{plan_id}", response_model=Plan)
def get_plan(plan_id: str) -> Plan:
    if plan_id not in _plans:
        raise HTTPException(404, "Nie ma takiego planu")
    return _plans[plan_id]


@router.post("/plan/{plan_id}/change", response_model=Plan)
def change(plan_id: str, body: ChangeIn, data: Data,
           viewer: Annotated[Viewer, Depends(get_viewer)]) -> Plan:
    if plan_id not in _plans:
        raise HTTPException(404, "Nie ma takiego planu")
    return apply_change(data, _plans[plan_id], body.command, viewer)
