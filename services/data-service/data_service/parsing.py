"""Wspólne parsery dla adapterów: HTML → linie, polskie daty, godziny.

Zasada: jeśli tekstu nie da się jednoznacznie sparsować → None. Nie zgadujemy.
"""

from __future__ import annotations

import html as html_lib
import re
from datetime import date, time

from .textutil import fold

# --- HTML ---------------------------------------------------------------------------------

_BLOCK_END = re.compile(r"(?i)<\s*(?:br\s*/?|/p|/div|/li|/h\d|/tr)\s*>")
_TAG = re.compile(r"<[^>]+>")
_WS = re.compile(r"[ \t  ]+")


def html_to_lines(fragment: str | None) -> list[str]:
    if not fragment:
        return []
    text = _BLOCK_END.sub("\n", fragment)
    text = html_lib.unescape(_TAG.sub(" ", text))
    lines = (_WS.sub(" ", line).strip() for line in text.splitlines())
    return [line for line in lines if line]


def html_to_text(fragment: str | None) -> str | None:
    lines = html_to_lines(fragment)
    return " ".join(lines) if lines else None


def labeled_value(lines: list[str], *labels: str) -> str | None:
    """Wartość z linii „Etykieta: wartość" (bez polskich znaków i wielkości liter w etykiecie)."""
    wanted = [fold(label) for label in labels]
    for line in lines:
        head, sep, rest = line.partition(":")
        if sep and fold(head).strip() in wanted and rest.strip():
            return rest.strip()
    return None


def truncate(text: str | None, limit: int = 300) -> str | None:
    if not text or len(text) <= limit:
        return text
    cut = text[:limit].rsplit(" ", 1)[0]
    return cut + "…"


# --- daty ---------------------------------------------------------------------------------

MONTHS = {
    "stycznia": 1, "lutego": 2, "marca": 3, "kwietnia": 4, "maja": 5, "czerwca": 6,
    "lipca": 7, "sierpnia": 8, "wrzesnia": 9, "pazdziernika": 10, "listopada": 11,
    "grudnia": 12,
    "styczen": 1, "luty": 2, "marzec": 3, "kwiecien": 4, "maj": 5, "czerwiec": 6,
    "lipiec": 7, "sierpien": 8, "wrzesien": 9, "pazdziernik": 10, "listopad": 11,
    "grudzien": 12,
}
_MONTH_RX = "|".join(sorted(MONTHS, key=len, reverse=True))
_DASH = re.compile(r"\s*[-–—]\s*")

_D = r"(\d{1,2})"
_Y = r"(\d{4})"
_NUM_RANGE_FULL = re.compile(rf"\b{_D}\.{_D}\.{_Y}-{_D}\.{_D}\.{_Y}\b")      # 20.11.2026-24.01.2027
_NUM_RANGE_DM = re.compile(rf"\b{_D}\.{_D}-{_D}\.{_D}\.{_Y}\b")              # 28.11-3.12.2026
_NUM_RANGE_D = re.compile(rf"\b{_D}-{_D}\.{_D}\.{_Y}\b")                     # 9-13.12.2026
_NUM_SINGLE = re.compile(rf"\b{_D}\.{_D}\.{_Y}\b")                           # 4.12.2026
_TXT_RANGE_FULL = re.compile(rf"\b{_D} ({_MONTH_RX})(?: {_Y})?-{_D} ({_MONTH_RX}) {_Y}\b")
_TXT_RANGE_D = re.compile(rf"\b{_D}-{_D} ({_MONTH_RX}) {_Y}\b")              # 9-13 grudnia 2026
_TXT_SINGLE = re.compile(rf"\b{_D} ({_MONTH_RX})(?: {_Y})?\b")               # 6 grudnia 2026


def _mk(y: int | str, m: int | str, d: int | str) -> date | None:
    try:
        return date(int(y), int(m), int(d))
    except ValueError:
        return None


def parse_date_range(text: str | None, default_year: int | None = None) -> tuple[date, date | None] | None:
    """Zwraca (początek, koniec|None). Rok wymagany w formatach liczbowych;
    w słownych można podać default_year (np. listy bez roku)."""
    if not text:
        return None
    t = _DASH.sub("-", fold(text))

    if m := _NUM_RANGE_FULL.search(t):
        d1, mo1, y1, d2, mo2, y2 = m.groups()
        return _pair(_mk(y1, mo1, d1), _mk(y2, mo2, d2))
    if m := _NUM_RANGE_DM.search(t):
        d1, mo1, d2, mo2, y = m.groups()
        y1 = int(y) - 1 if int(mo1) > int(mo2) else int(y)
        return _pair(_mk(y1, mo1, d1), _mk(y, mo2, d2))
    if m := _NUM_RANGE_D.search(t):
        d1, d2, mo, y = m.groups()
        return _pair(_mk(y, mo, d1), _mk(y, mo, d2))
    if m := _TXT_RANGE_FULL.search(t):
        d1, mo1, y1, d2, mo2, y2 = m.groups()
        y1 = y1 or (int(y2) - 1 if MONTHS[mo1] > MONTHS[mo2] else y2)
        return _pair(_mk(y1, MONTHS[mo1], d1), _mk(y2, MONTHS[mo2], d2))
    if m := _TXT_RANGE_D.search(t):
        d1, d2, mo, y = m.groups()
        return _pair(_mk(y, MONTHS[mo], d1), _mk(y, MONTHS[mo], d2))
    if m := _NUM_SINGLE.search(t):
        d, mo, y = m.groups()
        single = _mk(y, mo, d)
        return (single, None) if single else None
    if m := _TXT_SINGLE.search(t):
        d, mo, y = m.groups()
        year = y or default_year
        if year is None:
            return None
        single = _mk(year, MONTHS[mo], d)
        return (single, None) if single else None
    return None


def _pair(a: date | None, b: date | None) -> tuple[date, date | None] | None:
    if a is None or b is None or b < a:
        return None
    return (a, None) if a == b else (a, b)


# --- godziny ------------------------------------------------------------------------------

_TIME = r"([01]?\d|2[0-3])[:.]([0-5]\d)"
_TIME_RANGE = re.compile(rf"{_TIME}(?:\s*(?:-|do)\s*{_TIME})?")
_TIME_COLON_RANGE = re.compile(r"([01]?\d|2[0-3]):([0-5]\d)(?:\s*(?:-|do)\s*([01]?\d|2[0-3]):([0-5]\d))?")


def parse_times(text: str | None) -> list[tuple[time, time | None]]:
    """Godziny z tekstu: „godz. 18:00-20:00" → [(18:00, 20:00)], „godz. 18:00 i 20:00" → 2 pozycje.
    Bez słowa „godz." akceptujemy tylko format z dwukropkiem (żeby nie pomylić z datą 03.12)."""
    if not text:
        return []
    t = _DASH.sub("-", fold(text))
    idx = t.find("godz")
    if idx >= 0:
        segment, rx = t[idx:], _TIME_RANGE
    else:
        segment, rx = t, _TIME_COLON_RANGE
    out = []
    for h1, m1, h2, m2 in rx.findall(segment):
        start = time(int(h1), int(m1))
        end = time(int(h2), int(m2)) if h2 else None
        out.append((start, end))
    return out
