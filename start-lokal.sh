#!/usr/bin/env bash
# Lokaler Schnellstart: startet die SV App direkt aus diesem Verzeichnis,
# ohne etwas herunterzuladen. Nutzung: ./start-lokal.sh
set -euo pipefail

cd "$(dirname "$0")"
PORT="${SV_APP_PORT:-8000}"
URL="http://127.0.0.1:${PORT}"

if ! command -v python3 >/dev/null 2>&1; then
  echo "FEHLER: python3 wurde nicht gefunden. Bitte Python 3 installieren." >&2
  exit 1
fi

SV_APP_PORT="$PORT" python3 server.py &
PID=$!
trap 'kill "$PID" 2>/dev/null || true' EXIT
sleep 1
if ! kill -0 "$PID" 2>/dev/null; then
  echo "FEHLER: Server konnte nicht starten." >&2
  exit 1
fi

if command -v xdg-open >/dev/null 2>&1; then
  xdg-open "$URL" >/dev/null 2>&1 || true
elif command -v open >/dev/null 2>&1; then
  open "$URL" >/dev/null 2>&1 || true
elif command -v cmd >/dev/null 2>&1; then
  cmd /c start "$URL" >/dev/null 2>&1 || true
else
  echo "Kein Browser-Kommando gefunden – bitte manuell oeffnen: ${URL}"
fi

echo "SV App laeuft: ${URL}  (Strg+C zum Beenden)"
wait "$PID"
