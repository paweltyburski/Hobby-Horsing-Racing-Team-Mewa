"""Konta użytkowników i ich terminarz (aplikacja + telefon).

Jedno konto dla aplikacji i agenta telefonicznego:
- aplikacja: e-mail + hasło (token z `/auth/login`), profil i preferencje (`/me`),
- telefon: 4-cyfrowy PIN albo numer dzwoniącego (Caller ID z Twilio).
Preferencje ustawione w profilu działają też w rozmowie telefonicznej (np. „bez barier”).

Na hackathon: persony z zadania są zakładane przy starcie (dane fikcyjne, tylko do pokazu),
nowe konta tworzy `POST /auth/register` (aplikacja) albo `POST /api/users` (sam PIN).

W terminarzu są wyłącznie prawdziwe wydarzenia z serwisu danych (z `event_id` i linkiem źródła).
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import time as _time
from datetime import date, datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .config import SERVICE_DIR
from .util import canonical_district

SECRET = (os.getenv("AUTH_SECRET") or "mewa-dev-secret-zmien-w-produkcji").encode()
RESET_TTL_S = 30 * 60

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    user_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    email TEXT UNIQUE,
    password_hash TEXT,
    pin_hash TEXT UNIQUE,
    phone_number TEXT UNIQUE,
    preferences TEXT NOT NULL,
    student_status TEXT NOT NULL DEFAULT 'none',
    student_email TEXT,
    token_version INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS user_schedules (
    slot_id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(user_id),
    event_id TEXT NOT NULL,
    title TEXT NOT NULL,
    start_time TEXT NOT NULL,
    end_time TEXT NOT NULL,
    end_assumed INTEGER NOT NULL DEFAULT 0,
    lat REAL,
    lng REAL,
    where_label TEXT,
    source_url TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_sched_user ON user_schedules(user_id, start_time);
CREATE TABLE IF NOT EXISTS password_resets (
    token_hash TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    expires_at REAL NOT NULL,
    used INTEGER NOT NULL DEFAULT 0
);
"""

StudentStatus = Literal["none", "declared", "verified"]


class Preferences(BaseModel):
    """Stałe cechy osoby z profilu. Służą do wypełniania filtrów (`GET /me/filters`), planu dnia
    i odpowiedzi agenta telefonicznego. Puste = brak preferencji (bez filtra).

    Ustawienia jednego wyjścia (budżet, cena, pod dachem, odległość, godziny) nie należą do profilu:
    podaje się je w planerze / filtrach albo w rozmowie. Stare pola (`free_only`, `max_price_pln`,
    `day_budget_pln`, `indoor_preferred`, `max_distance_km`, `time_from`, `time_to`) są przyjmowane
    na wejściu dla zgodności ze starym frontendem i po cichu pomijane (`extra="ignore"`); tak samo przy
    odczycie starych danych z bazy."""

    model_config = ConfigDict(extra="ignore")

    home_district: str | None = Field(None, description="Dzielnica, z której zwykle rusza, w postaci kanonicznej "
                                                        "z `/districts`, np. „Wrzeszcz Górny” (potoczne nazwy są zamieniane)")
    interests: list[str] = Field(default_factory=list, examples=[["muzyka", "ruch"]],
                                 description="Klucze z `GET /profile/options` (muzyka, ruch, sztuka…)")
    step_free: bool = Field(False, description="Potrzebuje miejsc bez barier (wózek, laska, bez schodów)")
    no_transfers: bool = Field(False, description="Dojazdy bez przesiadek")
    reduced_ticket: bool = Field(False, description="Bilet ulgowy ZTM (np. senior). Status studenta daje ulgę "
                                                    "niezależnie od tego pola")
    language: str = Field("pl", description="Język rozmowy z Mewą (pl, en, uk…)")


class User(BaseModel):
    user_id: str
    name: str
    email: str | None = None
    phone_number: str | None = None
    has_pin: bool = Field(False, description="Ma PIN do rozmowy telefonicznej")
    student_status: StudentStatus = "none"
    student_email_domain: str | None = None
    preferences: Preferences
    created_at: datetime | None = None


def effective_reduced_ticket(user: User | None) -> bool:
    """Ulga ZTM: zaznaczona w profilu albo status studenta (zadeklarowany lub zweryfikowany)."""
    if user is None:
        return False
    return user.preferences.reduced_ticket or user.student_status in ("declared", "verified")


def _canonical(prefs: Preferences) -> Preferences:
    """Potoczna nazwa dzielnicy → kanoniczna („Orunia” → „Orunia - Święty Wojciech - Lipce”)."""
    return prefs.model_copy(update={"home_district": canonical_district(prefs.home_district)})


def _stored_preferences(raw: str) -> Preferences:
    """Preferencje z bazy: stare pola wypadają, dzielnica w postaci kanonicznej."""
    return _canonical(Preferences(**json.loads(raw or "{}")))


class ScheduleItem(BaseModel):
    slot_id: str
    event_id: str
    title: str
    start_time: datetime
    end_time: datetime
    end_assumed: bool = Field(False, description="Źródło nie podaje końca; do terminarza przyjęto 90 min")
    lat: float | None = None
    lng: float | None = None
    where: str | None = None
    source_url: str


# Persony z zadania (fikcyjne dane do pokazu). PIN-y, telefon, e-maile i hasło tylko testowe.
DEMO_PASSWORD = "mewa-demo"
DEMO_USERS = [
    ("usr_krystyna", "Pani Krystyna", "krystyna@mewa.demo", "4821", "+48500600700",
     Preferences(no_transfers=True, step_free=True, home_district="Orunia - Święty Wojciech - Lipce",
                 interests=["seniorzy", "warsztaty"], reduced_ticket=True)),
    ("usr_kuba", "Kuba", "kuba@mewa.demo", "1357", None,
     Preferences(home_district="Wrzeszcz Górny", interests=["muzyka", "ruch"], reduced_ticket=True)),
    ("usr_nowakowie", "Rodzina Nowaków", "nowakowie@mewa.demo", "2468", None,
     Preferences(step_free=True, home_district="Piecki-Migowo", interests=["rodzina"])),
    ("usr_olena", "Olena", "olena@mewa.demo", "3690", None,
     Preferences(language="uk", home_district="Przymorze Wielkie")),
]


def pin_hash(pin: str) -> str:
    return hmac.new(SECRET, pin.strip().encode(), hashlib.sha256).hexdigest()


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)
    return f"scrypt${salt.hex()}${dk.hex()}"


def check_password(password: str, stored: str | None) -> bool:
    if not stored:
        return False
    try:
        _, salt, dk = stored.split("$")
        got = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=2**14, r=8, p=1)
    except ValueError:
        return False
    return hmac.compare_digest(got.hex(), dk)


def normalize_email(email: str) -> str:
    email = (email or "").strip().lower()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise ValueError("Niepoprawny adres e-mail")
    return email


def normalize_phone(phone: str | None) -> str | None:
    """„500 600 700”, „0048500600700”, „+48 500-600-700” → „+48500600700”."""
    if not phone:
        return None
    digits = re.sub(r"\D", "", phone)
    if digits.startswith("0048"):
        digits = digits[4:]
    elif digits.startswith("48") and len(digits) == 11:
        digits = digits[2:]
    if len(digits) == 9:
        return "+48" + digits
    return "+" + digits if digits else None


class UserStore:
    def __init__(self, path: Path | str):
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._migrate()
        self._conn.executescript(SCHEMA)
        self._conn.commit()

    def _migrate(self) -> None:
        """Baza sprzed kont (tylko PIN, `pin_hash NOT NULL`): przebudowa tabeli users z zachowaniem danych."""
        cols = {r["name"] for r in self._conn.execute("PRAGMA table_info(users)")}
        if not cols or "email" in cols:
            return
        self._conn.executescript("""
            CREATE TABLE users_new (
                user_id TEXT PRIMARY KEY, name TEXT NOT NULL, email TEXT UNIQUE, password_hash TEXT,
                pin_hash TEXT UNIQUE, phone_number TEXT UNIQUE, preferences TEXT NOT NULL,
                student_status TEXT NOT NULL DEFAULT 'none', student_email TEXT,
                token_version INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL);
            INSERT INTO users_new(user_id, name, pin_hash, phone_number, preferences, created_at)
                SELECT user_id, name, pin_hash, phone_number, preferences, created_at FROM users;
            DROP TABLE users;
            ALTER TABLE users_new RENAME TO users;
        """)

    @classmethod
    def default(cls) -> "UserStore":
        return cls(os.getenv("MEWA_DB_PATH") or SERVICE_DIR / "var" / "mewa.sqlite")

    # --- użytkownicy ----------------------------------------------------------------

    def seed_demo(self) -> None:
        for user_id, name, email, pin, phone, prefs in DEMO_USERS:
            row = self._conn.execute("SELECT email FROM users WHERE user_id=?", (user_id,)).fetchone()
            if row is None:
                self._insert(user_id, name, pin, phone, prefs, email=email, password=DEMO_PASSWORD)
            elif row["email"] is None:  # baza sprzed kont: persona dostaje login i pełne preferencje
                self._conn.execute(
                    "UPDATE users SET email=?, password_hash=?, preferences=? WHERE user_id=?",
                    (email, hash_password(DEMO_PASSWORD), prefs.model_dump_json(), user_id))
        self._clean_stored_preferences()
        self._conn.commit()

    def _clean_stored_preferences(self) -> None:
        """Zapisuje na nowo preferencje w odchudzonym kształcie: bez starych pól (budżet, godziny…)
        i z kanoniczną nazwą dzielnicy. Zmiany użytkowników zostają; odczyt i tak czyści to samo."""
        for row in self._conn.execute("SELECT user_id, preferences FROM users").fetchall():
            try:
                clean = _stored_preferences(row["preferences"]).model_dump_json()
            except ValueError:
                continue  # uszkodzony wpis zostawiamy bez zmian
            if clean != row["preferences"]:
                self._conn.execute("UPDATE users SET preferences=? WHERE user_id=?", (clean, row["user_id"]))

    def _insert(self, user_id: str, name: str, pin: str | None, phone: str | None, prefs: Preferences,
                email: str | None = None, password: str | None = None) -> None:
        self._conn.execute(
            "INSERT INTO users(user_id, name, email, password_hash, pin_hash, phone_number, preferences, created_at)"
            " VALUES (?,?,?,?,?,?,?,?)",
            (user_id, name, email, hash_password(password) if password else None,
             pin_hash(pin) if pin else None, normalize_phone(phone), _canonical(prefs).model_dump_json(),
             datetime.now().isoformat(timespec="seconds")),
        )

    def _check_unique(self, user_id: str | None, pin: str | None = None, phone: str | None = None,
                      email: str | None = None) -> None:
        checks = [("pin_hash", pin_hash(pin) if pin else None, "Ten PIN jest już zajęty, wybierz inny"),
                  ("phone_number", phone, "Ten numer telefonu ma już konto"),
                  ("email", email, "Ten e-mail ma już konto")]
        for col, value, msg in checks:
            if value and self._conn.execute(f"SELECT 1 FROM users WHERE {col}=? AND user_id IS NOT ?",
                                            (value, user_id)).fetchone():
                raise ValueError(msg)

    def create(self, name: str, pin: str | None, phone: str | None, prefs: Preferences,
               email: str | None = None, password: str | None = None) -> User:
        phone_n = normalize_phone(phone)
        email_n = normalize_email(email) if email else None
        self._check_unique(None, pin, phone_n, email_n)
        user_id = "usr_" + secrets.token_hex(4)
        self._insert(user_id, name, pin, phone_n, prefs, email=email_n, password=password)
        self._conn.commit()
        return self.get(user_id)

    def _row_to_user(self, row: sqlite3.Row | None) -> User | None:
        if row is None:
            return None
        se = row["student_email"]
        return User(user_id=row["user_id"], name=row["name"], email=row["email"],
                    phone_number=row["phone_number"], has_pin=row["pin_hash"] is not None,
                    student_status=row["student_status"],
                    student_email_domain=se.split("@", 1)[1] if se else None,
                    preferences=_stored_preferences(row["preferences"]),
                    created_at=row["created_at"])

    def get(self, user_id: str) -> User | None:
        return self._row_to_user(self._conn.execute("SELECT * FROM users WHERE user_id=?", (user_id,)).fetchone())

    def find(self, pin: str | None = None, phone: str | None = None) -> User | None:
        """Telefon: najpierw PIN, potem numer dzwoniącego."""
        if pin and pin.strip():
            row = self._conn.execute("SELECT * FROM users WHERE pin_hash=?", (pin_hash(pin),)).fetchone()
            if row:
                return self._row_to_user(row)
        phone_n = normalize_phone(phone)
        if phone_n:
            row = self._conn.execute("SELECT * FROM users WHERE phone_number=?", (phone_n,)).fetchone()
            return self._row_to_user(row)
        return None

    # --- logowanie i hasło ----------------------------------------------------------

    def authenticate(self, email: str, password: str) -> User | None:
        try:
            email_n = normalize_email(email)
        except ValueError:
            return None
        row = self._conn.execute("SELECT * FROM users WHERE email=?", (email_n,)).fetchone()
        if row is None:
            check_password(password, _DUMMY_HASH)  # podobny czas odpowiedzi dla nieznanego e-maila
            return None
        return self._row_to_user(row) if check_password(password, row["password_hash"]) else None

    def check_user_password(self, user_id: str, password: str) -> bool:
        row = self._conn.execute("SELECT password_hash FROM users WHERE user_id=?", (user_id,)).fetchone()
        return bool(row) and check_password(password, row["password_hash"])

    def has_password(self, user_id: str) -> bool:
        row = self._conn.execute("SELECT password_hash FROM users WHERE user_id=?", (user_id,)).fetchone()
        return bool(row and row["password_hash"])

    def token_version(self, user_id: str) -> int | None:
        row = self._conn.execute("SELECT token_version FROM users WHERE user_id=?", (user_id,)).fetchone()
        return row["token_version"] if row else None

    def set_password(self, user_id: str, password: str) -> int:
        """Nowe hasło unieważnia wszystkie dotychczasowe tokeny (wylogowanie wszędzie). Zwraca nową wersję."""
        self._conn.execute("UPDATE users SET password_hash=?, token_version=token_version+1 WHERE user_id=?",
                           (hash_password(password), user_id))
        self._conn.commit()
        return self.token_version(user_id) or 0

    def create_reset(self, email: str) -> tuple[User, str] | None:
        """Token resetu hasła (jednorazowy, 30 min). None = nie ma konta z tym e-mailem."""
        try:
            email_n = normalize_email(email)
        except ValueError:
            return None
        row = self._conn.execute("SELECT * FROM users WHERE email=?", (email_n,)).fetchone()
        if row is None:
            return None
        token = secrets.token_urlsafe(24)
        self._conn.execute("INSERT INTO password_resets(token_hash, user_id, expires_at) VALUES (?,?,?)",
                           (pin_hash(token), row["user_id"], _time.time() + RESET_TTL_S))
        self._conn.commit()
        return self._row_to_user(row), token

    def use_reset(self, token: str) -> str | None:
        """Zużywa token resetu. Zwraca user_id albo None (zły, użyty albo przeterminowany)."""
        row = self._conn.execute("SELECT * FROM password_resets WHERE token_hash=?",
                                 (pin_hash(token),)).fetchone()
        if row is None or row["used"] or row["expires_at"] < _time.time():
            return None
        self._conn.execute("UPDATE password_resets SET used=1 WHERE token_hash=?", (row["token_hash"],))
        self._conn.commit()
        return row["user_id"]

    # --- profil ---------------------------------------------------------------------

    def update_profile(self, user_id: str, *, name: str | None = None, phone: str | None = None,
                       clear_phone: bool = False, preferences: Preferences | None = None) -> User:
        phone_n = normalize_phone(phone) if phone else None
        self._check_unique(user_id, phone=phone_n)
        sets, args = [], []
        if name is not None:
            sets.append("name=?")
            args.append(name)
        if phone_n or clear_phone:
            sets.append("phone_number=?")
            args.append(phone_n)
        if preferences is not None:
            sets.append("preferences=?")
            args.append(_canonical(preferences).model_dump_json())
        if sets:
            self._conn.execute(f"UPDATE users SET {', '.join(sets)} WHERE user_id=?", (*args, user_id))
            self._conn.commit()
        return self.get(user_id)

    def set_pin(self, user_id: str, pin: str | None) -> User:
        if pin:
            self._check_unique(user_id, pin=pin)
        self._conn.execute("UPDATE users SET pin_hash=? WHERE user_id=?",
                           (pin_hash(pin) if pin else None, user_id))
        self._conn.commit()
        return self.get(user_id)

    def set_student(self, user_id: str, status: StudentStatus, student_email: str | None = None) -> User:
        self._conn.execute("UPDATE users SET student_status=?, student_email=? WHERE user_id=?",
                           (status, student_email, user_id))
        self._conn.commit()
        return self.get(user_id)

    def delete(self, user_id: str) -> None:
        """Usunięcie konta z terminarzem i tokenami resetu (prawo do usunięcia danych)."""
        for table in ("user_schedules", "password_resets", "users"):
            self._conn.execute(f"DELETE FROM {table} WHERE user_id=?", (user_id,))
        self._conn.commit()

    # --- terminarz ------------------------------------------------------------------

    def schedule(self, user_id: str, day: date | None = None) -> list[ScheduleItem]:
        sql, args = "SELECT * FROM user_schedules WHERE user_id=?", [user_id]
        if day:
            sql += " AND substr(start_time, 1, 10)=?"
            args.append(day.isoformat())
        rows = self._conn.execute(sql + " ORDER BY start_time", args).fetchall()
        return [ScheduleItem(slot_id=r["slot_id"], event_id=r["event_id"], title=r["title"],
                             start_time=r["start_time"], end_time=r["end_time"],
                             end_assumed=bool(r["end_assumed"]), lat=r["lat"], lng=r["lng"],
                             where=r["where_label"], source_url=r["source_url"]) for r in rows]

    def add(self, user_id: str, item: ScheduleItem) -> None:
        self._conn.execute(
            "INSERT INTO user_schedules(slot_id, user_id, event_id, title, start_time, end_time, end_assumed,"
            " lat, lng, where_label, source_url, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (item.slot_id, user_id, item.event_id, item.title, item.start_time.isoformat(),
             item.end_time.isoformat(), int(item.end_assumed), item.lat, item.lng, item.where,
             item.source_url, datetime.now().isoformat()),
        )
        self._conn.commit()

    def remove(self, user_id: str, slot_id: str) -> bool:
        cur = self._conn.execute("DELETE FROM user_schedules WHERE user_id=? AND slot_id=?", (user_id, slot_id))
        self._conn.commit()
        return cur.rowcount > 0

    def close(self) -> None:
        self._conn.close()


_DUMMY_HASH = hash_password(secrets.token_hex(8))
