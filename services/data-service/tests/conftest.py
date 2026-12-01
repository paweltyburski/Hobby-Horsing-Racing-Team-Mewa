from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

from data_service.adapters.base import RawPage
from data_service.config import Settings
from data_service.timeutil import now_utc

FIXTURES = Path(__file__).parent / "fixtures"
TODAY = date(2026, 12, 1)  # dzień, w którym zapisano fixtures


def load_page(source: str, filename: str, url: str = "https://example.test/") -> RawPage:
    body = (FIXTURES / source / filename).read_bytes()
    return RawPage(url=url, status=200, content_type="application/json", body=body,
                   fetched_at=now_utc())


@pytest.fixture
def settings(tmp_path) -> Settings:
    return Settings(
        db_path=tmp_path / "test.sqlite",
        user_agent="test",
        http_min_interval=0,
        days_ahead=14,
        geocoder="none",
        scheduler_enabled=False,
    )
