#!/usr/bin/env bash
# Jednorazowa instalacja obu serwisów backendu (osobne środowiska Pythona) i pierwsze pobranie danych.
#   ./scripts/setup.sh
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PY="${PYTHON:-python3}"
command -v "$PY" >/dev/null || PY=python

for svc in data-service mewa-backend; do
  echo "== $svc"
  cd "$ROOT/services/$svc"
  [ -d .venv ] || "$PY" -m venv .venv
  if [ -x .venv/bin/python ]; then VPY=.venv/bin/python; else VPY=.venv/Scripts/python.exe; fi
  "$VPY" -m pip install -q -e ".[dev]"
  [ -f .env ] || cp .env.example .env
done

echo "== pierwsze pobranie wydarzeń (kilka minut)"
cd "$ROOT/services/data-service"
if [ -x .venv/bin/python ]; then VPY=.venv/bin/python; else VPY=.venv/Scripts/python.exe; fi
"$VPY" -m data_service run || echo "Część źródeł się nie pobrała – szczegóły powyżej (reszta działa)."

echo ""
echo "Gotowe. Start: ./scripts/dev.sh (komputer) albo ./scripts/start-lan.sh (telefony w Wi-Fi)."
