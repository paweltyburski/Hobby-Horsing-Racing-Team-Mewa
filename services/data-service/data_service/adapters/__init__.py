"""Adaptery źródeł. Każdy moduł w tym pakiecie (bez prefiksu `_`) jest ładowany automatycznie."""

from __future__ import annotations

import importlib
import pkgutil

from .base import SourceAdapter, registered

_SKIP = {"base"}
_discovered = False


def discover() -> None:
    global _discovered
    if _discovered:
        return
    for mod in pkgutil.iter_modules(__path__):
        if mod.name.startswith("_") or mod.name in _SKIP:
            continue
        importlib.import_module(f"{__name__}.{mod.name}")
    _discovered = True


def all_adapters() -> dict[str, SourceAdapter]:
    discover()
    return {name: cls() for name, cls in sorted(registered().items())}


def get_adapter(name: str) -> SourceAdapter:
    adapters = all_adapters()
    if name not in adapters:
        raise KeyError(f"Nieznane źródło {name!r}. Dostępne: {', '.join(adapters)}")
    return adapters[name]
