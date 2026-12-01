"""Jestem z Gdańska – wydarzenia (Gdańska Organizacja Turystyczna). Scraping HTML.

Szczegóły źródła: docs/SOURCES.md, sekcja 11. Jak pobieramy:
1. Cechy wydarzeń ze stronowych filtrów (bezpłatne, płatne, pod dachem, dla osób
   z niepełnosprawnością, dla dzieci…): jedno zapytanie na filtr dla całego zakresu dat.
   Wynik = zbiór id wydarzeń, które źródło samo tak oznacza.
2. Lista na każdy dzień (POST formularza z iDataOd = iDataDo = dzień): wszystkie wydarzenia
   danego dnia. Karta ma w `aria-label` tytuł, datę, godzinę i miejsce.
3. Strony szczegółów tylko dla najbliższych `DETAIL_DAYS` dni: godzina końca, GPS, „Wstęp…",
   cechy („Dedykowane dla dorosłych").

Wydarzenia wielodniowe (wystawy, jarmarki) pojawiają się na liście KAŻDEGO dnia, w którym trwają,
z datą rozpoczęcia w „Kiedy?". Dlatego zbieramy, w które dni lista pokazuje daną kartę,
i składamy z tego jedno wydarzenie z zakresem dat (start_date…end_date).

Adapter jest stanowy w obrębie jednego uruchomienia: `fetch()` zwraca strony w kolejności
flagi → listy dni → szczegóły → znacznik końca (strona syntetyczna, status 0), a `parse()`
tylko zbiera dane i dopiero przy znaczniku końca wypuszcza gotowe rekordy.

Brak danych zostaje None: „Kiedy? … 00:00" = godzina nieznana; brak flagi ≠ „nie".
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from typing import Iterable

from selectolax.lexbor import LexborHTMLParser as HTMLParser, LexborNode as Node

from ..models.raw import RawEvent
from ..parsing import parse_date_range, parse_times, truncate
from ..textutil import fold
from ..timeutil import now_utc
from .base import FetchContext, RawPage, SourceAdapter, register

log = logging.getLogger(__name__)

BASE = "https://jestemzgdanska.pl"
LIST_URL = f"{BASE}/pl/n-filtruj-wydarzenia?ajax&pokazWszystkie&trybSzukania&kodJezyka=pl"
DETAIL_DAYS = 2

# filtr na stronie → co oznacza (tekst trafia do *_raw, interpretuje go pipeline)
FLAGS: dict[str, str] = {
    "iTylkoBezplatne": "price:Wstęp bezpłatny",
    "iTylkoPlatne": "price:Wstęp płatny",
    "iTylkoPodDachem": "indoor",
    "iTylkoDlaOsobZNiepelnosprawnoscia": "access:Dla osób z niepełnosprawnością",
    "iTylkoDlaDzieci": "audience:dla dzieci",
    "iTylkoDlaMlodziezy": "audience:dla młodzieży",
    "iTylkoDlaDoroslych": "audience:dla dorosłych",
    "iTylkoDlaRodzin": "audience:dla rodzin",
    "iTylkoOnline": "online",
}

_ARIA = re.compile(r"^Wydarzenie: (?P<title>.*), Kiedy\? (?P<when>\d{4}-\d{2}-\d{2} \d{2}:\d{2}), Gdzie\? (?P<where>.*)$", re.S)
_ID = re.compile(r"-(\d+)(?:\?|$)")
_COORDS = re.compile(
    r"srodekMapy\s*=\s*\[\s*(-?\d+\.\d+)\s*,\s*(-?\d+\.\d+)\s*\];\s*centrujNaPierwszymMarkerze\s*=\s*false"
)


@dataclass
class Card:
    event_id: str
    url: str
    title: str
    day: date
    start_time: time | None
    where: str | None
    tags: list[str] = field(default_factory=list)
    teaser: str | None = None
    image: str | None = None


@dataclass
class Detail:
    start_date: date | None = None
    times: list[tuple[time, time | None]] = field(default_factory=list)
    location: str | None = None
    lat: float | None = None
    lng: float | None = None
    entry: str | None = None  # „Wstęp Bezpłatny" / „Wstęp Płatny"
    features: list[str] = field(default_factory=list)


def _id_from_href(href: str) -> str | None:
    m = _ID.search(href)
    return m.group(1) if m else None


def parse_cards(html: str) -> list[Card]:
    tree = HTMLParser(html)
    cards = []
    for art in tree.css("article.postbox-2__item"):
        link = art.css_first("h3.postbox-2__title a[aria-label]")
        if link is None:
            continue
        m = _ARIA.match(link.attributes.get("aria-label") or "")
        href = link.attributes.get("href") or ""
        event_id = _id_from_href(href)
        if not m or not event_id:
            continue
        when = datetime.strptime(m["when"], "%Y-%m-%d %H:%M")
        teaser_node = art.css_first(".postbox-2__text .postbox-2__text p") or art.css_first(".postbox-2__text p")
        teaser = re.sub(r"\s+", " ", teaser_node.text()).strip().rstrip(".").strip() if teaser_node else None
        cards.append(Card(
            event_id=event_id,
            url=BASE + href.split("?")[0],
            title=m["title"].strip(),
            day=when.date(),
            start_time=None if when.time() == time(0, 0) else when.time(),
            where=(m["where"] or "").strip() or None,
            tags=[a.text().strip() for a in art.css(".tagcloud a") if a.text().strip()],
            teaser=truncate(teaser.removesuffix("...").strip()) if teaser else None,
            image=_image(art),
        ))
    return cards


def _image(art: Node) -> str | None:
    img = art.css_first(".postbox-2__thumb img")
    src = (img.attributes.get("src") or "").strip() if img else ""
    if not src:
        return None
    return src if src.startswith("http") else BASE + src


def parse_detail(html: str) -> Detail:
    tree = HTMLParser(html)
    detail = Detail()
    for widget in tree.css("aside .sidebar__widget"):
        title_node = widget.css_first(".sidebar__widget-title")
        title = title_node.text(strip=True) if title_node else ""
        content = widget.css_first(".sidebar__widget-content")
        text = content.text(separator=" ", strip=True) if content else ""
        if title.startswith("Wstęp"):
            detail.entry = title
        elif title == "Data wydarzenia":
            rng = parse_date_range(text)
            detail.start_date = rng[0] if rng else None
            detail.times = parse_times(text)
        elif title == "Lokalizacja":
            link = widget.css_first(".sidebar__widget-content a")
            detail.location = link.text(strip=True) if link else None
        elif not title and widget.css_first("span.fa-fw"):
            detail.features += _feature_lines(widget)
    m = _COORDS.search(html)
    if m:
        detail.lat, detail.lng = float(m.group(1)), float(m.group(2))
    return detail


def _feature_lines(widget: Node) -> list[str]:
    out = []
    for p in widget.css("p"):
        raw = p.html or ""
        for chunk in re.split(r"(?i)<br\s*/?>", raw):
            txt = re.sub(r"<[^>]+>", " ", chunk)
            txt = re.sub(r"\s+", " ", txt).strip()
            if txt:
                out.append(txt)
    return out


@register
class JestemZGdanskaAdapter(SourceAdapter):
    name = "jestemzgdanska"
    display_name = "Jestem z Gdańska – wydarzenia"
    homepage = "https://jestemzgdanska.pl/pl/wydarzenia"
    refresh_every = timedelta(hours=4)

    def __init__(self) -> None:
        self._reset()

    def _reset(self) -> None:
        self._flags: dict[str, set[str]] = {}
        # (id, dzień startu, godzina) → karta + dni, w których lista ją pokazała
        self._occurrences: dict[tuple[str, date, time | None], tuple[Card, set[date]]] = {}
        self._details: dict[str, Detail] = {}

    # --- pobieranie ---------------------------------------------------------------------

    def fetch(self, ctx: FetchContext) -> Iterable[RawPage]:
        self._reset()
        detail_until = ctx.today + timedelta(days=DETAIL_DAYS)
        last = ctx.until - timedelta(days=1)

        for flag in FLAGS:
            yield ctx.http.post(
                LIST_URL,
                data={"iDataOd": ctx.today.isoformat(), "iDataDo": last.isoformat(), flag: "true"},
                meta={"kind": "flag", "flag": flag},
            )

        detail_urls: dict[str, str] = {}
        day = ctx.today
        while day <= last:
            page = ctx.http.post(
                LIST_URL,
                data={"iDataOd": day.isoformat(), "iDataDo": day.isoformat()},
                meta={"kind": "list", "day": day.isoformat()},
            )
            yield page
            if day < detail_until:
                for card in parse_cards(page.text()):
                    detail_urls.setdefault(card.event_id, card.url)
            day += timedelta(days=1)

        for event_id, url in detail_urls.items():
            try:
                yield ctx.http.get(url, meta={"kind": "detail", "id": event_id})
            except Exception as exc:  # noqa: BLE001 – bez szczegółów zostaje sama karta
                log.warning("[%s] nie udało się pobrać szczegółów %s: %s", self.name, url, exc)

        yield RawPage(url=self.homepage, status=0, content_type=None, body=b"",
                      fetched_at=now_utc(), meta={"kind": "end"})

    # --- parsowanie ---------------------------------------------------------------------

    def parse(self, page: RawPage) -> Iterable[RawEvent]:
        kind = page.meta.get("kind")
        if kind == "flag":
            self._flags[page.meta["flag"]] = {c.event_id for c in parse_cards(page.text())}
        elif kind == "list":
            listed_day = date.fromisoformat(page.meta["day"])
            for card in parse_cards(page.text()):
                key = (card.event_id, card.day, card.start_time)
                _, days = self._occurrences.setdefault(key, (card, set()))
                days.add(max(listed_day, card.day))
        elif kind == "detail":
            self._details[page.meta["id"]] = parse_detail(page.text())
        elif kind == "end":
            yield from self.finish()

    def finish(self) -> Iterable[RawEvent]:
        """Składa rekordy z zebranych stron. Wywoływane przy znaczniku końca."""
        # współrzędne miejsc znane ze stron szczegółów – dla innych wydarzeń w tym samym miejscu
        place_geo = {}
        for (event_id, _, _), (card, _) in self._occurrences.items():
            d = self._details.get(event_id)
            if d and d.lat is not None and card.where:
                place_geo.setdefault(card.where, (d.lat, d.lng))
        for card, days in self._occurrences.values():
            yield from self._build(card, max(days), self._details.get(card.event_id), place_geo)

    def _build(self, card: Card, last_day: date, detail: Detail | None,
               place_geo: dict[str, tuple[float, float]]) -> Iterable[RawEvent]:
        marks = [FLAGS[f] for f, ids in self._flags.items() if card.event_id in ids]
        if "online" in marks:
            return  # wydarzenia online nie mają miejsca w Gdańsku – pomijamy

        start_time, end_time = card.start_time, None
        if detail and detail.start_date == card.day and detail.times:
            d_start, d_end = detail.times[0]
            if start_time is None or start_time == d_start:
                start_time, end_time = d_start, d_end

        price_parts = [m.split(":", 1)[1] for m in marks if m.startswith("price:")]
        if detail and detail.entry and detail.entry not in price_parts:
            price_parts.append(detail.entry)
        audience = [m.split(":", 1)[1] for m in marks if m.startswith("audience:")]
        audience += [f for f in (detail.features if detail else []) if fold(f).startswith("dedykowane")]
        access = [m.split(":", 1)[1] for m in marks if m.startswith("access:")]

        lat = lng = None
        if detail and detail.lat is not None:
            lat, lng = detail.lat, detail.lng
        elif card.where in place_geo:
            lat, lng = place_geo[card.where]

        sid = card.event_id + f"@{card.day.isoformat()}" + (f"T{start_time:%H%M}" if start_time else "")
        yield RawEvent(
            source_event_id=sid,
            url=card.url,
            title=card.title,
            start_date=card.day,
            start_time=start_time,
            end_date=last_day if last_day > card.day else None,
            end_time=end_time if last_day == card.day else None,
            address=card.where or (detail.location if detail else None),
            lat=lat,
            lng=lng,
            price_raw="; ".join(price_parts) or None,
            category_raw=", ".join(card.tags) or None,
            audience_raw=", ".join(dict.fromkeys(audience)) or None,
            accessibility_raw="; ".join(access) or None,
            indoor=True if "indoor" in marks else None,
            description_short=card.teaser,
            image_url=card.image,
        )
