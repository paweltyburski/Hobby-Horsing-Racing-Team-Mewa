"""Klucz deduplikacji między źródłami: ten sam dzień + godzina + podobny tytuł.

Na razie prosty klucz (znormalizowany tytuł). TODO: fuzzy matching tytułów
i porównanie miejsca, gdy dojdą źródła agregujące (Jestem z Gdańska).
"""

from __future__ import annotations

from ..models import Event
from ..textutil import slug


def dedup_key(ev: Event) -> str:
    title = slug(ev.title).replace(" ", "")[:60]
    when = ev.start.strftime("%Y-%m-%dT%H:%M") if ev.start else ev.start_date.isoformat()
    return f"{when}|{title}"
