"""Deduplikacja między źródłami.

Dwa wydarzenia z RÓŻNYCH źródeł uznajemy za to samo, gdy:
- mają ten sam dzień rozpoczęcia,
- godziny różnią się o ≤ 15 min (albo któraś jest nieznana),
- jeśli oba mają GPS – są ≤ 1 km od siebie,
- tytuły są podobne (wspólne słowa ≥ 60% krótszego tytułu, min. 2 słowa;
  albo identyczne po normalizacji).

Scalanie: zostaje rekord, który był pierwszy; puste pola uzupełniamy wartościami z drugiego
źródła (każda wartość nadal pochodzi z prawdziwego źródła), linki z obu trafiają do `sources`.
"""

from __future__ import annotations

from datetime import timedelta

from ..geo import haversine_km
from ..models import Event
from ..textutil import slug

_STOP = {
    "dla", "oraz", "the", "and", "przy", "nad", "pod", "czyli", "lub", "albo", "jak",
    "gdansk", "gdansku", "gdanska", "wydarzenie", "zaprasza", "zapraszamy",
}
MAX_TIME_DIFF = timedelta(minutes=15)
MAX_DISTANCE_KM = 1.0


def dedup_key(ev: Event) -> str:
    title = slug(ev.title).replace(" ", "")[:60]
    when = ev.start.strftime("%Y-%m-%dT%H:%M") if ev.start else ev.start_date.isoformat()
    return f"{when}|{title}"


def title_tokens(title: str) -> set[str]:
    return {w for w in slug(title).split() if len(w) >= 3 and w not in _STOP}


def similar_titles(a: str, b: str) -> bool:
    if slug(a) == slug(b):
        return True
    ta, tb = title_tokens(a), title_tokens(b)
    if not ta or not tb:
        return False
    common = len(ta & tb)
    return common >= 2 and common / min(len(ta), len(tb)) >= 0.6


def same_event(a: Event, b: Event) -> bool:
    if a.start_date != b.start_date:
        return False
    if a.start and b.start and abs(a.start - b.start) > MAX_TIME_DIFF:
        return False
    if a.geo and b.geo and haversine_km(a.geo.lat, a.geo.lng, b.geo.lat, b.geo.lng) > MAX_DISTANCE_KM:
        return False
    return similar_titles(a.title, b.title)


def merge(existing: Event, new: Event) -> Event:
    """Uzupełnia puste pola `existing` wartościami z `new`. Niczego nie nadpisuje."""
    m = existing.model_copy(deep=True)
    for f in ("end_date", "end", "venue_id", "venue_name", "address", "organizer", "geo",
              "district", "audience_raw", "description_short", "accessibility", "category_raw",
              "image_url"):
        if getattr(m, f) is None and getattr(new, f) is not None:
            setattr(m, f, getattr(new, f))
    if m.start is None and new.start is not None:
        m.start, m.all_day = new.start, False
    if m.price.kind == "unknown" and new.price.kind != "unknown":
        m.price = new.price
    if m.indoor.value is None and new.indoor.value is not None:
        m.indoor = new.indoor
    if m.category == "inne" and new.category != "inne":
        m.category, m.category_origin = new.category, new.category_origin
    new_names = {s.name for s in new.sources}
    m.sources = [s for s in m.sources if s.name not in new_names] + new.sources
    return m
