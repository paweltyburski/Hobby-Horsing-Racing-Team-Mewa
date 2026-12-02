"""GOS „Aktywuj się w Gdańsku”: bezpłatne zajęcia ruchowe w dzielnicach (Gdański Ośrodek Sportu).

Źródło: jedna strona z tygodniowym harmonogramem na 2026 rok, podzielona na dni tygodnia:
„PONIEDZIAŁEK … Zumba, godzina 18:00, ul. Hoża 14 (Stogi)”.

Zajęcia są cykliczne: dla każdego dnia w oknie pobierania tworzymy wystąpienie w dniu tygodnia
z harmonogramu. Źródło mówi wprost: „Zajęcia są bezpłatne i bez wcześniejszych zapisów”.
Godziny końca harmonogram nie podaje (None). Miejsce: tekst ze źródła; współrzędne dobiera
wspólny pipeline z adresu ulicy (gdy w tekście nie ma ulicy, wydarzenie zostaje bez GPS).
"""

from __future__ import annotations

import re
from datetime import date, time, timedelta
from typing import Iterable

from selectolax.lexbor import LexborHTMLParser as HTMLParser

from ..models.raw import RawEvent
from ..textutil import fold, slug
from .base import FetchContext, RawPage, SourceAdapter, register

URL = "https://sportgdansk.pl/harmonogram-zajec-aktywuj-sie-w-gdansku-w-2026-roku/"
DAYS = ["PONIEDZIAŁEK", "WTOREK", "ŚRODA", "CZWARTEK", "PIĄTEK", "SOBOTA", "NIEDZIELA"]
FREE_NOTE = "Zajęcia są bezpłatne i bez wcześniejszych zapisów"
_ENTRY = re.compile(r"^(?P<title>.+?),\s*godzina\s+(?P<h>\d{1,2})[:.](?P<m>\d{2}),?\s*(?P<rest>.*)$")


def split_place(rest: str) -> tuple[str | None, str | None, str | None]:
    """„ul. Hoża 14 (Stogi) zbiórka …” → (miejsce, dzielnica, dopisek)."""
    i = rest.find("(")
    if i == -1:
        return rest.strip(" ,") or None, None, None
    place = rest[:i].strip(" ,") or None
    after = rest[i + 1:]
    j = after.find(")")
    district = (after[:j] if j != -1 else after).strip() or None
    note = after[j + 1:].strip(" !,") if j != -1 else ""
    return place, district, note or None


# „ul. Traugutta 29”, „Ul. Dworska 27”, „ul. Grobla IV 8”, „ul. Harfowa” (bez numeru), „ul. Gomółki i Kiepury”
_STREET = re.compile(
    r"\b(?:[Uu]l|[Aa]l|[Pp]l)\.\s*[A-ZŁŚŻŹĆÓĄĘŃ][\w„”\"\-]*(?:\s+[A-ZŁŚŻŹĆÓĄĘŃIVX][\w„”\"\-]*)*"
    r"(?:\s+\d+[A-Za-z]?(?:/\d+[A-Za-z]?)?|\s+i\s+[A-ZŁŚŻŹĆÓĄĘŃ]\w+)?",
)
# dopisek do dzielnicy w harmonogramie, np. „Jasień – Budżet Obywatelski”
_BO = re.compile(r"\s*[–-]\s*Budżet Obywatelski\s*$", re.I)


def clean_location(place: str | None, district: str | None) -> tuple[str | None, str | None, str | None]:
    """Tekst miejsca z harmonogramu → (nazwa miejsca, adres, dopisek do opisu).

    „Salka fitness, ul. Traugutta 29” + „Aniołki” → („Salka fitness”, „ul. Traugutta 29, Aniołki, Gdańsk”, None).
    Bez zgadywania: brak nazwy (sama ulica) → nazwa None; brak ulicy → adres z tekstu miejsca.
    """
    notes: list[str] = []
    if district:
        if _BO.search(district):
            notes.append("Zajęcia z Budżetu Obywatelskiego.")
            district = _BO.sub("", district)
        district = re.sub(r"\s*-\s+", "-", district).strip(" ,") or None
        if district and district.isupper():  # „LOKALIZACJA ZAJĘĆ” – nagłówek kolumny, nie dzielnica
            district = None
    if not place:
        return None, ", ".join(filter(None, [district, "Gdańsk"])) if district else None, " ".join(notes) or None
    text = place.strip(" ,")
    # „… Gdańsk. Wejście główne, zbiórka przy recepcji” → nazwa + wskazówka dojścia
    # (przed kropką słowo z min. 3 liter, więc „ul.” i „im.” nie kończą zdania)
    m = re.match(r"^(.{10,}?[a-ząćęłńóśźż]{3})\.\s+([A-ZŁŚŻŹĆÓĄĘŃ].*)$", text)
    if m and not _STREET.search(m[2]):
        text, hint = m[1], m[2]
        notes.append(hint.rstrip(".") + ".")
    street_m = _STREET.search(text)
    street = street_m.group(0).strip() if street_m else None
    name = text
    if street:
        name = (text[:street_m.start()] + " " + text[street_m.end():])
        street = street[0].lower() + street[1:]  # „Ul. Dworska 27” → „ul. Dworska 27”
    name = re.sub(r"^\s*Gdańsk\s+\w+\s*[–-]\s*", "", name.strip(" ,"))  # „Gdańsk Brzeźno – Siedziba…”
    name = re.sub(r"\s+(?:przy|w Gdańsku przy|skrzyżowanie)\s*$", "", re.sub(r"\s{2,}", " ", name)).strip(" ,.")
    name = name.strip(" ,.")
    where = street or name  # bez ulicy adresem jest tekst miejsca (geokoder szuka po nazwie)
    if re.match(r"(?i)zbiórka\b", name):  # „zbiórka przy kościele” to wskazówka, nie nazwa miejsca
        notes.append(name[0].upper() + name[1:] + ".")
        name = ""
    name = (name[0].upper() + name[1:]) if name else None
    address = ", ".join(filter(None, [where, district, "Gdańsk"]))
    return name, address, " ".join(notes) or None


def schedule_lines(html: str) -> list[str]:
    """Tekst treści strony jako linie (kolejne fragmenty jednej pozycji są sklejane)."""
    tree = HTMLParser(html)
    root = tree.css_first("article") or tree.css_first("main") or tree.body
    lines: list[str] = []
    for node in root.css("p, li, h2, h3, h4, strong"):
        if node.tag == "strong" and node.parent and node.parent.tag in {"p", "li"}:
            continue
        txt = re.sub(r"\s+", " ", node.text(separator=" ")).strip()
        txt = re.sub(r"\s+,", ",", txt)
        if txt:
            lines.append(txt)
    return lines


def parse_schedule(html: str) -> dict[int, list[dict]]:
    """Mapa: dzień tygodnia (0 = poniedziałek) → lista zajęć {title, time, place, district, note}."""
    out: dict[int, list[dict]] = {i: [] for i in range(7)}
    current: int | None = None
    for line in schedule_lines(html):
        up = line.strip().upper()
        if up in DAYS:
            current = DAYS.index(up)
            continue
        if current is None:
            continue
        m = _ENTRY.match(line)
        if not m:
            # dopisek do poprzednich zajęć, np. „zbiórka uczestników … przed wejściem do szkoły”
            if out[current] and "godzina" not in fold(line):
                out[current][-1]["note"] = line.rstrip("! ").strip()
            continue
        title = m["title"].strip(" ,")
        place, district, note = split_place(m["rest"] or "")
        out[current].append({
            "title": title,
            "time": time(int(m["h"]), int(m["m"])),
            "place": place,
            "district": district,
            "note": note,
        })
    return out


@register
class GosAdapter(SourceAdapter):
    name = "gos"
    display_name = "GOS – Aktywuj się w Gdańsku (bezpłatne zajęcia)"
    homepage = URL
    refresh_every = timedelta(hours=12)
    category_map = {"ruch": "sport"}

    def fetch(self, ctx: FetchContext) -> Iterable[RawPage]:
        page = ctx.http.get(URL, meta={"today": ctx.today.isoformat(), "until": ctx.until.isoformat()})
        yield page

    def parse(self, page: RawPage) -> Iterable[RawEvent]:
        html = page.text()
        if FREE_NOTE not in html:
            price = None  # strona przestała mówić o bezpłatności: nie zgadujemy
        else:
            price = "Zajęcia są bezpłatne i bez wcześniejszych zapisów (GOS)"
        today = date.fromisoformat(page.meta.get("today")) if page.meta.get("today") else date.today()
        until = date.fromisoformat(page.meta.get("until")) if page.meta.get("until") else today + timedelta(days=7)
        schedule = parse_schedule(html)
        day = today
        while day < until:
            for i, item in enumerate(schedule[day.weekday()]):
                venue, address, extra = clean_location(item["place"], item["district"])
                desc = "Cykliczne zajęcia z harmonogramu „Aktywuj się w Gdańsku” 2026."
                for note in (extra, item["note"]):
                    if note:
                        desc += " " + note
                yield RawEvent(
                    source_event_id=f"{day.isoformat()}T{item['time']:%H%M}-{slug(item['title'])[:30].replace(' ', '-')}-{i}",
                    url=URL,
                    title=f"{item['title']} (Aktywuj się w Gdańsku)",
                    start_date=day,
                    start_time=item["time"],
                    venue_name=venue,
                    address=address,
                    organizer="Gdański Ośrodek Sportu",
                    price_raw=price,
                    category_raw="ruch",
                    description_short=desc,
                )
            day += timedelta(days=1)
