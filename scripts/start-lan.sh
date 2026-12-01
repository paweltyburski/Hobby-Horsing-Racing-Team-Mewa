#!/usr/bin/env bash
# Demo w sieci Wi-Fi: backend dostępny dla telefonów w tej samej sieci.
#   ./scripts/start-lan.sh            backend (port 8000)
#   ./scripts/start-lan.sh --web      backend + wersja webowa (port 5173) do otwarcia w przeglądarce telefonu
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
IP="$("$ROOT/scripts/lan_ip.sh")"
PY="$ROOT/services/data-service/.venv/bin/python"
[ -x "$PY" ] || { echo "Najpierw zainstaluj backend (README, sekcja Jak uruchomić)."; exit 1; }

echo ""
echo "  Adres serwera Mewy dla telefonów:  http://$IP:8000"
echo "  (w aplikacji: Konto → Serwer Mewy, albo okno pokaże się samo przy pierwszym starcie)"
echo "  Telefon musi być w tej samej sieci Wi-Fi. Gdy macOS zapyta o połączenia przychodzące dla Pythona, kliknij Zezwól."
echo ""

if [ "${1:-}" = "--web" ]; then
  echo "  Wersja webowa:  http://$IP:5173"
  (cd "$ROOT/frontend" && VITE_API_URL="http://$IP:8000" npx vite --host 0.0.0.0 --port 5173) &
fi

cd "$ROOT/services/data-service"
exec "$PY" -m uvicorn data_service.api:app --host 0.0.0.0 --port 8000
