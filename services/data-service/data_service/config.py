from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

SERVICE_DIR = Path(__file__).resolve().parent.parent
PACKAGE_DATA_DIR = Path(__file__).resolve().parent / "data"

load_dotenv(SERVICE_DIR / ".env")


def _bool(value: str | None, default: bool) -> bool:
    if value is None or value == "":
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    db_path: Path
    user_agent: str
    http_min_interval: float
    days_ahead: int
    geocoder: str  # "none" | "nominatim"
    scheduler_enabled: bool
    ingest_key: str = "dev-ingest-key"

    @classmethod
    def from_env(cls) -> "Settings":
        db_path = os.getenv("DB_PATH") or str(SERVICE_DIR / "var" / "data.sqlite")
        return cls(
            db_path=Path(db_path),
            user_agent=os.getenv("USER_AGENT")
            or "Mozilla/5.0 (compatible; GdanskNaDzisHackathonBot/0.1)",
            http_min_interval=float(os.getenv("HTTP_MIN_INTERVAL") or 1.0),
            days_ahead=int(os.getenv("DAYS_AHEAD") or 14),
            geocoder=(os.getenv("GEOCODER") or "none").strip().lower(),
            scheduler_enabled=_bool(os.getenv("SCHEDULER_ENABLED"), False),
            ingest_key=os.getenv("INGEST_KEY") or "dev-ingest-key",
        )
