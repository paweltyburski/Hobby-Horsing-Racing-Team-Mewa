"""Politechnika Gdańska – wydarzenia (pg.edu.pl, Drupal 11). Scraping HTML.

Szczegóły źródła: docs/SOURCES.md, sekcja 6. Jak pobieramy:
1. Lista `/wydarzenia?field_start_date_value=DD.MM.RRRR` (posortowana rosnąco po dacie startu,
   10 na stronę, `&page=N`). Zaczynamy `LOOKBACK_DAYS` wstecz, żeby złapać trwające wydarzenia
   wielodniowe; kończymy, gdy karty zaczynają się po oknie albo brak kolejnej strony.
2. Strona szczegółów każdego wydarzenia z okna: daty (`<time datetime>`), godziny, lead, treść.
   Miejsce / organizator / cena tylko z treści: linie „Miejsce: …", „Lokalizacja: …",
   „Organizator: …", „Wstęp: …" albo zdanie o bezpłatnym/płatnym udziale.

Czego NIE bierzemy: JSON-LD `Event` na stronie szczegółów ma zawsze domyślny adres PG
(Narutowicza 11/12) i godzinę 00:00 – nawet gdy wydarzenie odbywa się gdzie indziej.
Brak miejsca w treści = None (nie zakładamy, że to kampus PG). `indoor` zawsze None.
Kategorie źródła (Biznes, Startup…) nie odpowiadają naszym – kategorię wyprowadza pipeline z tytułu.
"""

from __future__ import annotations

import logging
import re
from dataclasses import asdict, dataclass
from datetime import date, time, timedelta
from typing import Any, Iterable

from selectolax.lexbor import LexborHTMLParser as HTMLParser, LexborNode as Node

from ..models.raw import RawEvent
from ..parsing import html_to_lines, labeled_value, parse_date_range, parse_times, truncate
from ..textutil import fold
from ..timeutil import now_utc
from .base import FetchContext, RawPage, SourceAdapter, register

log = logging.getLogger(__name__)

BASE = "https://pg.edu.pl"
LIST_URL = f"{BASE}/wydarzenia"
LOOKBACK_DAYS = 30
MAX_PAGES = 10
_ZWSP = "​"  # treść z edytora zawiera spacje zerowej szerokości

_ID = re.compile(r"^/wydarzenia/(\d+)-")
_SENTENCE = re.compile(r"(?<=[.!?])\s+")
_PRICE_SENTENCE = re.compile(
    r"bezplatn|nieodplatn|odplatn|\bplatn|wstep\W{0,3}wolny|wolny wstep|\bbilet|\d\s*zl\b|\bcena\b"
)
_ACCESS_SENTENCE = re.compile(
    r"niepelnosprawn|wozk|\bpjm\b|jezyk\w* migow|petl\w* indukcyjn|audiodeskrypcj|napisy dla nieslysz"
)


@dataclass
class Card:
    event_id: str
    url: str
    title: str
    start_date: date
    end_date: date | None
    time_text: str | None
    image: str | None
    teaser: str | None

    def to_meta(self) -> dict[str, Any]:
        d = asdict(self)
        d["start_date"] = self.start_date.isoformat()
        d["end_date"] = self.end_date.isoformat() if self.end_date else None
        return d

    @classmethod
    def from_meta(cls, d: dict[str, Any]) -> "Card":
        return cls(**dict(d, start_date=date.fromisoformat(d["start_date"]),
                          end_date=date.fromisoformat(d["end_date"]) if d["end_date"] else None))


@dataclass
class Detail:
    title: str | None
    start_date: date | None
    end_date: date | None
    time_text: str | None
    lead: str | None
    image: str | None
    lines: list[str]


def _text(node: Node | None) -> str | None:
    if node is None:
        return None
    text = re.sub(r"\s+", " ", node.text(separator=" ").replace(_ZWSP, ""))
    return re.sub(r" (?=[.,;:!?])", "", text).strip() or None


def _abs(src: str | None) -> str | None:
    src = (src or "").strip()
    if not src:
        return None
    return src if src.startswith("http") else BASE + src


# --- lista --------------------------------------------------------------------------------


def parse_list(html: str) -> list[Card]:
    tree = HTMLParser(html)
    cards = []
    for a in tree.css("a.event.block"):
        href = (a.attributes.get("href") or "").split("?")[0]
        m = _ID.match(href)
        title = _text(a.css_first("h2 span")) or _text(a.css_first("h2"))
        rng = parse_date_range(_text(a.css_first(".text-heading-4")))
        if not m or not title or not rng:
            continue
        img = a.css_first("img.event-teaser-img")
        cards.append(Card(
            event_id=m.group(1),
            url=BASE + href,
            title=title,
            start_date=rng[0],
            end_date=rng[1],
            time_text=_text(a.css_first("span.time")),
            image=_abs(img.attributes.get("src")) if img else None,
            teaser=_text(a.css_first(".col-span-6 > div")),
        ))
    return cards


def has_next_page(html: str, page: int) -> bool:
    return any(f"page={page + 1}" in (a.attributes.get("href") or "")
               for a in HTMLParser(html).css("a.pagination__item"))


# --- szczegóły ----------------------------------------------------------------------------


def parse_detail(html: str) -> Detail:
    tree = HTMLParser(html)
    dates = [date.fromisoformat(t.attributes["datetime"][:10])
             for t in tree.css(".page-header__event-date time[datetime]")
             if re.match(r"\d{4}-\d{2}-\d{2}", t.attributes.get("datetime") or "")]
    wrapper = tree.css_first(".event-page__wrapper")
    img = wrapper.css_first("figure img") if wrapper else None
    lines = [line.replace(_ZWSP, "").strip() for line in html_to_lines(wrapper.html if wrapper else None)]
    return Detail(
        title=_text(tree.css_first("h1.page-header__title")),
        start_date=dates[0] if dates else None,
        end_date=dates[-1] if len(dates) > 1 and dates[-1] > dates[0] else None,
        time_text=_text(tree.css_first(".page-header__event-time")),
        lead=_text(wrapper.css_first(".lead")) if wrapper else None,
        image=_abs(img.attributes.get("src")) if img else None,
        lines=[line for line in lines if line],
    )


def _sentences(lines: list[str], rx: re.Pattern[str]) -> str | None:
    found = [s.strip() for line in lines for s in _SENTENCE.split(line) if rx.search(fold(s))]
    return " ".join(dict.fromkeys(found)) or None


def build_event(card: Card, detail: Detail | None) -> RawEvent:
    start_date, end_date = card.start_date, card.end_date
    if detail and detail.start_date:
        start_date, end_date = detail.start_date, detail.end_date
    time_text = (detail.time_text if detail else None) or card.time_text
    # godzina w osobnym polu – „09.00 - 18.00" z kropką też jest godziną
    times = parse_times(f"godz. {time_text}") if time_text else []
    start_time, end_time = times[0] if len(times) == 1 else (None, None)

    lines = detail.lines if detail else []
    place = labeled_value(lines, "Miejsce", "Miejsce wydarzenia", "Miejsce warsztatów",
                          "Miejsce spotkania", "Lokalizacja", "Gdzie")
    price = labeled_value(lines, "Wstęp", "Cena", "Bilety", "Koszt", "Opłata")
    return RawEvent(
        source_event_id=card.event_id,
        url=card.url,
        title=(detail.title if detail else None) or card.title,
        start_date=start_date,
        start_time=start_time,
        end_date=end_date,
        end_time=end_time,
        venue_name=place,
        organizer=labeled_value(lines, "Organizator", "Organizatorzy"),
        price_raw=f"Wstęp: {price}" if price else _sentences(lines, _PRICE_SENTENCE),
        accessibility_raw=_sentences(lines, _ACCESS_SENTENCE),
        # zajawka z listy to krótkie streszczenie źródła; lead bywa całą treścią
        description_short=truncate(card.teaser or (detail.lead if detail else None)),
        image_url=(detail.image if detail else None) or card.image,
    )


@register
class PgAdapter(SourceAdapter):
    name = "pg"
    display_name = "Politechnika Gdańska – wydarzenia"
    homepage = LIST_URL
    refresh_every = timedelta(hours=6)

    def fetch(self, ctx: FetchContext) -> Iterable[RawPage]:
        since = ctx.today - timedelta(days=LOOKBACK_DAYS)
        cards: dict[str, Card] = {}
        for page_no in range(MAX_PAGES):
            params = {"field_start_date_value": since.strftime("%d.%m.%Y")}
            if page_no:
                params["page"] = str(page_no)
            page = ctx.http.get(LIST_URL, params=params, meta={"kind": "list"})
            yield page
            html = page.text()
            page_cards = parse_list(html)
            for card in page_cards:
                if card.start_date < ctx.until and (card.end_date or card.start_date) >= ctx.today:
                    cards.setdefault(card.event_id, card)
            if not page_cards or page_cards[-1].start_date >= ctx.until or not has_next_page(html, page_no):
                break

        for card in cards.values():
            meta = {"kind": "detail", "card": card.to_meta()}
            try:
                yield ctx.http.get(card.url, meta=meta)
            except Exception as exc:  # noqa: BLE001 – bez szczegółów zostają dane z listy
                log.warning("[%s] nie udało się pobrać szczegółów %s: %s", self.name, card.url, exc)
                yield RawPage(url=card.url, status=0, content_type=None, body=b"",
                              fetched_at=now_utc(), meta=dict(meta, kind="card"))

    def parse(self, page: RawPage) -> Iterable[RawEvent]:
        kind = page.meta.get("kind")
        if kind not in ("detail", "card"):
            return
        card = Card.from_meta(page.meta["card"])
        detail = parse_detail(page.text()) if kind == "detail" else None
        yield build_event(card, detail)
