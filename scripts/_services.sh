#!/usr/bin/env bash
# Wspólne funkcje skryptów: ścieżki do Pythona w venv obu serwisów i start serwisu danych.
# (macOS/Linux: .venv/bin/python, Windows/Git Bash: .venv/Scripts/python.exe)

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DATA_DIR="$ROOT/services/data-service"
MEWA_DIR="$ROOT/services/mewa-backend"

venv_python() {
  local dir="$1"
  if [ -x "$dir/.venv/bin/python" ]; then echo "$dir/.venv/bin/python"
  elif [ -x "$dir/.venv/Scripts/python.exe" ]; then echo "$dir/.venv/Scripts/python.exe"
  else echo ""; fi
}

DATA_PY="$(venv_python "$DATA_DIR")"
MEWA_PY="$(venv_python "$MEWA_DIR")"
if [ -z "$DATA_PY" ] || [ -z "$MEWA_PY" ]; then
  echo "Brak środowisk Pythona. Uruchom najpierw: ./scripts/setup.sh"
  exit 1
fi

# Serwis danych zawsze tylko lokalnie (127.0.0.1:8001): z zewnątrz rozmawia się wyłącznie z Mewą.
# Odświeżanie źródeł w tle włączone (SCHEDULER_ENABLED), chyba że ustawiono inaczej.
start_data_service() {
  (cd "$DATA_DIR" && SCHEDULER_ENABLED="${SCHEDULER_ENABLED:-true}" \
    "$DATA_PY" -m uvicorn data_service.api:app --host 127.0.0.1 --port 8001) &
  DATA_PID=$!
  trap 'kill $DATA_PID 2>/dev/null' EXIT INT TERM
  for _ in $(seq 1 40); do
    curl -fs http://127.0.0.1:8001/health >/dev/null 2>&1 && return 0
    sleep 0.5
  done
  echo "Serwis danych nie wstał na porcie 8001."
  exit 1
}
