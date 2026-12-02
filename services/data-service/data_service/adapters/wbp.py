"""Wojewódzka i Miejska Biblioteka Publiczna w Gdańsku (WiMBP) – wydarzenia w filiach.

Jak pobieramy:
1. `/nadchodzace-wydarzenia/` ma inline JS `var data = { 2026:{12:{01:[{text:'…',link:'…'},…]}}}`:
   cały kalendarz od 2021 (rok → miesiąc → dzień → [tytuł, link]). Każde wydarzenie jest w nim
   RAZ, pod dniem rozpoczęcia (pole „Data wydarzenia"), także wydarzenia wielodniowe.
2. `/filie/` ma inline JS `const items = [{title, permalink, address, lat, lng, …}]` – katalog filii
   z adresami i współrzędnymi podanymi przez bibliotekę. Jedno zapytanie zamiast strony każdej filii.
3. Strona wydarzenia (SSR) dla wpisów z okna ctx.today..ctx.until: filia (link do `/filia/…`),
   „Data wydarzenia" (01.12.2026), opcjonalnie „Godzina wydarzenia" i „Data zakończenia wydarzenia"
   (31/12/2026), grupa docelowa (`.post-taxonomy-for`, np. „Wydarzenia dla seniorów"), opis, obrazek.
   Dodatkowo wpisy wyglądające na wystawy (tytuł zawiera „wystaw") rozpoczęte do LOOKBACK_DAYS dni
   wcześniej – kalendarz zna tylko dzień startu, więc tylko tak łapiemy trwające ekspozycje;
   o tym, czy trwają, decyduje data zakończenia ze strony wydarzenia.

Bez zgadywania: godzina tylko z pola „Godzina wydarzenia" (nie z opisu), cena tylko gdy opis wprost
mówi o wstępie/udziale/biletach (zdanie dosłownie), dostępności brak (strona wydarzenia jej nie
podaje; flaga „Dla inwalidów" z mapy filii nie mówi, czego dotyczy). Kategorii źródło nie podaje
na stronie wydarzenia → kategorię przypisuje pipeline po tytule. Ogłoszenia (godziny otwarcia,
zajęcia odwołane, ankiety) pomijamy.
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field
from datetime import date, time, timedelta
from typing import Any, Iterable
from urllib.parse import unquote, urlparse

from selectolax.lexbor import LexborHTMLParser as HTMLParser

from ..models.raw import RawEvent
from ..parsing import html_to_lines, labeled_value, truncate
from ..textutil import fold
from .base import FetchContext, RawPage, SourceAdapter, register

log = logging.getLogger(__name__)

BASE = "https://wbpg.org.pl"
CALENDAR_URL = f"{BASE}/nadchodzace-wydarzenia/"
BRANCHES_URL = f"{BASE}/filie/"
ORGANIZER = "Wojewódzka i Miejska Biblioteka Publiczna w Gdańsku"
LOOKBACK_DAYS = 60

# tytuły ogłoszeń, które nie są wydarzeniami (porównanie po fold())
SKIP_TITLES = ("godziny otwarcia", "godziny dzialania", "godziny pracy", "nieczynn", "odwolan",
               "ankieta", "zmiana godzin")

_TOKEN = re.compile(
    r"(\d+)\s*:\s*([{\[])"                                          # klucz rok/miesiąc/dzień
    r"|text\s*:\s*'((?:[^'\\]|\\.)*)'\s*,\s*link\s*:\s*'((?:[^'\\]|\\.)*)'"  # wpis
    r"|([{}\[\]])"                                                  # nawiasy
)
_NUM_DATE = re.compile(r"\b(\d{1,2})[./](\d{1,2})[./](\d{4})\b")
_ONLY_TIME = re.compile(r"^(?:godz\.?\s*)?([01]?\d|2[0-3])[:.]([0-5]\d)"
                        r"(?:\s*[-–—]\s*([01]?\d|2[0-3])[:.]([0-5]\d))?$")
_PRICE = re.compile(
    r"\bwstep\s*(?:jest\s*)?(?:wolny|bezplatny|platny|:)"
    r"|\b(?:udzial|wejscie|zajecia|warsztaty|spotkanie|wydarzenie)\b[^.]{0,40}?\b(?:bezplatn|odplatn|platn)"
    r"|\b(?:bezplatn|odplatn|platn)\w*\s+(?:udzial|wstep|wejsc|zajec|warsztat|spotkan|wydarzen)"
    r"|\bwejsciowk"
)
_SENTENCE = re.compile(r"(?<=[.!?])\s+")


@dataclass(frozen=True)
class Entry:
    day: date
    title: str
    url: str


@dataclass(frozen=True)
class Branch:
    name: str
    address: str | None
    lat: float | None
    lng: float | None


@dataclass
class Detail:
    title: str | None = None
    branch_name: str | None = None
    branch_url: str | None = None
    start_date: date | None = None
    end_date: date | None = None
    time_raw: str | None = None
    audience: list[str] = field(default_factory=list)
    topics: list[str] = field(default_factory=list)
    description: str | None = None
    text: str = ""  # pełny tekst opisu (do rozpoznania filii, gdy brak pola „Filia")
    price: str | None = None
    image: str | None = None


# --- kalendarz (var data) ----------------------------------------------------------------------


def _js_unescape(s: str) -> str:
    return re.sub(r"\\(.)", r"\1", s)


def parse_calendar(html: str) -> list[Entry]:
    """Wpisy z `var data = {...}` (JS-literał: klucze bez cudzysłowów, przecinki końcowe)."""
    start = html.find("var data")
    if start < 0:
        return []
    start = html.find("{", start)
    keys: list[tuple[str, int]] = []  # (klucz, głębokość nawiasu, w którym się otwiera)
    depth = 0
    out: list[Entry] = []
    for m in _TOKEN.finditer(html, start):
        key, opener, text, link, bracket = m.groups()
        if key:
            depth += 1
            keys.append((key, depth))
        elif text is not None:
            ymd = [int(k) for k, _ in keys[-3:]]
            if len(keys) >= 3:
                try:
                    day = date(*ymd)
                except ValueError:
                    continue
                url = _js_unescape(link).strip()
                if url.startswith(BASE):
                    out.append(Entry(day=day, title=_js_unescape(text).strip(), url=url))
        elif bracket in "{[":
            depth += 1
        else:
            if keys and keys[-1][1] == depth:
                keys.pop()
            depth -= 1
            if depth <= 0:
                break
    return out


def is_announcement(title: str) -> bool:
    t = fold(title)
    return any(s in t for s in SKIP_TITLES)


# --- katalog filii -----------------------------------------------------------------------------


def _clean_address(address: str | None) -> str | None:
    """„ul. Azaliowa 18  80-177 Gdańsk Kokoszki" → „ul. Azaliowa 18, 80-177 Gdańsk Kokoszki"."""
    if not address:
        return None
    a = re.sub(r"\s{2,}(?=\d{2}-\d{3})", ", ", address.strip())
    a = re.sub(r"\s+", " ", a)
    return re.sub(r",\s*,", ",", a) or None


def _norm_url(url: str) -> str:
    return unquote(urlparse(url).path).strip("/").lower()


def parse_branches(html: str) -> dict[str, Branch]:
    """`const items = [...]` ze strony /filie/ → {ścieżka permalinku: Branch}."""
    m = re.search(r"const\s+items\s*=\s*(\[.*?\]);", html, re.S)
    if not m:
        return {}
    try:
        items = json.loads(m.group(1))
    except ValueError:
        log.warning("[wbp] nie udało się odczytać katalogu filii")
        return {}
    out: dict[str, Branch] = {}
    for it in items:
        link = it.get("permalink") or ""
        if not link:
            continue
        lat, lng = it.get("lat"), it.get("lng")
        ok = isinstance(lat, (int, float)) and isinstance(lng, (int, float))
        out.setdefault(_norm_url(link), Branch(
            name=(it.get("title") or "").strip(),
            address=_clean_address(it.get("address")),
            lat=float(lat) if ok else None,
            lng=float(lng) if ok else None,
        ))
    return out


# --- strona wydarzenia -------------------------------------------------------------------------


def _num_date(text: str | None) -> date | None:
    m = _NUM_DATE.search(text or "")
    if not m:
        return None
    d, mo, y = map(int, m.groups())
    try:
        return date(y, mo, d)
    except ValueError:
        return None


def _price(lines: list[str]) -> str | None:
    """Informacja o wstępie dosłownie: „Wstęp: …" albo zdanie o wstępie/udziale/biletach."""
    labeled = labeled_value(lines, "Wstęp", "Cena", "Bilety", "Koszt", "Wejściówki")
    if labeled:
        return labeled
    for line in lines:
        for sentence in _SENTENCE.split(line):
            s = sentence.strip()
            if len(s) <= 160 and _PRICE.search(fold(s)):
                return s
    return None


def parse_detail(html: str) -> Detail:
    tree = HTMLParser(html)
    d = Detail()
    h1 = tree.css_first("h1.post-title") or tree.css_first("h1")
    d.title = re.sub(r"\s+", " ", h1.text()).strip() if h1 else None

    filia = tree.css_first(".sidebar-post-filia a")
    if filia is not None:
        d.branch_name = re.sub(r"\s+", " ", filia.attributes.get("title") or filia.text()).strip() or None
        d.branch_url = (filia.attributes.get("href") or "").strip() or None

    # pola sidebaru: <span>Etykieta</span><div class="sidebar-post-…">wartość</div>
    side = tree.css_first(".content-place-right")
    fields: dict[str, str] = {}
    if side is not None:
        label = None
        for node in side.iter():
            if node.tag == "span":
                label = fold(node.text(strip=True))
            elif node.tag == "div" and label and "sidebar-post-" in (node.attributes.get("class") or ""):
                fields[label] = node.text(strip=True)
                label = None
    d.start_date = _num_date(fields.get("data wydarzenia"))
    d.end_date = _num_date(fields.get("data zakonczenia wydarzenia"))
    d.time_raw = fields.get("godzina wydarzenia") or None

    # „Wydarzenia dla seniorów" = grupa docelowa; inne etykiety (np. „Wydarzenia literackie") = temat
    for n in tree.css(".post-category .post-taxonomy-for"):
        label = n.text(strip=True)
        if label:
            (d.audience if fold(label).startswith("wydarzenia dla") else d.topics).append(label)

    body = tree.css_first(".content-place-left")
    if body is not None:
        for junk in body.css(".single-tag-box, script, style, noscript"):
            junk.decompose()
        lines = [ln for ln in html_to_lines(body.html) if ln.strip("  ")]
        d.text = " ".join(lines)
        if lines:
            d.description = truncate(" ".join(lines))
            d.price = _price(lines)

    img = tree.css_first(".event-thumb img")
    src = (img.attributes.get("src") or "").strip() if img is not None else ""
    if not src.startswith("http"):
        og = tree.css_first('meta[property="og:image"]')
        src = (og.attributes.get("content") or "").strip() if og is not None else ""
    d.image = src if src.startswith("http") else None
    return d


def parse_time(raw: str | None) -> tuple[time | None, time | None]:
    """Tylko jednoznaczna godzina lub zakres („18.00", „17:00-19:00"); inne opisy → None."""
    if not raw:
        return None, None
    m = _ONLY_TIME.match(fold(raw).strip())
    if not m:
        return None, None
    h1, m1, h2, m2 = m.groups()
    return time(int(h1), int(m1)), (time(int(h2), int(m2)) if h2 else None)


_NAME_PREFIX = re.compile(r"^(biblioteka|filia)\s+")
_PREFIX_STEM = {"biblioteka": "bibliote", "filia": "fili"}  # Bibliotece/Biblioteki, Filii


def _stem(word: str) -> str:
    """Temat wyrazu odporny na odmianę: lawendowa → lawendo, zabianka → zabian, lato → lato."""
    if len(word) > 5:
        return word[:-2]
    return word[:-1] if len(word) > 4 else word


def _branch_pattern(name: str) -> re.Pattern[str] | None:
    r"""„Biblioteka Lawendowa" → /bibliote\w*\s+lawendo\w*/ (pasuje do „w Bibliotece Lawendowej")."""
    folded = fold(name).strip()
    m = _NAME_PREFIX.match(folded)
    if not m:
        return None  # np. „Dział Regionalny", „American Corner" – bez wzorca
    words = folded[m.end():].split()
    if not words:
        return None
    stems = [re.escape(_stem(w)) + r"\w*" for w in words]
    return re.compile(rf"\b{_PREFIX_STEM[m.group(1)]}\w*\s+" + r"\s+".join(stems) + r"\b")


def branch_from_text(text: str, branches: dict[str, Branch]) -> str | None:
    """Klucz filii wymienionej z nazwy w tytule/opisie – tylko gdy dokładnie jedna (adres) pasuje."""
    folded = fold(text)
    hits: dict[str, str] = {}
    for key, br in branches.items():
        rx = _branch_pattern(br.name)
        if rx and rx.search(folded):
            hits.setdefault(br.address or key, key)
    return next(iter(hits.values())) if len(hits) == 1 else None


_PLACE_SENTENCE = re.compile(r"odbed\w* sie|odbyw\w* sie|w siedzibie|zaprasza\w* do|miejsce\W")


def _place_sentences(text: str) -> str:
    """Zdania opisu, które mówią, GDZIE jest wydarzenie."""
    return " ".join(s for s in re.split(r"(?<=[.!?])\s+", text or "") if _PLACE_SENTENCE.search(fold(s)))


def _slug(url: str) -> str:
    return unquote(urlparse(url).path).strip("/").split("/")[-1]


def build_event(entry: Entry, d: Detail, branches: dict[str, Branch],
                first: date, last: date) -> RawEvent | None:
    title = d.title or entry.title
    if is_announcement(title):
        return None
    start = d.start_date or entry.day
    end = d.end_date if d.end_date and d.end_date > start else None
    if start > last or (end or start) < first:
        return None
    branch = branches.get(_norm_url(d.branch_url)) if d.branch_url else None
    if branch is None and not d.branch_name:
        # brak pola „Filia": filia wymieniona z nazwy w tytule albo w zdaniu opisu, które wprost
        # mówi o miejscu („odbędzie się w Bibliotece Lawendowej"). Reszty opisu nie używamy:
        # często wspomina inne filie (cykle, partnerzy) i to byłoby zgadywanie.
        key = branch_from_text(title, branches) or branch_from_text(_place_sentences(d.text), branches)
        branch = branches.get(key) if key else None
    start_time, end_time = parse_time(d.time_raw)
    return RawEvent(
        source_event_id=f"{_slug(entry.url)}@{start.isoformat()}",
        url=entry.url,
        title=title,
        start_date=start,
        end_date=end,
        start_time=start_time,
        end_time=end_time,
        venue_name=d.branch_name or (branch.name if branch else None),
        address=branch.address if branch else None,
        lat=branch.lat if branch else None,
        lng=branch.lng if branch else None,
        organizer=ORGANIZER,
        price_raw=d.price,
        category_raw=d.topics[0] if d.topics else None,
        audience_raw=", ".join(d.audience) or None,
        description_short=d.description,
        image_url=d.image,
    )


# --- adapter -----------------------------------------------------------------------------------


@register
class WbpAdapter(SourceAdapter):
    name = "wbp"
    display_name = "Wojewódzka i Miejska Biblioteka Publiczna w Gdańsku"
    homepage = CALENDAR_URL
    refresh_every = timedelta(hours=6)
    # etykiety tematyczne z `.post-taxonomy-for` (strony /temat-page/…)
    category_map = {
        "wydarzenia literackie": "literatura",
        "wystawy": "wystawa",
    }

    def fetch(self, ctx: FetchContext) -> Iterable[RawPage]:
        first, last = ctx.today, ctx.until - timedelta(days=1)
        calendar = ctx.http.get(CALENDAR_URL, meta={"kind": "calendar"})
        yield calendar

        branches: dict[str, Branch] = {}
        try:
            page = ctx.http.get(BRANCHES_URL, meta={"kind": "branches"})
            branches = parse_branches(page.text())
            yield page
        except Exception as exc:  # noqa: BLE001 – bez katalogu zostaje sama nazwa filii
            log.warning("[%s] nie udało się pobrać katalogu filii: %s", self.name, exc)

        lookback = first - timedelta(days=LOOKBACK_DAYS)
        seen: set[str] = set()
        for entry in parse_calendar(calendar.text()):
            in_window = first <= entry.day <= last
            ongoing = lookback <= entry.day < first and "wystaw" in fold(entry.title)
            if not (in_window or ongoing) or is_announcement(entry.title) or entry.url in seen:
                continue
            seen.add(entry.url)
            meta: dict[str, Any] = {"kind": "detail", "entry": entry, "branches": branches,
                                    "first": first, "last": last}
            try:
                yield ctx.http.get(entry.url, meta=meta)
            except Exception as exc:  # noqa: BLE001
                log.warning("[%s] nie udało się pobrać %s: %s", self.name, entry.url, exc)
                if in_window:  # z samego kalendarza: tytuł, dzień i link
                    yield RawPage(url=entry.url, status=0, content_type=None, body=b"",
                                  fetched_at=calendar.fetched_at, meta=meta)

    def parse(self, page: RawPage) -> Iterable[RawEvent]:
        if page.meta.get("kind") != "detail":
            return
        detail = parse_detail(page.text()) if page.body else Detail()
        ev = build_event(page.meta["entry"], detail, page.meta["branches"],
                         page.meta["first"], page.meta["last"])
        if ev is not None:
            yield ev
