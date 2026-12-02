#!/usr/bin/env bash
# Backend na komputerze: serwis danych (127.0.0.1:8001) + Mewa API (http://localhost:8000).
#   ./scripts/dev.sh            oba serwisy
#   ./scripts/dev.sh --web      dodatkowo frontend (http://localhost:5173)
set -euo pipefail
source "$(dirname "$0")/_services.sh"

start_data_service
echo ""
echo "  Serwis danych:  http://127.0.0.1:8001/docs"
echo "  Mewa API:       http://localhost:8000/docs"

if [ "${1:-}" = "--web" ]; then
  echo "  Frontend:       http://localhost:5173"
  (cd "$ROOT/frontend" && npx vite --port 5173) &
fi
echo ""

cd "$MEWA_DIR"
"$MEWA_PY" -m mewa --host 127.0.0.1 --port 8000
