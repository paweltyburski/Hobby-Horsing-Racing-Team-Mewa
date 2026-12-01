from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

SERVICE_DIR = Path(__file__).resolve().parent.parent
PACKAGE_DATA_DIR = Path(__file__).resolve().parent / "data"

load_dotenv(SERVICE_DIR / ".env")


@dataclass(frozen=True)
class Settings:
    data_service_url: str  # adres serwisu danych, np. http://127.0.0.1:8001
    ingest_key: str  # klucz X-Ingest-Key do dosyłania wydarzeń organizatorów

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            data_service_url=(os.getenv("DATA_SERVICE_URL") or "http://127.0.0.1:8001").rstrip("/"),
            ingest_key=os.getenv("INGEST_KEY") or "dev-ingest-key",
        )
