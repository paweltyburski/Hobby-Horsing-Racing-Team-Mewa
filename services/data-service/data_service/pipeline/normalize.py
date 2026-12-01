"""Normalizacja RawEvent → Event. Wspólna dla wszystkich źródeł, bez AI, bez zgadywania."""

from __future__ import annotations

import re
from datetime import date, datetime
from functools import lru_cache
from typing import Literal

import yaml

from ..adapters.base import SourceAdapter
from ..config import PACKAGE_DATA_DIR
from ..models import Accessibility, Event, Geo, Indoor, Price, RawEvent, SourceRef
from ..textutil import fold
from ..timeutil import TZ

# --- cena ----------------------------------------------------------------------------

_FREE = re.compile(
    r"bezplatn|nieodplatn|wstep\W{0,3}(?:wolny|bezplatny|darmowy)|wolny wstep|darmow"
    r"|\bfree\b|za darmo"
)
_PAID = re.compile(r"(?<!bez)platn|\bbilety? (?:do nabycia|w sprzedazy)")
_NUM = r"\d+(?:[.,]\d{1,2})?"
# „20 zł", „20,00 złotych", „25-40 zł", „80/100 zł"
_AMOUNT = re.compile(rf"({_NUM}(?:\s*[/\-–]\s*{_NUM})*)\s*(?:zl|pln|zlotych)\b")


def parse_price(raw: str | None) -> Price:
    if not raw:
        return Price(kind="unknown")
    text = fold(raw)
    amounts = [
        float(n.replace(",", "."))
        for group in _AMOUNT.findall(text)
        for n in re.findall(_NUM, group)
    ]
    free = bool(_FREE.search(text))
    if amounts:
        hi = max(amounts)
        if hi == 0:
            return Price(kind="free", min=0, max=0, raw=raw)
        lo = 0.0 if free else min(amounts)
        return Price(kind="paid", min=lo, max=hi, raw=raw)
    if free:
        return Price(kind="free", min=0, max=0, raw=raw)
    if _PAID.search(text):
        return Price(kind="paid", raw=raw)  # płatne, ale kwoty brak w źródle
    return Price(kind="unknown", raw=raw)


# --- kategorie -----------------------------------------------------------------------


@lru_cache
def load_categories() -> list[dict]:
    with open(PACKAGE_DATA_DIR / "categories.yaml", encoding="utf-8") as f:
        return yaml.safe_load(f)["categories"]


@lru_cache
def _category_patterns() -> list[tuple[str, re.Pattern[str]]]:
    out = []
    for cat in load_categories():
        kws = [fold(k) for k in cat.get("keywords") or []]
        if kws:
            out.append((cat["id"], re.compile(r"\b(?:" + "|".join(map(re.escape, kws)) + ")")))
    return out


def _match_keywords(text: str | None) -> str | None:
    if not text:
        return None
    folded = fold(text)
    for cat_id, pattern in _category_patterns():
        if pattern.search(folded):
            return cat_id
    return None


def classify(
    category_raw: str | None, title: str, category_map: dict[str, str]
) -> tuple[str, Literal["source", "derived"]]:
    if category_raw:
        mapped = category_map.get(category_raw.strip().lower())
        if mapped:
            return mapped, "source"
        by_raw = _match_keywords(category_raw)
        if by_raw:
            return by_raw, "source"
    by_title = _match_keywords(title)
    if by_title:
        return by_title, "derived"
    return "inne", "derived"


# --- dostępność ----------------------------------------------------------------------

_ACCESS_RULES: dict[str, re.Pattern[str]] = {
    "induction_loop": re.compile(r"petl\w* indukcyjn"),
    "elevator": re.compile(r"\bwind"),
    "toilet_accessible": re.compile(r"toalet\w* (?:dla|przystosowan)"),
    "step_free": re.compile(r"bez barier|bez schod|nie posiada barier|nie ma barier|brak barier|podjazd"
                           r"|dla osob na wozk|dostepn\w* dla wozk"),
    "sign_language": re.compile(r"\bpjm\b|jezyk\w* migow|tlumacz\w* migow"),
    "audio_description": re.compile(r"audiodeskrypc"),
    "declared_accessible": re.compile(r"dla osob z niepelnosprawn|wydarzenie dostepne"),
}


_NEGATION = re.compile(r"\b(?:brak\w*|bez|nie|niestety)\b")


NEGATION_WINDOW = 40  # znaków przed słowem, w których przeczenie odnosi się do niego


def parse_accessibility(raw: str | None, source_url: str) -> Accessibility | None:
    """Stwierdzenia z tekstu źródła: True = jest, False = źródło mówi wprost, że nie ma.
    Brak wzmianki = None. Przeczenie daleko w zdaniu (niepewne) też daje None, nie False."""
    if not raw:
        return None
    found: dict[str, bool] = {}
    # zdanie po zdaniu: „bez windy”, „brak PJM”, „nie będzie tłumaczone na … migowy” → False
    for clause in re.split(r"[.;,\n]+", fold(raw)):
        for k, rx in _ACCESS_RULES.items():
            for m in rx.finditer(clause):
                before = clause[: m.start()]
                if not _NEGATION.search(before):
                    found[k] = True
                    break
                if _NEGATION.search(before[-NEGATION_WINDOW:]) and k not in found:
                    found[k] = False
    return Accessibility(origin="source", raw=raw, source_url=source_url, **found)


# --- wydarzenie ----------------------------------------------------------------------


def normalize_event(
    adapter: SourceAdapter, raw: RawEvent, fetched_at: datetime, today: date
) -> Event | None:
    """None = rekord pomijamy (brak daty albo wydarzenie już się skończyło)."""
    if raw.start_date is None:
        return None
    end_date = raw.end_date or (raw.start_date if raw.end_time else None)
    if (end_date or raw.start_date) < today:
        return None

    start = (
        datetime.combine(raw.start_date, raw.start_time, tzinfo=TZ) if raw.start_time else None
    )
    end = (
        datetime.combine(end_date, raw.end_time, tzinfo=TZ)
        if end_date and raw.end_time
        else None
    )
    category, category_origin = classify(raw.category_raw, raw.title, adapter.category_map)

    return Event(
        id=f"{adapter.name}:{raw.source_event_id}",
        title=raw.title,
        start_date=raw.start_date,
        end_date=end_date,
        start=start,
        end=end,
        all_day=start is None,
        venue_name=raw.venue_name,
        address=raw.address,
        organizer=raw.organizer,
        geo=Geo(lat=raw.lat, lng=raw.lng, origin="source")
        if raw.lat is not None and raw.lng is not None
        else None,
        price=parse_price(raw.price_raw),
        category=category,
        category_origin=category_origin,
        category_raw=raw.category_raw,
        audience_raw=raw.audience_raw,
        indoor=Indoor(value=raw.indoor, origin="source" if raw.indoor is not None else None),
        accessibility=parse_accessibility(raw.accessibility_raw, raw.url),
        description_short=raw.description_short,
        image_url=raw.image_url,
        sources=[
            SourceRef(
                name=adapter.name,
                display_name=adapter.display_name,
                url=raw.url,
                fetched_at=fetched_at,
            )
        ],
    )
