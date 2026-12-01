"""gdansk.pl – Wydarzenia (oficjalny kalendarz miasta, GCM). Scraping HTML.

Szczegóły źródła: docs/SOURCES.md, sekcja B1. Jak pobieramy:
1. Strony list renderowane na serwerze: `/wydarzenia` (polecane + sekcje) oraz strony kategorii
   `/wydarzenia/{slug}` (koncerty, teatr, wystawy…). Kalendarz „Zaplanuj swój czas" i `/hapi/…`
   korzystają z API wymagającego JWT – tego NIE używamy. Karty na listach mają id, tytuł
   i datę bez roku; rok szacujemy tylko po to, żeby nie pobierać szczegółów spoza okna.
2. Strona szczegółów każdego wydarzenia z okna (limit MAX_DETAILS): kategoria, tytuł, „Data:"
   (z rokiem, także zakresy), „Godzina:", „Miejsce:", „Wstęp:", „Organizator:", opis, og:image
   i współrzędne pinezki mapy. Rekord powstaje ze strony szczegółów (rok jest pewny). Lista dni
   („5 i 12 grudnia") = osobny rekord na każdy dzień. Wyjątek: gdy szczegóły podają tylko dzień
   początku, a karta zakres („30 listopada - 6 grudnia"), koniec zakresu bierzemy z karty.
   Link kategorii ze szczegółów dopisuje nowe strony kategorii do pobrania.

Bez zgadywania: brak „Godzina:" = None; godzina 00:xx to wartość zastępcza CMS (np. „00:11"
dla koncertu) → None. Wydarzenie wielodniowe = jeden rekord start_date..end_date.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from datetime import date, time, timedelta
from typing import Iterable

from selectolax.lexbor import LexborHTMLParser as HTMLParser

from ..models.raw import RawEvent
from ..parsing import MONTHS, html_to_text, parse_date_range, parse_times, truncate
from ..textutil import fold
from .base import FetchContext, RawPage, SourceAdapter, register

log = logging.getLogger(__name__)

BASE = "https://www.gdansk.pl"
LIST_URL = f"{BASE}/wydarzenia"
# strony kategorii (sprawdzone 2026-12-01); kolejne dopisuje link kategorii ze stron szczegółów
SEED_CATEGORIES = [
    "koncerty", "teatr-film", "opera", "sport-rekreacja", "wystawy", "warsztaty", "spotkania",
    "konferencje-wyklady", "targi", "okolicznosciowe",
]
MAX_DETAILS = 200

_ID = re.compile(r",w,(\d+)$")
_CATEGORY_HREF = re.compile(r"/wydarzenia/([a-z-]+)/?$")
_POSITION = re.compile(r"const position = \{\s*lat:\s*(-?\d+(?:\.\d+)?),\s*lng:\s*(-?\d+(?:\.\d+)?)\s*\}")
_DAY_MONTH = re.compile(rf"(\d{{1,2}})\s+({'|'.join(sorted(MONTHS, key=len, reverse=True))})\b")


@dataclass
class Card:
    event_id: str
    url: str
    title: str | None
    date_text: str | None


@dataclass
class Detail:
    title: str | None = None
    category: str | None = None
    category_slug: str | None = None
    fields: dict[str, str] = field(default_factory=dict)  # „Data", „Godzina", „Miejsce"…
    description: str | None = None
    image: str | None = None
    lat: float | None = None
    lng: float | None = None


def _event_id(href: str) -> str | None:
    m = _ID.search(href.split("?")[0])
    return m.group(1) if m else None


def parse_cards(html: str) -> list[Card]:
    """Karty wydarzeń z listy (bez powtórzeń – ta sama karta bywa w kilku sekcjach)."""
    tree = HTMLParser(html)
    out: dict[str, Card] = {}
    for a in tree.css('a[href*=",w,"]'):
        href = (a.attributes.get("href") or "").strip()
        event_id = _event_id(href)
        if not event_id or event_id in out:
            continue
        title = a.css_first(".title")
        when = a.css_first(".date")
        out[event_id] = Card(
            event_id=event_id,
            url=href if href.startswith("http") else f"{BASE}/{href.lstrip('/')}",
            title=title.text(strip=True) if title else None,
            date_text=when.text(separator=" ", strip=True) if when else None,
        )
    return list(out.values())


def card_span(text: str | None, today: date) -> tuple[date, date] | None:
    """Przybliżony zakres dat karty (karty nie mają roku) – tylko do filtrowania okna."""
    if not text:
        return None
    found = _DAY_MONTH.findall(fold(text))
    if not found:
        return None

    def guess(day: str, month: str) -> date | None:
        for year in (today.year, today.year + 1):
            try:
                d = date(year, MONTHS[month], int(day))
            except ValueError:
                return None
            if d >= today - timedelta(days=180):
                return d
        return None

    start, end = guess(*found[0]), guess(*found[-1])
    if start is None or end is None:
        return None
    if end < start:
        end = end.replace(year=end.year + 1)
    return start, end


def parse_detail(html: str) -> Detail:
    tree = HTMLParser(html)
    detail = Detail()
    box = tree.css_first(".event-details")
    if box is None:
        return detail
    h1 = box.css_first("h1")
    detail.title = re.sub(r"\s+", " ", h1.text(separator=" ")).strip() or None if h1 else None
    cat = box.css_first('div > a[href*="/wydarzenia/"]')
    if cat is not None:
        detail.category = cat.text(strip=True) or None
        m = _CATEGORY_HREF.search(cat.attributes.get("href") or "")
        detail.category_slug = m.group(1) if m else None
    for div in box.css("div.font-size-1 > div"):
        label = div.css_first("span")
        if label is None:
            continue
        name, sep, value = re.sub(r"\s+", " ", div.text(separator=" ")).strip().partition(":")
        if sep and name.strip() and value.strip():
            detail.fields[name.strip()] = value.strip()

    content = tree.css_first(".article-content")
    if content is not None:
        for node in content.css("script, style"):
            node.decompose()
        detail.description = truncate(html_to_text(content.html))
    og = tree.css_first('meta[property="og:image"]')
    detail.image = (og.attributes.get("content") or "").strip() or None if og else None
    m = _POSITION.search(html)
    if m:
        lat, lng = float(m.group(1)), float(m.group(2))
        if lat and lng:
            detail.lat, detail.lng = lat, lng
    return detail


def _start_time(text: str | None) -> tuple[time | None, time | None]:
    times = parse_times(f"godz. {text}") if text else []
    if not times:
        return None, None
    start, end = times[0]
    if start.hour == 0:  # wartość zastępcza w CMS (np. „00:11")
        return None, None
    return start, end


_DAY_LIST = re.compile(r"^((?:\d{1,2}\s*(?:,|\bi\b)\s*)+\d{1,2})\s+([a-z]+)\s+(\d{4})\b")


def parse_dates(text: str | None, card_text: str | None = None) -> list[tuple[date, date | None]]:
    """Terminy z pola „Data:". „5 i 12 grudnia 2026 r." → dwa osobne dni.
    Gdy szczegóły podają jeden dzień, a karta na liście zakres („30 listopada - 6 grudnia"),
    koniec bierzemy z karty (źródło tak to pokazuje; rok = najbliższy od daty początku)."""
    if not text:
        return []
    m = _DAY_LIST.match(fold(text).strip())
    if m and m.group(2) in MONTHS:
        out = []
        for day in re.findall(r"\d{1,2}", m.group(1)):
            try:
                out.append((date(int(m.group(3)), MONTHS[m.group(2)], int(day)), None))
            except ValueError:
                return []
        return sorted(set(out))
    rng = parse_date_range(text)
    if rng is None:
        return []
    start, end = rng
    if end is None and card_text:
        found = _DAY_MONTH.findall(fold(card_text))
        if len(found) == 2 and (int(found[0][0]), MONTHS[found[0][1]]) == (start.day, start.month):
            day, month = int(found[1][0]), MONTHS[found[1][1]]
            for year in (start.year, start.year + 1):
                try:
                    candidate = date(year, month, day)
                except ValueError:
                    break
                if candidate > start:
                    end = candidate
                    break
    return [(start, end)]


def build_events(event_id: str, url: str, detail: Detail, today: date, until: date,
                 card_text: str | None = None) -> list[RawEvent]:
    if not detail.title:
        return []
    dates = parse_dates(detail.fields.get("Data"), card_text)
    if not dates:
        log.info("[gdanskpl] %s: nie rozpoznano daty %r", url, detail.fields.get("Data"))
        return []
    start_time, end_time = _start_time(detail.fields.get("Godzina"))
    place = detail.fields.get("Miejsce")
    entry = detail.fields.get("Wstęp")
    out = []
    for start, end in dates:
        if (end or start) < today or start >= until:
            continue
        out.append(RawEvent(
            source_event_id=event_id if len(dates) == 1 else f"{event_id}@{start.isoformat()}",
            url=url,
            title=detail.title,
            start_date=start,
            start_time=start_time,
            end_date=end,
            end_time=end_time if end is None else None,
            venue_name=place.split(",")[0].strip() if place else None,
            address=place if place and re.search(r"\d", place) else None,
            organizer=detail.fields.get("Organizator"),
            lat=detail.lat,
            lng=detail.lng,
            price_raw=f"Wstęp: {entry}" if entry else None,
            category_raw=detail.category,
            description_short=detail.description,
            image_url=detail.image,
        ))
    return out


@register
class GdanskPlAdapter(SourceAdapter):
    name = "gdanskpl"
    display_name = "gdansk.pl – Wydarzenia"
    homepage = LIST_URL
    refresh_every = timedelta(hours=6)
    category_map = {
        "koncerty": "muzyka",
        "wystawy": "wystawa",
        "warsztaty": "warsztaty",
        "spotkania": "spotkanie",
        "konferencje/wykłady": "wyklad",
        "sport/rekreacja": "sport",
        "opera/balet": "muzyka",
    }

    def fetch(self, ctx: FetchContext) -> Iterable[RawPage]:
        window = {"today": ctx.today.isoformat(), "until": ctx.until.isoformat()}
        lists = [LIST_URL] + [f"{LIST_URL}/{slug}" for slug in SEED_CATEGORIES]
        seen_lists: set[str] = set()
        details: dict[str, Card] = {}
        done: set[str] = set()

        while lists or len(done) < len(details):
            while lists:
                url = lists.pop(0)
                if url in seen_lists:
                    continue
                seen_lists.add(url)
                try:
                    page = ctx.http.get(url, meta={"kind": "list"})
                except Exception as exc:  # noqa: BLE001 – brak jednej kategorii nie psuje reszty
                    log.warning("[%s] lista %s: %s", self.name, url, exc)
                    continue
                yield page
                for card in parse_cards(page.text()):
                    span = card_span(card.date_text, ctx.today)
                    if span and (span[1] < ctx.today or span[0] >= ctx.until):
                        continue
                    if len(details) < MAX_DETAILS:
                        details.setdefault(card.event_id, card)

            for event_id, card in list(details.items()):
                if event_id in done:
                    continue
                done.add(event_id)
                meta = {"kind": "detail", "id": event_id, "card_date": card.date_text, **window}
                try:
                    page = ctx.http.get(card.url, meta=meta)
                except Exception as exc:  # noqa: BLE001
                    log.warning("[%s] szczegóły %s: %s", self.name, card.url, exc)
                    continue
                yield page
                slug = parse_detail(page.text()).category_slug
                if slug and f"{LIST_URL}/{slug}" not in seen_lists:
                    lists.append(f"{LIST_URL}/{slug}")

    def parse(self, page: RawPage) -> Iterable[RawEvent]:
        if page.meta.get("kind") != "detail":
            return
        yield from build_events(
            page.meta["id"],
            page.url,
            parse_detail(page.text()),
            date.fromisoformat(page.meta["today"]),
            date.fromisoformat(page.meta["until"]),
            page.meta.get("card_date"),
        )
