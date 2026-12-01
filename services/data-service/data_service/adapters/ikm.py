"""Instytut Kultury Miejskiej (IKM) – Kalendarium. Scraping HTML (WordPress, SSR).

Jak pobieramy:
1. Lista `https://ikm.gda.pl/kalendarium/` – jedna strona ze wszystkimi nadchodzącymi wydarzeniami,
   pogrupowanymi w sekcje miesięcy (`.month-sect` z nagłówkiem „Grudzień 2026"). Wiersz
   `.calendarium-event` ma:
   - `.daterow`: „1.12 ● WT." + godzina „18:00" albo sam zakres „22-23.04" / „2.11-21.12" (bez godziny),
   - link `/wydarzenie/...` z tytułem,
   - kolumnę z miejscem (akapity przed `<br>`) i informacją o biletach/wstępie (akapity po `<br>`).
   Rok bierzemy z nagłówka miesiąca.
2. Strona wydarzenia tylko dla wierszy z okna ctx.today..ctx.until: opis oraz linie „Udogodnienia:"
   (dostępność), „Organizator:", „Kategoria wiekowa:". Strona nie ma obrazka ani kategorii.

Bez zgadywania: godzina tylko z listy (strona wydarzenia pokazuje „00:00" jako brak godziny).
Wydarzenia z miejscem „online" (np. nabór zgłoszeń) pomijamy. Kategorii źródło nie podaje.

Otwarty IKM (otwarty.ikm.gda.pl) pomijamy: REST nie ma dat, a program na 2026 jest zakończony.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from datetime import date, time, timedelta
from typing import Iterable
from urllib.parse import urlparse

from selectolax.lexbor import LexborHTMLParser as HTMLParser, LexborNode as Node

from ..models.raw import RawEvent
from ..parsing import MONTHS, html_to_lines, labeled_value, parse_date_range, parse_times, truncate
from ..textutil import fold
from ..timeutil import now_utc
from .base import FetchContext, RawPage, SourceAdapter, register

log = logging.getLogger(__name__)

BASE = "https://ikm.gda.pl"
LIST_URL = f"{BASE}/kalendarium/"
VENUE = "Instytut Kultury Miejskiej"

_MONTH_HEADER = re.compile(rf"({'|'.join(sorted(MONTHS, key=len, reverse=True))})\s+(\d{{4}})")
_DAY_MONTH = re.compile(r"(\d{1,2})(?:\.(\d{1,2}))?\s*[-–—]\s*(\d{1,2})\.(\d{1,2})|(\d{1,2})\.(\d{1,2})")
_LABEL = re.compile(r"^[^:]{1,30}:")
_LINK_LABEL = re.compile(r"^\[[^\]]*\]$|^kup bilet$", re.I)
# linie o udogodnieniach w kolumnie biletów (np. „wydarzenie tłumaczone na PJM")
_ACCESS_HINT = re.compile(r"\bpjm\b|migow|audiodeskryp|petl[ai] indukc|napisy dla", re.I)


@dataclass
class Row:
    slug: str
    url: str
    title: str
    start: date
    end: date | None
    start_time: time | None
    end_time: time | None
    place_lines: list[str]
    info_lines: list[str]  # bilety / wstęp / zapisy, tekst ze strony

    def in_window(self, first: date, last: date) -> bool:
        return self.start <= last and (self.end or self.start) >= first

    @property
    def online(self) -> bool:
        return any("online" in fold(line) for line in self.place_lines)


@dataclass
class Detail:
    accessibility: str | None = None
    organizer: str | None = None
    audience: str | None = None
    tickets: str | None = None
    description: str | None = None


# --- lista --------------------------------------------------------------------------------


def _slug(url: str) -> str:
    return urlparse(url).path.strip("/").split("/")[-1]


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", text.replace("\xa0", " ")).strip()


def parse_daterow(text: str, header_year: int, header_month: int) -> tuple[date, date | None] | None:
    """„1.12 ● WT." / „22-23.04" / „2.11-21.12" + rok z nagłówka miesiąca → (start, koniec|None)."""
    m = _DAY_MONTH.search(text)
    if not m:
        return None
    end_month = int(m.group(4) or m.group(6))
    # rok miesiąca końcowego: najbliższy miesiącowi z nagłówka (sekcja może zawierać trwające wydarzenia)
    year = min((header_year - 1, header_year, header_year + 1),
               key=lambda y: abs((y * 12 + end_month) - (header_year * 12 + header_month)))
    return parse_date_range(f"{m.group(0).replace(' ', '')}.{year}")


def _paragraph_lines(nodes: list[Node]) -> list[str]:
    out: list[str] = []
    for node in nodes:
        for a in node.css("a"):
            if _LINK_LABEL.match(_clean(a.text())):
                a.decompose()  # „[TUTAJ]", „KUP BILET" – sam tekst linku, bez treści
        out.extend(_clean(line).rstrip(" –-").strip() for line in html_to_lines(node.html))
    return [line for line in out if line]


def _split_place_info(col: Node) -> tuple[list[str], list[str]]:
    """Akapity przed `<br>` to miejsce, po `<br>` – bilety/wstęp."""
    before: list[Node] = []
    after: list[Node] = []
    seen_br = False
    child = col.child
    while child is not None:
        if child.tag == "br":
            seen_br = True
        elif child.tag == "p":
            (after if seen_br else before).append(child)
        child = child.next
    return _paragraph_lines(before), _paragraph_lines(after)


def parse_list(html: str) -> list[Row]:
    tree = HTMLParser(html)
    rows: list[Row] = []
    for section in tree.css(".month-sect"):
        header = section.css_first(".month-header")
        hm = _MONTH_HEADER.search(fold(header.text())) if header else None
        if not hm:
            continue
        header_month, header_year = MONTHS[hm.group(1)], int(hm.group(2))
        for ev in section.css(".calendarium-row .calendarium-event"):
            daterow = ev.css_first(".daterow")
            link = ev.css_first("a[href]")
            title_node = ev.css_first(".calendarium-event-title")
            cols = [c for c in ev.iter() if c.tag == "div"]
            if daterow is None or link is None or title_node is None or len(cols) < 3:
                continue
            url = (link.attributes.get("href") or "").strip()
            if not url.startswith(BASE):
                continue
            strong = daterow.css_first("strong")
            dates = parse_daterow(strong.text() if strong else daterow.text(), header_year, header_month)
            if dates is None:
                log.warning("[ikm] nieczytelna data %r dla %s", daterow.text(), url)
                continue
            # godzina to tekst wiersza daty poza <strong> (dzień tygodnia zawiera tylko litery)
            time_text = daterow.text().replace(strong.text() if strong else "", "")
            times = parse_times(time_text)
            start_time, end_time = times[0] if len(times) == 1 else (None, None)
            place, info = _split_place_info(cols[2])
            rows.append(Row(
                slug=_slug(url),
                url=url,
                title=_clean(title_node.text()),
                start=dates[0],
                end=dates[1],
                start_time=start_time,
                end_time=end_time,
                place_lines=place,
                info_lines=info,
            ))
    return rows


# --- strona wydarzenia --------------------------------------------------------------------


def _age_or_audience(lines: list[str]) -> str | None:
    if age := labeled_value(lines, "Kategoria wiekowa"):
        return f"Kategoria wiekowa: {age}"
    return labeled_value(lines, "Dla kogo")


def parse_detail(html: str) -> Detail:
    tree = HTMLParser(html)
    content = tree.css_first(".content-section")
    if content is None:
        return Detail()
    lines = [_clean(line) for line in html_to_lines(content.html)]
    description = next(
        (line for line in lines
         if len(line) >= 40 and not _LABEL.match(line) and "godz." not in line
         and not line.startswith("http")),
        None,
    )
    return Detail(
        accessibility=labeled_value(lines, "Udogodnienia", "Dostępność"),
        organizer=labeled_value(lines, "Organizator", "Organizatorzy"),
        audience=_age_or_audience(lines),
        tickets=labeled_value(lines, "Bilety", "Wstęp"),
        description=truncate(description),
    )


# --- rekordy ------------------------------------------------------------------------------


def _venue(place_lines: list[str]) -> str | None:
    text = fold(" ".join(place_lines))
    return VENUE if "instytut kultury miejskiej" in text or re.search(r"\bikm\b", text) else None


def _address(place_lines: list[str]) -> str | None:
    text = ", ".join(place_lines)
    if not text or "rozne lokalizacje" in fold(text):
        return None  # „różne lokalizacje, więcej informacji wkrótce" – to nie jest adres
    return text


def build_event(row: Row, detail: Detail | None) -> RawEvent | None:
    if row.online:
        return None
    d = detail or Detail()
    access_lines = [line for line in row.info_lines if _ACCESS_HINT.search(fold(line))]
    price_lines = [line for line in row.info_lines
                   if line not in access_lines and not fold(line).startswith("prowadzenie:")
                   and fold(line) != "bilety"]  # samo „Bilety –" przed linkiem nic nie mówi
    sid = f"{row.slug}@{row.start.isoformat()}"
    if row.start_time:
        sid += f"T{row.start_time:%H:%M}"
    return RawEvent(
        source_event_id=sid,
        url=row.url,
        title=row.title,
        start_date=row.start,
        end_date=row.end,
        start_time=row.start_time,
        end_time=row.end_time,
        address=_address(row.place_lines),
        venue_name=_venue(row.place_lines),
        organizer=d.organizer,
        price_raw=" ".join(price_lines) or d.tickets,
        audience_raw=d.audience,
        accessibility_raw=d.accessibility or ("\n".join(access_lines) or None),
        description_short=d.description,
    )


# --- adapter ------------------------------------------------------------------------------


@register
class IkmAdapter(SourceAdapter):
    name = "ikm"
    display_name = "Instytut Kultury Miejskiej"
    homepage = LIST_URL
    refresh_every = timedelta(hours=6)
    category_map: dict[str, str] = {}  # źródło nie podaje kategorii

    def fetch(self, ctx: FetchContext) -> Iterable[RawPage]:
        first, last = ctx.today, ctx.until - timedelta(days=1)
        page = ctx.http.get(LIST_URL, meta={"kind": "list"})
        yield page
        # ten sam link może wystąpić w kilku terminach: szczegóły pobieramy raz
        by_url: dict[str, list[Row]] = {}
        for row in parse_list(page.text()):
            if not row.online and row.in_window(first, last):
                by_url.setdefault(row.url, []).append(row)
        for url, rows in by_url.items():
            meta = {"kind": "detail", "rows": rows}
            try:
                yield ctx.http.get(url, meta=meta)
            except Exception as exc:  # noqa: BLE001 – bez szczegółów zostają same wiersze listy
                log.warning("[%s] nie udało się pobrać szczegółów %s: %s", self.name, url, exc)
                yield RawPage(url=url, status=0, content_type=None, body=b"",
                              fetched_at=now_utc(), meta=meta)

    def parse(self, page: RawPage) -> Iterable[RawEvent]:
        if page.meta.get("kind") != "detail":
            return  # lista przetwarzana w fetch(); rekordy powstają per wiersz z okna
        detail = parse_detail(page.text()) if page.body else None
        for row in page.meta["rows"]:
            event = build_event(row, detail)
            if event is not None:
                yield event
