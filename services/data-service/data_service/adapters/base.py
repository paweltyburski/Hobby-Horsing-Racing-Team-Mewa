"""Kontrakt adaptera źródła i rejestr adapterów.

Nowe źródło = nowy plik w `adapters/` z klasą oznaczoną `@register`.
Nic więcej nie trzeba nigdzie dopisywać. Patrz docs/ARCHITECTURE.md.
"""

from __future__ import annotations

import inspect
import json
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import TYPE_CHECKING, Any, ClassVar, Iterable, Literal

from ..models.raw import RawEvent, RawVenue

if TYPE_CHECKING:
    from ..http import HttpClient


@dataclass
class RawPage:
    """Surowa odpowiedź ze źródła. Zapisywana w bazie (raw_pages) do debugowania i dowodu pochodzenia."""

    url: str
    status: int
    content_type: str | None
    body: bytes
    fetched_at: datetime
    meta: dict[str, Any] = field(default_factory=dict)

    def text(self) -> str:
        return self.body.decode("utf-8", errors="replace")

    def json(self) -> Any:
        return json.loads(self.body)


@dataclass
class FetchContext:
    http: "HttpClient"
    today: date
    days_ahead: int

    @property
    def until(self) -> date:
        return self.today + timedelta(days=self.days_ahead)


class SourceAdapter(ABC):
    name: ClassVar[str]  # unikalny klucz, prefiks id rekordów, np. "ug"
    display_name: ClassVar[str]  # pokazywane w sources[] i /sources
    homepage: ClassVar[str]
    kind: ClassVar[Literal["events", "venues"]] = "events"
    refresh_every: ClassVar[timedelta] = timedelta(hours=3)
    # kategoria źródła (małe litery) → id z data/categories.yaml
    category_map: ClassVar[dict[str, str]] = {}

    @abstractmethod
    def fetch(self, ctx: FetchContext) -> Iterable[RawPage]:
        """Pobiera surowe strony/odpowiedzi. Używaj wyłącznie ctx.http."""

    @abstractmethod
    def parse(self, page: RawPage) -> Iterable[RawEvent | RawVenue]:
        """Wyciąga rekordy z jednej strony. Bez zgadywania: brak w źródle = None."""


_REGISTRY: dict[str, type[SourceAdapter]] = {}


def register(cls: type[SourceAdapter]) -> type[SourceAdapter]:
    if inspect.isabstract(cls):
        raise TypeError(f"{cls.__name__} jest abstrakcyjna – nie można jej zarejestrować")
    name = cls.name
    if name in _REGISTRY and _REGISTRY[name] is not cls:
        raise ValueError(f"Adapter o nazwie {name!r} jest już zarejestrowany")
    _REGISTRY[name] = cls
    return cls


def registered() -> dict[str, type[SourceAdapter]]:
    return dict(_REGISTRY)
