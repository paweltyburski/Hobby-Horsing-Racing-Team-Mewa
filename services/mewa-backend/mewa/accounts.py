"""Konto użytkownika w aplikacji: rejestracja, logowanie, reset hasła, profil, preferencje,
filtry wypełniane z profilu i status studenta.

To samo konto obsługuje agent telefoniczny (PIN / numer dzwoniącego), więc preferencje
z profilu działają też w rozmowie.

Reset hasła: na hackathonie nie wysyłamy maili. W trybie demo (`AUTH_DEMO_CODES=true`, domyślnie)
token resetu wraca w odpowiedzi `POST /auth/password/forgot`; w produkcji szedłby linkiem w mailu.
"""

from __future__ import annotations

import time as _time
from collections import defaultdict
from datetime import date as Date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field

from .auth import DEMO_CODES, StartIn, StartOut, VerifyIn, Viewer, _domain, check_student_code, get_viewer, \
    issue_token, start_student_code, viewer_for
from .datasource import DataService, DataServiceError, get_data
from .planner import INTERESTS
from .tools import resolve_district
from .users import Preferences, ScheduleItem, User, UserStore, effective_reduced_ticket
from .util import fold

router = APIRouter(tags=["konto"])

Data = Annotated[DataService, Depends(get_data)]
PASSWORD = Field(min_length=8, max_length=200, description="Min. 8 znaków")

INTEREST_LABELS = {
    "muzyka": "Muzyka i koncerty", "ruch": "Sport i ruch", "sztuka": "Wystawy i sztuka", "teatr": "Teatr",
    "film": "Film i kino", "warsztaty": "Warsztaty", "nauka": "Wykłady i spotkania",
    "rodzina": "Dla dzieci i rodzin", "seniorzy": "Dla seniorów", "jedzenie": "Jarmarki i kulinaria",
}
LANGUAGES = {"pl": "polski", "en": "English", "uk": "українська", "de": "Deutsch"}

# Prosta ochrona logowania: po 10 błędnych próbach na e-mail – 15 min przerwy (w pamięci procesu).
MAX_FAILS, LOCK_S = 10, 15 * 60
_fails: dict[str, list[float]] = defaultdict(list)


def get_users(request: Request) -> UserStore:
    return request.app.state.users


Users = Annotated[UserStore, Depends(get_users)]


def current_user(users: Users, viewer: Annotated[Viewer, Depends(get_viewer)]) -> User:
    """Zalogowane konto albo 401."""
    user = users.get(viewer.user_id) if viewer.user_id else None
    if user is None:
        raise HTTPException(401, "Zaloguj się")
    return user


Me = Annotated[User, Depends(current_user)]


# --- modele --------------------------------------------------------------------------


class RegisterIn(BaseModel):
    email: str = Field(examples=["ania@example.com"])
    password: str = PASSWORD
    name: str = Field(min_length=2, max_length=80)
    preferences: Preferences = Preferences()


class LoginIn(BaseModel):
    email: str
    password: str


class SessionOut(BaseModel):
    token: str = Field(description="Do nagłówka `Authorization: Bearer <token>`; ważny 7 dni")
    user: User
    viewer: Viewer


class ForgotIn(BaseModel):
    email: str


class ForgotOut(BaseModel):
    sent: bool = Field(description="True = link poszedł mailem (produkcja)")
    message: str
    demo_reset_token: str | None = Field(None, description="Tylko w trybie demo: token z linku w mailu")


class ResetIn(BaseModel):
    token: str
    new_password: str = PASSWORD


class ChangePasswordIn(BaseModel):
    current_password: str
    new_password: str = PASSWORD


class ProfilePatch(BaseModel):
    """Zmiana profilu: podane pola się zmieniają, pominięte zostają. `preferences` zastępuje całość."""

    name: str | None = Field(None, min_length=2, max_length=80)
    phone_number: str | None = Field(None, description="Pusty napis = usuń numer")
    preferences: Preferences | None = None


class PinIn(BaseModel):
    pin: str | None = Field(None, pattern=r"^\d{4}$", description="4 cyfry; null = usuń PIN")


class DeleteIn(BaseModel):
    password: str


class Option(BaseModel):
    id: str
    label: str


class ProfileOptions(BaseModel):
    interests: list[Option]
    districts: list[str]
    languages: list[Option]
    student_statuses: list[Option]


class AppFilters(BaseModel):
    only_accessible: bool = Field(description="„♿ Dostępne” z `step_free` w profilu")
    only_free: Literal[False] = Field(False, description="Przestarzałe, zawsze false: budżet/cena to ustawienie "
                                                         "jednego wyjścia, nie profilu. Zostaje dla starego frontendu")
    only_indoor: Literal[False] = Field(False, description="Przestarzałe, zawsze false (jak `only_free`)")


class PlanDefaults(BaseModel):
    district: str | None = Field(description="Kanoniczna nazwa dzielnicy z profilu; null = brak danych")
    interests: list[str]
    accessible_first: bool = Field(description="Z `step_free`")
    reduced_ticket: bool = Field(description="`reduced_ticket` z profilu LUB status studenta (declared/verified)")
    no_transfers: bool = Field(description="Z `no_transfers`")


class Filters(BaseModel):
    app: AppFilters = Field(description="Przełączniki filtrów w aplikacji (z profilu wynika tylko ♿ Dostępne)")
    events_query: dict = Field(description="Gotowe parametry do `GET /events` (bez daty)")
    plan: PlanDefaults = Field(description="Domyślne pola formularza „Ułóż mi dzień” (`POST /plan`); "
                                           "godziny, budżet i „pod dachem” ustawia się w planerze")
    notes: list[str] = Field(description="Czego nie dało się przełożyć na filtr i dlaczego")


class StudentOut(BaseModel):
    status: Literal["none", "declared", "verified"]
    email_domain: str | None
    can_verify: bool = Field(description="Czy da się zweryfikować mailem uczelnianym (POST /me/student/start)")
    demo_mode: bool


# --- pomocnicze ----------------------------------------------------------------------


def _session(users: UserStore, user: User) -> SessionOut:
    token = issue_token(user_id=user.user_id, version=users.token_version(user.user_id) or 0)
    return SessionOut(token=token, user=user, viewer=viewer_for(user))


def _bad_request(exc: ValueError) -> HTTPException:
    return HTTPException(400, str(exc))


def _districts(data: DataService) -> list[dict] | None:
    try:
        return data.districts()
    except DataServiceError:
        return None  # serwis danych niedostępny: nie blokujemy zapisu profilu


def validate_preferences(prefs: Preferences, data: DataService) -> Preferences:
    unknown = [i for i in prefs.interests if fold(i) not in INTERESTS]
    if unknown:
        raise HTTPException(400, f"Nieznane zainteresowania: {', '.join(unknown)}. Dozwolone: {', '.join(INTERESTS)}")
    if prefs.language not in LANGUAGES:
        raise HTTPException(400, f"Nieznany język: {prefs.language}")
    home = prefs.home_district.strip() if prefs.home_district and prefs.home_district.strip() else None
    if home:
        districts = _districts(data)
        # serwis danych niedostępny: zostają potoczne nazwy z listy aliasów, reszta bez zmian
        names = resolve_district(home, districts or [])
        if districts is not None and not names:
            raise HTTPException(400, f"Nie znam dzielnicy „{home}” w Gdańsku")
        home = names[0] if names else home
    return prefs.model_copy(update={"home_district": home,
                                    "interests": list(dict.fromkeys(fold(i) for i in prefs.interests))})


def build_filters(user: User, data: DataService) -> Filters:
    """Filtry wynikające wyłącznie ze stałej części profilu (dzielnica, zainteresowania, dostępność, ulga)."""
    prefs = user.preferences
    notes: list[str] = []
    query: dict = {}
    cats = [INTERESTS[i]["cats"] for i in prefs.interests if i in INTERESTS]
    if cats and all(cats):
        query["category"] = sorted(set().union(*cats))
    elif cats:
        notes.append("Część zainteresowań (np. rodzina, seniorzy) nie ma osobnej kategorii w źródłach, "
                     "więc nie zawężamy listy po kategorii; plan dnia uwzględnia je w kolejności.")
    district = None
    if prefs.home_district:
        districts = _districts(data) or []
        names = resolve_district(prefs.home_district, districts)
        center = next((d for d in districts if names and d["name"] == names[0]), None)
        if center:
            district = center["name"]
            query.update(lat=center["lat"], lng=center["lng"], sort="distance")
        else:
            notes.append(f"Nie udało się ustalić środka dzielnicy „{prefs.home_district}”.")
    if prefs.step_free:
        notes.append("„♿ Dostępne” pokazuje tylko wydarzenia z potwierdzoną dostępnością (pole `accessible`).")
    return Filters(
        app=AppFilters(only_accessible=prefs.step_free),
        events_query=query,
        plan=PlanDefaults(district=district, interests=prefs.interests, accessible_first=prefs.step_free,
                          reduced_ticket=effective_reduced_ticket(user), no_transfers=prefs.no_transfers),
        notes=notes,
    )


# --- logowanie ----------------------------------------------------------------------


@router.post("/auth/register", response_model=SessionOut, status_code=201)
def register(body: RegisterIn, users: Users, data: Data) -> SessionOut:
    """Nowe konto (e-mail + hasło). Od razu zalogowane."""
    prefs = validate_preferences(body.preferences, data)
    try:
        user = users.create(body.name.strip(), None, None, prefs, email=body.email, password=body.password)
    except ValueError as exc:
        raise _bad_request(exc) from exc
    return _session(users, user)


@router.post("/auth/login", response_model=SessionOut)
def login(body: LoginIn, users: Users) -> SessionOut:
    key = body.email.strip().lower()
    now = _time.time()
    _fails[key] = [t for t in _fails[key] if now - t < LOCK_S]
    if len(_fails[key]) >= MAX_FAILS:
        raise HTTPException(429, "Za dużo prób logowania. Spróbuj za kilkanaście minut albo zresetuj hasło.")
    user = users.authenticate(body.email, body.password)
    if user is None:
        _fails[key].append(now)
        raise HTTPException(401, "Zły e-mail lub hasło")
    _fails.pop(key, None)
    return _session(users, user)


@router.post("/auth/password/forgot", response_model=ForgotOut)
def forgot_password(body: ForgotIn, users: Users) -> ForgotOut:
    """Zawsze ta sama odpowiedź, czy konto istnieje, czy nie (nie zdradzamy, kto ma konto)."""
    found = users.create_reset(body.email)
    msg = "Jeśli to konto istnieje, wysłaliśmy link do ustawienia nowego hasła (ważny 30 minut)."
    if DEMO_CODES:
        return ForgotOut(sent=False, message=msg + " Tryb demo: maila nie wysyłamy, token jest w odpowiedzi.",
                         demo_reset_token=found[1] if found else None)
    return ForgotOut(sent=True, message=msg)


@router.post("/auth/password/reset", response_model=SessionOut)
def reset_password(body: ResetIn, users: Users) -> SessionOut:
    """Nowe hasło z tokenem z maila. Wylogowuje wszystkie urządzenia i loguje na nowo."""
    user_id = users.use_reset(body.token.strip())
    if user_id is None or users.get(user_id) is None:
        raise HTTPException(400, "Link do zmiany hasła jest zły albo wygasł. Poproś o nowy.")
    users.set_password(user_id, body.new_password)
    return _session(users, users.get(user_id))


@router.get("/profile/options", response_model=ProfileOptions)
def profile_options(data: Data) -> ProfileOptions:
    """Listy do formularza profilu (bez logowania)."""
    return ProfileOptions(
        interests=[Option(id=k, label=INTEREST_LABELS.get(k, k)) for k in INTERESTS],
        districts=sorted(d["name"] for d in (_districts(data) or [])),
        languages=[Option(id=k, label=v) for k, v in LANGUAGES.items()],
        student_statuses=[Option(id="none", label="Nie jestem studentem"),
                          Option(id="declared", label="Student (deklaracja)"),
                          Option(id="verified", label="Student zweryfikowany mailem uczelnianym")],
    )


# --- profil -------------------------------------------------------------------------


@router.get("/me", response_model=User)
def get_me(me: Me) -> User:
    return me


@router.patch("/me", response_model=User)
def update_me(body: ProfilePatch, me: Me, users: Users, data: Data) -> User:
    prefs = validate_preferences(body.preferences, data) if body.preferences is not None else None
    try:
        return users.update_profile(
            me.user_id, name=body.name.strip() if body.name else None,
            phone=body.phone_number or None, clear_phone=body.phone_number == "", preferences=prefs)
    except ValueError as exc:
        raise _bad_request(exc) from exc


@router.put("/me/preferences", response_model=User)
def set_preferences(body: Preferences, me: Me, users: Users, data: Data) -> User:
    return users.update_profile(me.user_id, preferences=validate_preferences(body, data))


@router.get("/me/filters", response_model=Filters)
def my_filters(me: Me, data: Data) -> Filters:
    """Filtry wyszukiwania i plan dnia wypełnione z preferencji profilu."""
    return build_filters(me, data)


@router.put("/me/password", response_model=SessionOut)
def change_password(body: ChangePasswordIn, me: Me, users: Users) -> SessionOut:
    """Zmiana hasła. Inne urządzenia zostają wylogowane, to dostaje nowy token."""
    if not users.check_user_password(me.user_id, body.current_password):
        raise HTTPException(400, "Obecne hasło się nie zgadza")
    users.set_password(me.user_id, body.new_password)
    return _session(users, users.get(me.user_id))


@router.put("/me/pin", response_model=User)
def set_pin(body: PinIn, me: Me, users: Users) -> User:
    """PIN do rozmowy z Mewą przez telefon."""
    try:
        return users.set_pin(me.user_id, body.pin)
    except ValueError as exc:
        raise _bad_request(exc) from exc


@router.delete("/me", status_code=204)
def delete_me(body: DeleteIn, me: Me, users: Users) -> Response:
    """Usuwa konto razem z terminarzem. Wymaga hasła."""
    if users.has_password(me.user_id) and not users.check_user_password(me.user_id, body.password):
        raise HTTPException(400, "Hasło się nie zgadza")
    users.delete(me.user_id)
    return Response(status_code=204)


@router.get("/me/schedule", response_model=list[ScheduleItem], tags=["terminarz"])
def my_schedule(me: Me, users: Users, date: Date | None = None) -> list[ScheduleItem]:
    """Terminarz zalogowanego konta (to samo, co agent zapisuje przez telefon).
    `?date=RRRR-MM-DD` – tylko ten dzień; bez parametru – wszystkie wpisy (rosnąco po starcie)."""
    return users.schedule(me.user_id, date)


# --- status studenta ----------------------------------------------------------------


def _student(user: User) -> StudentOut:
    return StudentOut(status=user.student_status, email_domain=user.student_email_domain,
                      can_verify=user.student_status != "verified", demo_mode=DEMO_CODES)


@router.get("/me/student", response_model=StudentOut)
def student_status(me: Me) -> StudentOut:
    return _student(me)


@router.post("/me/student/declare", response_model=StudentOut)
def student_declare(me: Me, users: Users) -> StudentOut:
    """„Jestem studentem” bez weryfikacji: widzi wydarzenia dla studentów."""
    if me.student_status == "verified":
        return _student(me)
    return _student(users.set_student(me.user_id, "declared"))


@router.post("/me/student/start", response_model=StartOut)
def student_start(body: StartIn, me: Me) -> StartOut:
    """Wysyła kod na mail uczelniany (tryb demo: kod w odpowiedzi)."""
    return start_student_code(body.email)


@router.post("/me/student/verify", response_model=StudentOut)
def student_verify(body: VerifyIn, me: Me, users: Users) -> StudentOut:
    email = check_student_code(body.email, body.code)
    _domain(email)
    return _student(users.set_student(me.user_id, "verified", email))


@router.delete("/me/student", response_model=StudentOut)
def student_clear(me: Me, users: Users) -> StudentOut:
    return _student(users.set_student(me.user_id, "none"))
