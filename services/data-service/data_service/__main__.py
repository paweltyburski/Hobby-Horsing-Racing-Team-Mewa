"""CLI:
    python -m data_service run [źródło ...]   # pobierz (domyślnie wszystkie)
    python -m data_service sources            # lista źródeł i stan
    python -m data_service serve [--port 8000]
"""

from __future__ import annotations

import argparse
import logging
import sys

from . import db
from .adapters import all_adapters
from .config import Settings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="data_service")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p_run = sub.add_parser("run", help="Pobierz dane ze źródeł")
    p_run.add_argument("sources", nargs="*", help="Nazwy źródeł (domyślnie wszystkie)")
    sub.add_parser("sources", help="Pokaż źródła i ostatnie uruchomienia")
    p_serve = sub.add_parser("serve", help="Uruchom REST API")
    p_serve.add_argument("--host", default="127.0.0.1")
    p_serve.add_argument("--port", type=int, default=8000)
    p_serve.add_argument("--reload", action="store_true")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    settings = Settings.from_env()

    if args.cmd == "run":
        from .pipeline.run import run_all

        known = all_adapters()
        unknown = [s for s in args.sources if s not in known]
        if unknown:
            print(f"Nieznane źródła: {', '.join(unknown)}. Dostępne: {', '.join(known)}",
                  file=sys.stderr)
            return 2
        conn = db.connect(settings.db_path)
        results = run_all(conn, settings, args.sources or None)
        for r in results:
            line = f"{r.source:<20} {r.status:<6} stron={r.pages} rekordów={r.records} " \
                   f"scalonych={r.merged} pominiętych={r.skipped} usuniętych={r.removed}"
            print(line + (f"  BŁĄD: {r.error}" if r.error else ""))
        return 0 if all(r.status == "ok" for r in results) else 1

    if args.cmd == "sources":
        conn = db.connect(settings.db_path)
        for name, a in all_adapters().items():
            last = db.last_run(conn, name)
            state = f"{last['status']} @ {last['started_at']}" if last else "nigdy nie uruchomione"
            print(f"{name:<20} {a.kind:<7} {a.display_name}  [{state}]")
        return 0

    if args.cmd == "serve":
        import uvicorn

        uvicorn.run("data_service.api:app", host=args.host, port=args.port, reload=args.reload)
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
