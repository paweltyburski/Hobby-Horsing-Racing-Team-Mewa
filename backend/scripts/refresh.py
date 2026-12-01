"""Pobiera wydarzenia ze źródeł i zapisuje migawkę do data/events.json.

Uruchomienie (z katalogu backend):  uv run python -m scripts.refresh [--days 2]
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.geocode import geocode_events  # noqa: E402
from app.sources import jzg  # noqa: E402
from app.store import DATA_FILE, TZ  # noqa: E402


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--days", type=int, default=2, help="ile dni od dziś")
    args = p.parse_args()
    today = datetime.now(TZ).date()
    day_to = today + timedelta(days=args.days - 1)

    events: list[dict] = []
    print(f"Jestem z Gdańska {today}..{day_to}")
    raw = jzg.fetch(today, day_to)
    print(f"  pobrano {len(raw)}")
    events += raw

    events = geocode_events(events)
    with_coords = sum(1 for e in events if e["lat"] is not None)
    print(f"  w Gdańsku: {len(events)}, ze współrzędnymi: {with_coords}")

    DATA_FILE.parent.mkdir(parents=True, exist_ok=True)
    DATA_FILE.write_text(json.dumps({
        "generated_at": datetime.now(TZ).isoformat(timespec="seconds"),
        "range": [today.isoformat(), day_to.isoformat()],
        "events": events,
    }, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Zapisano {DATA_FILE}")


if __name__ == "__main__":
    main()
