"""Użytkownicy z PIN-em i ich terminarz (web + telefon).

Logowanie dla telefonu: 4-cyfrowy PIN albo numer dzwoniącego (Caller ID z Twilio).
Na hackathon: persony z zadania są zakładane przy starcie (dane fikcyjne, tylko do pokazu),
a nowe konta tworzy `POST /api/users`.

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
from datetime import date, datetime
from pathlib import Path

from pydantic import BaseModel, Field

from .config import SERVICE_DIR

SECRET = (os.getenv("AUTH_SECRET") or "mewa-dev-secret-zmien-w-produkcji").encode()

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    user_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    pin_hash TEXT NOT NULL UNIQUE,
    phone_number TEXT UNIQUE,
    preferences TEXT NOT NULL,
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
"""


class Preferences(BaseModel):
    no_transfers: bool = False
    step_free: bool = False
    language: str = "pl"
    home_district: str | None = None


class User(BaseModel):
    user_id: str
    name: str
    phone_number: str | None = None
    preferences: Preferences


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


# Persony z zadania (fikcyjne dane do pokazu). PIN-y i numer telefonu tylko testowe.
DEMO_USERS = [
    ("usr_krystyna", "Pani Krystyna", "4821", "+48500600700",
     Preferences(no_transfers=True, step_free=True, language="pl", home_district="Orunia")),
    ("usr_kuba", "Kuba", "1357", None,
     Preferences(language="pl", home_district="Wrzeszcz")),
    ("usr_nowakowie", "Rodzina Nowaków", "2468", None,
     Preferences(step_free=True, language="pl", home_district="Morena")),
    ("usr_olena", "Olena", "3690", None,
     Preferences(language="uk", home_district="Przymorze")),
]


def pin_hash(pin: str) -> str:
    return hmac.new(SECRET, pin.strip().encode(), hashlib.sha256).hexdigest()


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
        self._conn.executescript(SCHEMA)
        self._conn.commit()

    @classmethod
    def default(cls) -> "UserStore":
        return cls(os.getenv("MEWA_DB_PATH") or SERVICE_DIR / "var" / "mewa.sqlite")

    # --- użytkownicy ----------------------------------------------------------------

    def seed_demo(self) -> None:
        for user_id, name, pin, phone, prefs in DEMO_USERS:
            if self._conn.execute("SELECT 1 FROM users WHERE user_id=?", (user_id,)).fetchone():
                continue
            self._insert(user_id, name, pin, phone, prefs)
        self._conn.commit()

    def _insert(self, user_id: str, name: str, pin: str, phone: str | None, prefs: Preferences) -> None:
        self._conn.execute(
            "INSERT INTO users(user_id, name, pin_hash, phone_number, preferences, created_at) VALUES (?,?,?,?,?,?)",
            (user_id, name, pin_hash(pin), normalize_phone(phone), prefs.model_dump_json(),
             datetime.now().isoformat()),
        )

    def create(self, name: str, pin: str, phone: str | None, prefs: Preferences) -> User:
        if self._conn.execute("SELECT 1 FROM users WHERE pin_hash=?", (pin_hash(pin),)).fetchone():
            raise ValueError("Ten PIN jest już zajęty, wybierz inny")
        phone_n = normalize_phone(phone)
        if phone_n and self._conn.execute("SELECT 1 FROM users WHERE phone_number=?", (phone_n,)).fetchone():
            raise ValueError("Ten numer telefonu ma już konto")
        user_id = "usr_" + secrets.token_hex(4)
        self._insert(user_id, name, pin, phone_n, prefs)
        self._conn.commit()
        return self.get(user_id)

    def _row_to_user(self, row: sqlite3.Row | None) -> User | None:
        if row is None:
            return None
        return User(user_id=row["user_id"], name=row["name"], phone_number=row["phone_number"],
                    preferences=Preferences(**json.loads(row["preferences"])))

    def get(self, user_id: str) -> User | None:
        return self._row_to_user(self._conn.execute("SELECT * FROM users WHERE user_id=?", (user_id,)).fetchone())

    def find(self, pin: str | None = None, phone: str | None = None) -> User | None:
        """Najpierw PIN, potem numer dzwoniącego."""
        if pin and pin.strip():
            row = self._conn.execute("SELECT * FROM users WHERE pin_hash=?", (pin_hash(pin),)).fetchone()
            if row:
                return self._row_to_user(row)
        phone_n = normalize_phone(phone)
        if phone_n:
            row = self._conn.execute("SELECT * FROM users WHERE phone_number=?", (phone_n,)).fetchone()
            return self._row_to_user(row)
        return None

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
