"""Pole `accessible`: jedna reguła dostępności dla frontendu, planera i agenta głosowego."""

from __future__ import annotations

import json

import pytest

from data_service.models import Accessibility, Event
from tests.test_dedup import ev


@pytest.mark.parametrize(
    "acc, expected",
    [
        (None, None),
        (dict(), None),
        (dict(elevator=True), None),  # sama winda nie mówi, czy wejście jest bez barier
        (dict(step_free=True), True),
        (dict(declared_accessible=True), True),
        (dict(step_free=False), False),
        (dict(step_free=False, declared_accessible=True), True),
    ],
)
def test_accessible(acc, expected):
    e = ev("1", "Koncert", accessibility=None if acc is None else Accessibility(origin="source", **acc))
    assert e.accessible is expected


def test_accessible_is_serialized_and_round_trips():
    e = ev("1", "Koncert", accessibility=Accessibility(origin="source", step_free=True))
    payload = json.loads(e.model_dump_json())
    assert payload["accessible"] is True
    assert Event.model_validate(payload).accessible is True  # zapis w bazie i odczyt
