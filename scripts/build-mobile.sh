#!/usr/bin/env bash
# Buduje aplikację mobilną z adresem serwera w sieci Wi-Fi wpisanym na start (można go zmienić w aplikacji).
#   ./scripts/build-mobile.sh            buduje i synchronizuje iOS i Android
#   ./scripts/build-mobile.sh ios        tylko iOS (potem: npx cap open ios, w Xcode wybierz swój zespół i telefon, Run)
#   ./scripts/build-mobile.sh android    tylko Android (potem: npx cap open android albo ./gradlew assembleDebug)
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
IP="$("$ROOT/scripts/lan_ip.sh")"
cd "$ROOT/frontend"
echo "Serwer domyślny w aplikacji: http://$IP:8000"
VITE_API_URL="http://$IP:8000" npm run build
npx cap sync ${1:-}
