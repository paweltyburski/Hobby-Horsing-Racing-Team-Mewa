"""Gdański Archipelag Kultury (GAK) – kalendarz wydarzeń. Scraping HTML (WordPress).

Jak pobieramy:
1. Lista miesiąca `/kalendarz-wydarzen/?msc=MM-RRRR` (HTML renderowany na serwerze, wszystkie karty
   miesiąca na jednej stronie, bez stronicowania). Pobieramy każdy miesiąc z okna ctx.today..ctx.until.
   Karta ma link, kategorię (klasa CSS `gak-news-category-color--<kategoria>`), obrazek, tytuł,
   krótki opis i daty BEZ roku: jedną datę, listę dat („01 grudzień , 08 grudzień") albo zakres
   („05 listopad - 03 styczeń"). Rok ustalamy z miesiąca listy.
2. Strona szczegółów tylko dla wydarzeń z okna (bez kategorii `online`). Ma stałe pola
   `data`, `godzina`, `wstęp`, `adres`, `dla kogo?` i sekcję „Dostępność" w treści.

Uwaga: pole `data` na stronie szczegółów to tylko PIERWSZY termin cyklu (np. „16.10.26" dla cyklu
seansów do grudnia), więc terminy bierzemy z karty, a ze szczegółów godzinę i resztę pól.
Lista dat na karcie = osobne wydarzenie na każdy termin; zakres = jedno wydarzenie start_date..end_date.

Bez zgadywania: godzina tylko wtedy, gdy pole `godzina` zawiera samą godzinę lub zakres godzin
(„wernisaż 18:00", „środy 15:30" → None). Wydarzenia z adresem „online" pomijamy.

REST API WordPressa i RSS nie mają dat wydarzeń, dlatego scraping HTML.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from datetime import date, time, timedelta
from typing import Iterable
from urllib.parse import urlparse

from selectolax.lexbor import LexborHTMLParser as HTMLParser, LexborNode as Node

from ..models.raw import RawEvent
from ..parsing import MONTHS, html_to_lines, labeled_value, truncate
from ..textutil import fold
from ..timeutil import now_utc
from .base import FetchContext, RawPage, SourceAdapter, register

log = logging.getLogger(__name__)

BASE = "https://gak.gda.pl"
LIST_URL = f"{BASE}/kalendarz-wydarzen/"

# klasa CSS karty → polska nazwa kategorii (tak jak na stronie wydarzenia)
CATEGORY_NAMES: dict[str, str] = {
    "warsztat": "warsztaty",
    "spotkanie": "spotkanie",
    "kino": "kino",
    "teatr": "teatr",
    "muzyka": "muzyka",
    "wystawa": "wystawa",
    "taniec": "taniec",
    "literatura": "literatura",
    "online": "online",
}

_CATEGORY_CLASS = re.compile(r"gak-news-category-color--([a-z-]+)")
_DAY_MONTH = re.compile(rf"(\d{{1,2}})\s+({'|'.join(sorted(MONTHS, key=len, reverse=True))})\b")
_DETAIL_DATE = re.compile(r"\b(\d{1,2})\.(\d{1,2})\.(\d{2}|\d{4})\b")
# samo „17:00", „16:00–19:00", „godz. 18:00 - 20:00"
_ONLY_TIME = re.compile(r"^(?:godz\.?\s*)?([01]?\d|2[0-3])[:.]([0-5]\d)(?:\s*[-–—]\s*([01]?\d|2[0-3])[:.]([0-5]\d))?$")
_HEADING = re.compile(r"(?is)<h[1-6][^>]*>(.*?)</h[1-6]>")
_TAG = re.compile(r"<[^>]+>")


@dataclass
class Card:
    slug: str
    url: str
    title: str
    category: str | None  # klasa CSS bez prefiksu, np. "warsztat"
    dates: list[date] = field(default_factory=list)  # pojedyncze terminy
    date_range: tuple[date, date] | None = None  # albo zakres
    short: str | None = None
    image: str | None = None

    def in_window(self, first: date, last: date) -> bool:
        if self.date_range:
            start, end = self.date_range
            return start <= last and end >= first
        return any(first <= d <= last for d in self.dates)


@dataclass
class Detail:
    first_date: date | None = None
    time_raw: str | None = None
    entry: str | None = None
    address: str | None = None
    audience: str | None = None
    accessibility: str | None = None
    image: str | None = None


# --- karty listy --------------------------------------------------------------------------


def _slug(url: str) -> str:
    return urlparse(url).path.strip("/").split("/")[-1]


def _year_near(month: int, list_year: int, list_month: int) -> int:
    """Rok, dla którego miesiąc karty leży najbliżej miesiąca listy (karty nie podają roku)."""
    return min((list_year - 1, list_year, list_year + 1),
               key=lambda y: abs((y * 12 + month) - (list_year * 12 + list_month)))


def _safe_date(y: int, m: int, d: int) -> date | None:
    try:
        return date(y, m, d)
    except ValueError:
        return None


def parse_card_dates(text: str, list_year: int, list_month: int) -> tuple[list[date], tuple[date, date] | None]:
    """„28 styczeń - 31 grudzień" → zakres; „01 grudzień , 08 grudzień" → lista dat."""
    folded = fold(text)
    found = [(int(d), MONTHS[m]) for d, m in _DAY_MONTH.findall(folded)]
    if not found:
        return [], None
    if len(found) == 2 and "-" in folded and "," not in folded:
        (d1, m1), (d2, m2) = found
        y2 = _year_near(m2, list_year, list_month)
        y1 = y2 if (m1, d1) <= (m2, d2) else y2 - 1
        start, end = _safe_date(y1, m1, d1), _safe_date(y2, m2, d2)
        return ([], (start, end)) if start and end else ([], None)
    dates = [_safe_date(_year_near(m, list_year, list_month), m, d) for d, m in found]
    return [d for d in dates if d], None


def _card_image(node: Node) -> str | None:
    img = node.css_first("img.gak-news-card__img[data-src]") or node.css_first("noscript img")
    if img is None:
        img = node.css_first("img.gak-news-card__img")
    if img is None:
        return None
    src = (img.attributes.get("data-src") or img.attributes.get("src") or "").strip()
    return src if src.startswith("http") else None


def parse_cards(html: str, list_year: int, list_month: int) -> list[Card]:
    tree = HTMLParser(html)
    cards = []
    for link in tree.css("a.gak-news-card__link"):
        url = (link.attributes.get("href") or "").strip()
        title_node = link.css_first(".gak-news-card-box__title")
        if not url.startswith(BASE) or title_node is None:
            continue
        cat_node = link.css_first(".gak-news-category-color")
        m = _CATEGORY_CLASS.search(cat_node.attributes.get("class") or "") if cat_node else None
        date_node = link.css_first(".gak-black-date")
        dates, rng = parse_card_dates(date_node.text(separator=" ") if date_node else "", list_year, list_month)
        short_node = link.css_first(".gak-news-card-box__short")
        short = re.sub(r"\s+", " ", short_node.text()).strip() if short_node else None
        if short:
            short = short.removesuffix("...").rstrip() + "…"  # źródło ucina opis i dodaje „..."
        cards.append(Card(
            slug=_slug(url),
            url=url,
            title=re.sub(r"\s+", " ", title_node.text()).strip(),
            category=m.group(1) if m else None,
            dates=dates,
            date_range=rng,
            short=truncate(short),
            image=_card_image(link),
        ))
    return cards


# --- strona wydarzenia --------------------------------------------------------------------


def _clean(text: str) -> str:
    text = re.sub(r"\s+", " ", text).strip()
    return re.sub(r"\s+,", ",", text)  # „Dorośli , Seniorzy" → „Dorośli, Seniorzy"


def _accessibility(editable: Node | None) -> str | None:
    """Pełny tekst sekcji „Dostępność" (do następnego nagłówka), bez zmian w treści."""
    if editable is None:
        return None
    fragment = editable.html or ""
    parts = _HEADING.split(fragment)  # [przed, nagłówek1, treść1, nagłówek2, treść2, …]
    for i in range(1, len(parts) - 1, 2):
        heading = fold(_TAG.sub(" ", parts[i])).strip().rstrip(":").strip()
        if heading == "dostepnosc":
            # akapity i punkty listy w osobnych liniach; samotne „—" to separator bloków strony
            lines = [line for line in html_to_lines(parts[i + 1]) if line.strip("—–- ")]
            return "\n".join(lines) or None
    # zapasowo: „Dostępność: …" w akapicie
    return labeled_value(html_to_lines(fragment), "Dostępność")


def parse_detail(html: str) -> Detail:
    tree = HTMLParser(html)
    detail = Detail()
    fields: dict[str, str] = {}
    for el in tree.css(".gak-event-details__element"):
        ps = el.css("p")
        if len(ps) >= 2:
            fields[fold(ps[0].text(strip=True))] = _clean(ps[1].text(separator=" "))

    if m := _DETAIL_DATE.search(fields.get("data", "")):
        d, mo, y = m.groups()
        detail.first_date = _safe_date(int(y) + (2000 if len(y) == 2 else 0), int(mo), int(d))
    detail.time_raw = fields.get("godzina") or None
    detail.entry = fields.get("wstep") or None
    detail.address = fields.get("adres") or None
    detail.audience = fields.get("dla kogo?") or fields.get("dla kogo") or None
    detail.accessibility = _accessibility(tree.css_first(".gak-event-editable"))

    og = tree.css_first('meta[property="og:image"]')
    detail.image = (og.attributes.get("content") or "").strip() or None if og else None
    return detail


def parse_time(raw: str | None) -> tuple[time | None, time | None]:
    """Tylko jednoznaczna godzina lub zakres. „wernisaż 18:00", „środy 15:30" → (None, None)."""
    if not raw:
        return None, None
    m = _ONLY_TIME.match(fold(raw).strip())
    if not m:
        return None, None
    h1, m1, h2, m2 = m.groups()
    return time(int(h1), int(m1)), (time(int(h2), int(m2)) if h2 else None)


def venue_from_address(address: str | None) -> str | None:
    """Nazwa placówki GAK, gdy adres ją podaje („GAK. Stacja Orunia, ul. Dworcowa 9…")."""
    if not address:
        return None
    first = address.split(",")[0].strip()
    return first if fold(first).startswith("gak") else None


# --- adapter ------------------------------------------------------------------------------


def _months(first: date, last: date) -> list[tuple[int, int]]:
    out, y, m = [], first.year, first.month
    while (y, m) <= (last.year, last.month):
        out.append((y, m))
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


@register
class GakAdapter(SourceAdapter):
    name = "gak"
    display_name = "Gdański Archipelag Kultury"
    homepage = LIST_URL
    refresh_every = timedelta(hours=6)
    category_map = {
        "warsztaty": "warsztaty",
        "spotkanie": "spotkanie",
        "kino": "film",
        "teatr": "teatr",
        "muzyka": "muzyka",
        "wystawa": "wystawa",
        "taniec": "taniec",
        "literatura": "literatura",
    }

    def fetch(self, ctx: FetchContext) -> Iterable[RawPage]:
        first, last = ctx.today, ctx.until - timedelta(days=1)
        cards: dict[str, Card] = {}
        for year, month in _months(first, last):
            page = ctx.http.get(f"{LIST_URL}?msc={month:02d}-{year}",
                                meta={"kind": "list", "year": year, "month": month})
            yield page
            for card in parse_cards(page.text(), year, month):
                if card.category == "online" or not card.in_window(first, last):
                    continue
                cards.setdefault(card.slug, card)

        for card in cards.values():
            meta = {"kind": "detail", "card": card, "first": first, "last": last}
            try:
                yield ctx.http.get(card.url, meta=meta)
            except Exception as exc:  # noqa: BLE001 – bez szczegółów zostaje sama karta
                log.warning("[%s] nie udało się pobrać szczegółów %s: %s", self.name, card.url, exc)
                yield RawPage(url=card.url, status=0, content_type=None, body=b"",
                              fetched_at=now_utc(), meta=meta)

    def parse(self, page: RawPage) -> Iterable[RawEvent]:
        if page.meta.get("kind") != "detail":
            return  # listy przetwarza fetch(); rekordy powstają ze stron szczegółów
        detail = parse_detail(page.text()) if page.body else None
        yield from build_events(page.meta["card"], detail, page.meta["first"], page.meta["last"])


def build_events(card: Card, detail: Detail | None, first: date, last: date) -> Iterable[RawEvent]:
    """Rekordy z karty (terminy) i strony wydarzenia (godzina, wstęp, adres, dostępność)."""
    if card.category == "online":
        return
    d = detail or Detail()
    if d.address and fold(d.address).strip() == "online":
        return  # wydarzenie w sieci, bez miejsca w Gdańsku
    start_time, end_time = parse_time(d.time_raw)
    common = dict(
        url=card.url,
        title=card.title,
        address=d.address,
        venue_name=venue_from_address(d.address),
        price_raw=d.entry,
        category_raw=CATEGORY_NAMES.get(card.category or "", card.category),
        audience_raw=d.audience,
        accessibility_raw=d.accessibility,
        description_short=card.short,
        image_url=d.image or card.image,
    )
    if card.date_range:
        start, end = card.date_range
        yield RawEvent(source_event_id=f"{card.slug}@{start.isoformat()}", start_date=start,
                       end_date=end if end > start else None,
                       start_time=start_time, end_time=end_time, **common)
        return
    # karta bez czytelnej daty: zostaje pierwszy termin ze strony wydarzenia
    days = card.dates or ([d.first_date] if d.first_date else [])
    for day in days:
        if first <= day <= last:
            yield RawEvent(source_event_id=f"{card.slug}@{day.isoformat()}", start_date=day,
                           start_time=start_time, end_time=end_time, **common)
