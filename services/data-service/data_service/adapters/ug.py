"""Uniwersytet Gdański – Najbliższe wydarzenia (Drupal JSON:API, node--wydarzenie).

Szczegóły źródła: docs/SOURCES.md, sekcja 5.
- `field_data_wydarzenia` jest wielowartościowe: każdy termin → osobny RawEvent.
- Gdy end_value == value, źródło nie podaje końca → end = None.
- Źródło nie podaje ceny ani kategorii → zostają None (pipeline pokaże „brak danych").
"""

from __future__ import annotations

from datetime import timedelta
from typing import Any, Iterable

from ..models.raw import RawEvent
from ..timeutil import parse_iso_local
from ._drupal_jsonapi import DrupalJsonApiAdapter
from .base import RawPage, register


@register
class UgAdapter(DrupalJsonApiAdapter):
    name = "ug"
    display_name = "Uniwersytet Gdański – wydarzenia"
    homepage = "https://ug.edu.pl/news/pl/events"
    refresh_every = timedelta(hours=6)

    base_url = "https://ug.edu.pl/news/pl"
    resource = "node/wydarzenie"
    end_date_path = "field_data_wydarzenia.end_value"
    sort = "field_data_wydarzenia.value"
    fields = [
        "title",
        "field_data_wydarzenia",
        "field_miejsce_wydarzenia",
        "field_organizator_wydarzenia",
        "path",
        "drupal_internal__nid",
    ]

    def map_node(self, node: dict[str, Any], page: RawPage) -> Iterable[RawEvent]:
        attrs = node.get("attributes", {})
        nid = str(attrs.get("drupal_internal__nid") or node.get("id"))
        url = self.node_url(node)
        place = attrs.get("field_miejsce_wydarzenia")

        for occurrence in attrs.get("field_data_wydarzenia") or []:
            start = parse_iso_local(occurrence.get("value"))
            if start is None:
                continue
            end = parse_iso_local(occurrence.get("end_value"))
            if end == start:
                end = None
            yield RawEvent(
                source_event_id=f"{nid}@{start.date().isoformat()}",
                url=url,
                title=attrs.get("title") or "",
                start_date=start.date(),
                start_time=start.time().replace(tzinfo=None),
                end_date=end.date() if end else None,
                end_time=end.time().replace(tzinfo=None) if end else None,
                address=place,  # tekst typu „Muzeum UG, ul. Bielańska 5"
                organizer=attrs.get("field_organizator_wydarzenia"),
            )
