#!/usr/bin/env bash
# Demo w sieci Wi-Fi: Mewa API dostępne dla telefonów w tej samej sieci.
# Serwis danych startuje obok, ale tylko lokalnie (127.0.0.1:8001) – telefony rozmawiają wyłącznie z Mewą.
#   ./scripts/start-lan.sh            backend (Mewa na porcie 8000 + serwis danych)
#   ./scripts/start-lan.sh --web      backend + wersja webowa (port 5173) do otwarcia w przeglądarce telefonu
set -euo pipefail
source "$(dirname "$0")/_services.sh"
IP="$("$ROOT/scripts/lan_ip.sh")"

start_data_service

echo ""
echo "  Adres serwera Mewy dla telefonów:  http://$IP:8000"
echo "  (w aplikacji: Konto → Serwer Mewy, albo okno pokaże się samo przy pierwszym starcie)"
echo "  Telefon musi być w tej samej sieci Wi-Fi. Gdy macOS zapyta o połączenia przychodzące dla Pythona, kliknij Zezwól."
echo ""

if [ "${1:-}" = "--web" ]; then
  echo "  Wersja webowa:  http://$IP:5173"
  (cd "$ROOT/frontend" && VITE_API_URL="http://$IP:8000" npx vite --host 0.0.0.0 --port 5173) &
fi

cd "$MEWA_DIR"
"$MEWA_PY" -m mewa --host 0.0.0.0 --port 8000
