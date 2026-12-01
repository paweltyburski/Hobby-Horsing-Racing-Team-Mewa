"""gr3miasto.pl – Grupa Rekreacyjna 3miasto: wycieczki piesze, rowerowe, latarkowe, spływy, spacery.

Szczegóły źródła: docs/SOURCES.md, sekcja 9. Jak pobieramy:
1. `sitemap.xml` (dozwolone w robots.txt). Lista na stronie głównej idzie z `/funcs/trips_data`,
   ale `/funcs` jest w robots.txt jako Disallow – NIE używamy.
2. Z sitemapy bierzemy adresy `/trips/{slug}` z `lastmod` z ostatnich `LOOKBACK_DAYS` dni
   (wycieczki publikowane są zwykle 1–3 tygodnie przed terminem; starsze to archiwum),
   najnowsze najpierw, maksymalnie `MAX_DETAILS` stron.
3. Strona wycieczki (SSR): JSON-LD `TouristTrip` (nazwa, daty, organizator, obrazek),
   tabela „Rezerwacja” (termin, cena), „Kategorie: …”, opis, sekcja „Mapa” z pinezką miejsca zbiórki.

Co bierzemy z opisu (tekst organizatora, bez zgadywania):
- miejsce zbiórki: linia po „N. Miejsce rozpoczęcia i zakończenia …:” albo „Miejsce zbiórki: …”,
- godzina: „Zbiórka o godz.: 10:00”, „-7:50 - zbiórka …”, „-Data spaceru: …, godz.10:00”.
  Godziny końca źródło nie podaje wprost (tylko „średni czas przejścia”) – zostaje None.
Współrzędne: z osadzonej mapy Google w sekcji „Mapa” (opisanej jako lokalizacja miejsca zbiórki),
tylko gdy mapa ma pinezkę (miejsce lub punkt). Zakres projektu = Gdańsk: o tym, czy miejsce zbiórki
leży w Gdańsku, decyduje wspólny pipeline (`in_gdansk`: dzielnica z GPS). Bez GPS zostawiamy tylko
wycieczki, których miejsce zbiórki wprost wymienia Gdańsk (jak w adapterze NCK).

Wnętrze/plener: `indoor=False` tylko dla kategorii źródła, które same są aktywnością w plenerze
(piesze wędrówki, wycieczki rowerowe, spływy kajakowe). „Spacery miejskie” bywają ze zwiedzaniem
wnętrz (zamek, muzeum) – tam None.
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from typing import Iterable

from selectolax.lexbor import LexborHTMLParser as HTMLParser

from ..models.raw import RawEvent
from ..parsing import html_to_lines, parse_date_range, truncate
from ..textutil import fold
from .base import FetchContext, RawPage, SourceAdapter, register

log = logging.getLogger(__name__)

BASE = "https://gr3miasto.pl"
SITEMAP_URL = f"{BASE}/sitemap.xml"
TRIP_PREFIX = f"{BASE}/trips/"
LOOKBACK_DAYS = 60
MAX_DETAILS = 50

# kategorie źródła, które oznaczają grupę odbiorców, a nie rodzaj aktywności
AUDIENCE_CATEGORIES = {"dla rodzin z dziecmi"}
# kategorie źródła, które same w sobie są aktywnością na zewnątrz
OUTDOOR_CATEGORIES = {"piesze wedrowki", "wycieczki rowerowe", "splywy kajakowe"}

_URL_ENTRY = re.compile(r"<url>(.*?)</url>", re.S)
_LOC = re.compile(r"<loc>\s*([^<]+?)\s*</loc>")
_LASTMOD = re.compile(r"<lastmod>\s*(\d{4}-\d{2}-\d{2})")

_MEETING_HEADER = re.compile(r"^\d+\.\s*miejsce rozpoczecia\b")
_TIME = r"(?P<h>[01]?\d|2[0-3])[:.](?P<m>[0-5]\d)"
_TIME_RULES = [
    re.compile(rf"^-?\s*zbiork\w*\b.*?o godz\.?\s*:?\s*{_TIME}"),  # „Zbiórka o godz.: 10:00”
    re.compile(rf"^-?\s*{_TIME}\s*[-–:]\s*zbiork"),              # „-7:50 - zbiórka uczestników”
    re.compile(rf"^-?\s*data \w+:.*?godz\.?\s*:?\s*{_TIME}"),    # „-Data spaceru: …, godz.10:00”
]
_MAP_CENTER = re.compile(r"!2d(?P<lng>-?\d+\.\d+)!3d(?P<lat>-?\d+\.\d+)")
_MAP_PIN = re.compile(r"!1s0x[0-9a-f]+|!2z[A-Za-z0-9+/=_-]+")


@dataclass
class SitemapEntry:
    url: str
    lastmod: date | None


@dataclass
class Trip:
    slug: str
    url: str
    title: str
    start_date: date | None
    end_date: date | None
    start_time: time | None = None
    price_raw: str | None = None
    categories: list[str] = field(default_factory=list)
    meeting_point: str | None = None
    lat: float | None = None
    lng: float | None = None
    organizer: str | None = None
    description: str | None = None
    image_url: str | None = None


def parse_sitemap(xml: str) -> list[SitemapEntry]:
    out = []
    for block in _URL_ENTRY.findall(xml):
        loc = _LOC.search(block)
        if not loc or not loc.group(1).startswith(TRIP_PREFIX):
            continue
        lm = _LASTMOD.search(block)
        out.append(SitemapEntry(loc.group(1), date.fromisoformat(lm.group(1)) if lm else None))
    return out


def select_trips(entries: list[SitemapEntry], today: date) -> list[str]:
    """Najświeższe wycieczki wg `lastmod` – tylko te mogą mieć termin w najbliższych dniach."""
    since = today - timedelta(days=LOOKBACK_DAYS)
    recent = [e for e in entries if e.lastmod and e.lastmod >= since]
    recent.sort(key=lambda e: e.lastmod, reverse=True)
    return [e.url for e in recent[:MAX_DETAILS]]


def _json_ld(tree: HTMLParser) -> dict:
    for node in tree.css('script[type="application/ld+json"]'):
        try:
            data = json.loads(node.text(), strict=False)
        except ValueError:
            continue
        if isinstance(data, dict) and data.get("@type") == "TouristTrip":
            return data
    return {}


def _ld_date(value) -> date | None:
    if not isinstance(value, str):
        return None
    try:
        return datetime.fromisoformat(value).date()
    except ValueError:
        return None


def _price(tree: HTMLParser) -> str | None:
    row = tree.css_first("table.reserv-table tr.main-trip")
    cells = row.css("td") if row else []
    if len(cells) < 2:
        return None
    cell = cells[1]

    def clean(node) -> str:
        return re.sub(r"\s+", " ", node.text(separator=" ")).strip()

    old = cell.css_first(".trip-price.-old")
    reduced = cell.css_first(".trip-price.-reduced")
    if old is not None and reduced is not None:
        return f"{clean(reduced)} (cena przed obniżką: {clean(old)})"
    box = cell.css_first(".trip-price")
    if box is None:
        return clean(cell) or None
    parts = [clean(s) for s in box.css("span") if not s.css_first("span") and clean(s)]
    text = " ".join(parts) or clean(box)
    tip = box.css_first("[data-tooltip]")
    if tip is not None and tip.attributes.get("data-tooltip"):
        text += f" ({tip.attributes['data-tooltip'].strip()})"
    return text or None


def _termin(tree: HTMLParser) -> tuple[date, date | None] | None:
    row = tree.css_first("table.reserv-table tr.main-trip")
    cell = row.css_first("td") if row else None
    return parse_date_range(cell.text(strip=True)) if cell else None


def _categories(tree: HTMLParser) -> list[str]:
    for h4 in tree.css("h4"):
        txt = re.sub(r"\s+", " ", h4.text()).strip()
        if txt.startswith("Kategorie:"):
            return [c.strip() for c in txt.removeprefix("Kategorie:").split(",") if c.strip()]
    return []


def meeting_point(lines: list[str]) -> str | None:
    for i, line in enumerate(lines):
        folded = fold(line)
        if _MEETING_HEADER.match(folded):
            for nxt in lines[i + 1:i + 4]:
                f = fold(nxt)
                if nxt.startswith(">>>") or f.rstrip(":") == "zbiorka" or f.startswith("zbiorka o"):
                    continue
                return _clean_place(nxt)
            continue
        if folded.lstrip("- ").startswith(("miejsce zbiorki", "zbiorka:")):
            value = _clean_place(line.split(":", 1)[1]) if ":" in line else None
            if value:
                return value
    return None


def _clean_place(text: str) -> str | None:
    text = re.sub(r"\s*>>>.*$", "", text).strip(" ,")
    return re.sub(r"\s+,", ",", text) or None


def meeting_time(lines: list[str]) -> time | None:
    for line in lines:
        folded = fold(line)
        for rx in _TIME_RULES:
            if m := rx.search(folded):
                return time(int(m["h"]), int(m["m"]))
    return None


def map_coords(tree: HTMLParser) -> tuple[float, float] | None:
    """Środek osadzonej mapy z sekcji „Mapa”, tylko gdy mapa pokazuje pinezkę (miejsce/punkt)."""
    section = tree.css_first("section#map")
    if section is None:
        return None
    for node in section.css("[data-consent-embed], iframe[src]"):
        src = node.attributes.get("data-consent-embed") or node.attributes.get("src") or ""
        m = _MAP_CENTER.search(src)
        if m and _MAP_PIN.search(src):
            return float(m["lat"]), float(m["lng"])
    return None


def parse_trip(html: str, url: str) -> Trip | None:
    tree = HTMLParser(html)
    ld = _json_ld(tree)
    h1 = tree.css_first("h1.is-size-3")
    title = (h1.text(strip=True) if h1 else None) or (ld.get("name") or "").strip()
    if not title:
        return None

    start, end = _ld_date(ld.get("departureTime")), _ld_date(ld.get("arrivalTime"))
    if start is None:
        rng = _termin(tree)
        start, end = rng if rng else (None, None)
    if end is not None and end <= start:
        end = None

    desc_node = tree.css_first(".description-wrapper")
    lines = html_to_lines(desc_node.html if desc_node else None)
    coords = map_coords(tree)
    og_image = tree.css_first('meta[property="og:image"]')
    provider = ld.get("provider") if isinstance(ld.get("provider"), dict) else {}

    return Trip(
        slug=url.rstrip("/").rsplit("/", 1)[-1],
        url=url,
        title=title,
        start_date=start,
        end_date=end,
        start_time=meeting_time(lines) if end is None else None,
        price_raw=_price(tree),
        categories=_categories(tree),
        meeting_point=meeting_point(lines),
        lat=coords[0] if coords else None,
        lng=coords[1] if coords else None,
        organizer=(provider.get("name") or "").strip() or None,
        description=truncate(lines[0]) if lines else None,
        image_url=(og_image.attributes.get("content") if og_image else None) or ld.get("image"),
    )


@register
class Gr3miastoAdapter(SourceAdapter):
    name = "gr3miasto"
    display_name = "Grupa Rekreacyjna 3miasto – wycieczki"
    homepage = BASE
    refresh_every = timedelta(hours=12)
    category_map = {
        "piesze wędrówki": "spacer",
        "spacery miejskie": "spacer",
        "wycieczki rowerowe": "sport",
        "spływy kajakowe": "sport",
    }

    def fetch(self, ctx: FetchContext) -> Iterable[RawPage]:
        sitemap = ctx.http.get(SITEMAP_URL, meta={"kind": "sitemap"})
        yield sitemap
        window = {"today": ctx.today.isoformat(), "until": ctx.until.isoformat()}
        for url in select_trips(parse_sitemap(sitemap.text()), ctx.today):
            try:
                yield ctx.http.get(url, meta={"kind": "trip", "trip_url": url, **window})
            except Exception as exc:  # noqa: BLE001 – jedna strona nie przerywa źródła
                log.warning("[%s] nie udało się pobrać %s: %s", self.name, url, exc)

    def parse(self, page: RawPage) -> Iterable[RawEvent]:
        if page.meta.get("kind") != "trip":
            return
        trip = parse_trip(page.text(), page.meta.get("trip_url") or page.url)
        if trip is None or trip.start_date is None:
            return
        today = date.fromisoformat(page.meta["today"])
        until = date.fromisoformat(page.meta["until"])
        if trip.start_date >= until or (trip.end_date or trip.start_date) < today:
            return
        if trip.lat is None and not (trip.meeting_point and "gdansk" in fold(trip.meeting_point)):
            return  # nie wiadomo, czy zbiórka jest w Gdańsku – zakres projektu to Gdańsk

        kinds = [c for c in trip.categories if fold(c) not in AUDIENCE_CATEGORIES]
        audience = [c for c in trip.categories if fold(c) in AUDIENCE_CATEGORIES]
        outdoor = bool(kinds) and all(fold(c) in OUTDOOR_CATEGORIES for c in kinds)
        yield RawEvent(
            source_event_id=trip.slug,
            url=trip.url,
            title=trip.title,
            start_date=trip.start_date,
            start_time=trip.start_time,
            end_date=trip.end_date,
            address=trip.meeting_point,
            lat=trip.lat,
            lng=trip.lng,
            organizer=trip.organizer,
            price_raw=trip.price_raw,
            category_raw=", ".join(kinds) or None,
            audience_raw=", ".join(audience) or None,
            indoor=False if outdoor else None,
            description_short=trip.description,
            image_url=trip.image_url,
        )
