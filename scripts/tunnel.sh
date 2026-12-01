#!/usr/bin/env bash
# Publiczny tunel HTTPS (Cloudflare quick tunnel) do Mewa API na porcie 8000 – dla narzędzi ElevenLabs.
# Najpierw uruchom backend: ./scripts/dev.sh (w osobnym terminalu).
#   ./scripts/tunnel.sh             wypisuje adres tunelu i trzy adresy narzędzi; Ctrl+C kończy tunel
#   ./scripts/tunnel.sh --dry-run   tylko pokazuje, co zostałoby uruchomione (bez tunelu)
# Uwaga: adres zmienia się przy każdym restarcie tunelu.
set -euo pipefail

PORT="${PORT:-8000}"
DRY_RUN=0
case "${1:-}" in
  -h|--help) sed -n '2,6p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
  --dry-run) DRY_RUN=1 ;;
  "") ;;
  *) echo "Nieznana opcja: $1 (użyj --help)"; exit 1 ;;
esac

# cloudflared z systemu, a jeśli go nie ma – przez npx (wymaga Node.js)
if command -v cloudflared >/dev/null 2>&1; then
  CMD=(cloudflared)
elif command -v npx >/dev/null 2>&1; then
  CMD=(npx --yes cloudflared)
else
  echo "Brak cloudflared i npx. Zainstaluj cloudflared (winget install Cloudflare.cloudflared / brew install cloudflared) albo Node.js."
  exit 1
fi

if ! curl -fsS "http://localhost:$PORT/health" >/dev/null 2>&1; then
  echo "Uwaga: Mewa API nie odpowiada na http://localhost:$PORT/health – uruchom ./scripts/dev.sh"
fi

if [ "$DRY_RUN" = 1 ]; then
  echo "Uruchomiłbym: ${CMD[*]} tunnel --no-autoupdate --url http://localhost:$PORT"
  exit 0
fi

LOG="$(mktemp -t mewa-tunnel.XXXXXX)"

"${CMD[@]}" tunnel --no-autoupdate --url "http://localhost:$PORT" >"$LOG" 2>&1 &
TUNNEL_PID=$!
trap 'kill $TUNNEL_PID 2>/dev/null; rm -f "$LOG"' EXIT INT TERM

# Czekamy (do ~60 s) na adres *.trycloudflare.com w logu
URL=""
for _ in $(seq 1 120); do
  URL="$(grep -oE 'https://[a-z0-9-]+\.trycloudflare\.com' "$LOG" | head -n1 || true)"
  [ -n "$URL" ] && break
  if ! kill -0 "$TUNNEL_PID" 2>/dev/null; then
    echo "cloudflared zakończył się błędem:"; cat "$LOG"; exit 1
  fi
  sleep 0.5
done
if [ -z "$URL" ]; then
  echo "Nie udało się odczytać adresu tunelu. Log:"; cat "$LOG"; exit 1
fi

echo ""
echo "  Tunel:            $URL"
echo "  Health:           $URL/health"
echo ""
echo "  Narzędzia ElevenLabs:"
echo "    search_events   $URL/api/tools/search-events"
echo "    plan_day        $URL/api/tools/plan-day"
echo "    manage_schedule $URL/api/tools/manage-schedule"
echo ""
echo "  Ctrl+C kończy tunel."

wait "$TUNNEL_PID"
