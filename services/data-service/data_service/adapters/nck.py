"""Nadbałtyckie Centrum Kultury (Drupal JSON:API, node--events_news).

Szczegóły źródła: docs/SOURCES.md, sekcja 8. Pułapki:
- Godzina w `field_date_start` to zwykle moment utworzenia wpisu → NIE używamy jej.
  Datę i godzinę bierzemy z linii „Termin:" w treści; daty z pól tylko jako awaryjne.
- Treść ma ustandaryzowane linie „Miejsce wydarzenia:", „Wstęp:", „Udogodnienia:".
- Część wydarzeń jest poza Gdańskiem (Kwidzyn, Ustka) → pomijamy.
- Cykl bez rozpisanych terminów (np. „terminy: 6.10-18.12") → pomijamy, bo nie wiemy, których dni.
- Krótki zakres dni z godzinami („9-13.12.2026, godz. 18:00 i 20:00") → osobne wydarzenie
  na każdy dzień i godzinę. Długi zakres (wystawa) → jedno wydarzenie z godzinami otwarcia.
"""

from __future__ import annotations

import re
from datetime import timedelta
from typing import Any, Iterable

from ..models.raw import RawEvent
from ..parsing import html_to_lines, html_to_text, labeled_value, parse_date_range, parse_times, truncate
from ..textutil import fold
from ..timeutil import parse_iso_local
from ._drupal_jsonapi import DrupalJsonApiAdapter
from .base import FetchContext, register

MAX_EXPANDED_DAYS = 14
_TICKET_LINE = re.compile(r"(?i)bilet.*\d.*(?:zł|złotych|pln)")


@register
class NckAdapter(DrupalJsonApiAdapter):
    name = "nck"
    display_name = "Nadbałtyckie Centrum Kultury"
    homepage = "https://nck.org.pl/pl/kalendarium"
    refresh_every = timedelta(hours=3)

    base_url = "https://nck.org.pl/pl"
    resource = "node/events_news"
    end_date_path = "field_date_end"
    sort = "field_date_start"
    fields = [
        "title", "body", "field_teaser_text", "field_date_start", "field_date_end",
        "field_event_place", "field_tags", "path", "drupal_internal__nid",
    ]
    # tagi NCK (małe litery) → nasz słownik
    category_map = {
        "koncerty": "muzyka",
        "wystawy": "wystawa",
        "wystawa": "wystawa",
        "wykład": "wyklad",
        "wykłady": "wyklad",
        "konferencje": "wyklad",
        "seminarium": "wyklad",
        "literatura": "literatura",
        "warsztaty": "warsztaty",
        "spotkania": "spotkanie",
        "film": "film",
        "teatr": "teatr",
        "taniec": "taniec",
    }

    def build_params(self, ctx: FetchContext) -> dict[str, str]:
        today = ctx.today.isoformat()
        # start >= dziś LUB koniec >= dziś (żeby nie zgubić trwających wystaw)
        return {
            "filter[or][group][conjunction]": "OR",
            "filter[s][condition][path]": "field_date_start",
            "filter[s][condition][operator]": ">=",
            "filter[s][condition][value]": today,
            "filter[s][condition][memberOf]": "or",
            "filter[e][condition][path]": "field_date_end",
            "filter[e][condition][operator]": ">=",
            "filter[e][condition][value]": today,
            "filter[e][condition][memberOf]": "or",
            "sort": self.sort or "",
            "page[limit]": str(self.page_limit),
            "include": "field_tags,field_media_image.field_media_image",
            "fields[file--file]": "uri",
            f"fields[{self.resource_type}]": ",".join(self.fields),
            "fields[taxonomy_term--tags]": "name",
        }

    @staticmethod
    def in_gdansk(place: str | None) -> bool:
        if not place:
            return True  # brak danych o miejscu – nie odrzucamy
        f = fold(place)
        return "gdansk" in f or "nck" in f

    def map_node(self, node: dict[str, Any], doc: dict[str, Any]) -> Iterable[RawEvent]:
        attrs = node.get("attributes", {})
        nid = str(attrs.get("drupal_internal__nid") or node.get("id"))
        title = (attrs.get("title") or "").strip()
        lines = html_to_lines((attrs.get("body") or {}).get("value"))

        place = labeled_value(lines, "Miejsce wydarzenia", "Miejsce") or attrs.get("field_event_place")
        place = place.strip() if place else None
        if not self.in_gdansk(place):
            return

        field_start = parse_iso_local(attrs.get("field_date_start"))
        field_end = parse_iso_local(attrs.get("field_date_end"))
        if field_start is None:
            return

        termin = labeled_value(lines, "Termin", "Terminy")
        dates = parse_date_range(termin, default_year=field_start.year)
        times = parse_times(termin)
        if dates is None:
            # brak czytelnego „Termin:" – tylko data z pól, bez godziny (godzina w polach jest niewiarygodna)
            d1 = field_start.date()
            d2 = field_end.date() if field_end else None
            if d2 and d2 > d1:
                return  # cykl/zakres bez rozpisanych dni – nie wiemy, kiedy dokładnie
            dates, times = (d1, None), []
        d1, d2 = dates

        tags = [t["attributes"].get("name", "") for t in
                self.related(node, "field_tags", self.included_index(doc))]
        tags_folded = [fold(t) for t in tags]

        common = dict(
            url=self.node_url(node),
            title=title,
            venue_name=place,
            address=place if place and re.search(r"\d", place) else None,
            price_raw=self._price_raw(lines, tags_folded),
            category_raw=self._category_raw(title, tags),
            accessibility_raw=self._accessibility_raw(lines, tags_folded),
            description_short=truncate(html_to_text((attrs.get("field_teaser_text") or {}).get("value"))),
            image_url=self._image_url(node, doc),
        )

        span = (d2 - d1).days if d2 else 0
        if times and 0 < span <= MAX_EXPANDED_DAYS or len(times) > 1 and span == 0:
            for offset in range(span + 1):
                day = d1 + timedelta(days=offset)
                for start, end in times:
                    yield RawEvent(
                        source_event_id=f"{nid}@{day.isoformat()}T{start:%H%M}",
                        start_date=day, start_time=start, end_time=end, **common,
                    )
            return

        start_time, end_time = times[0] if len(times) == 1 else (None, None)
        yield RawEvent(
            source_event_id=nid,
            start_date=d1, start_time=start_time,
            end_date=d2, end_time=end_time,
            **common,
        )

    # --- pola pomocnicze --------------------------------------------------------------

    def _image_url(self, node: dict[str, Any], doc: dict[str, Any]) -> str | None:
        """Obrazek wydarzenia: node → media--image → file--file (uri.url)."""
        index = self.included_index(doc)
        for media in self.related(node, "field_media_image", index):
            for f in self.related(media, "field_media_image", index):
                url = ((f.get("attributes") or {}).get("uri") or {}).get("url")
                if url:
                    return url if url.startswith("http") else "https://nck.org.pl" + url
        return None

    @staticmethod
    def _price_raw(lines: list[str], tags_folded: list[str]) -> str | None:
        parts = []
        wstep = labeled_value(lines, "Wstęp", "Bilety", "Cena")
        if wstep:
            parts.append(f"Wstęp: {wstep}")
        else:
            ticket = next((line for line in lines if _TICKET_LINE.search(line)), None)
            if ticket:
                parts.append(ticket)
        if "wydarzenia bezplatne" in tags_folded:
            parts.append("wydarzenia bezpłatne")
        return "; ".join(parts) or None

    def _category_raw(self, title: str, tags: list[str]) -> str | None:
        for tag in tags:
            if tag.strip().lower() in self.category_map:
                return tag
        # NCK często dopisuje rodzaj po „|": „AUTY-BIOGRAFIA. Rysunki Kasi Mazur | Wystawa"
        parts = [p.strip() for p in title.split("|")]
        return parts[1] if len(parts) > 1 and parts[1] else None

    @staticmethod
    def _accessibility_raw(lines: list[str], tags_folded: list[str]) -> str | None:
        parts = []
        udogodnienia = labeled_value(lines, "Udogodnienia")
        if udogodnienia:
            parts.append(f"Udogodnienia: {udogodnienia}")
        if "wydarzenie dostepne" in tags_folded:
            parts.append("wydarzenie dostępne")
        return "; ".join(parts) or None
