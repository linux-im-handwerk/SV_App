#!/usr/bin/env bash
# SV App – alles in einem: Repo holen, starten, Browser oeffnen.
# Nutzung: ./start.sh   (oder: bash start.sh)
set -euo pipefail

REPO_URL="https://github.com/linux-im-handwerk/SV_App.git"
BRANCH="${SV_APP_BRANCH:-vibe/sv-app-80db4c}"
DIR="${SV_APP_DIR:-$HOME/SV_App}"
PORT="${SV_APP_PORT:-8000}"
URL="http://127.0.0.1:${PORT}"

echo "==> 1/4 Dateien holen (${BRANCH}) ..."
if [ -d "$DIR/.git" ]; then
  git -C "$DIR" fetch origin
  git -C "$DIR" checkout "$BRANCH"
  git -C "$DIR" pull --ff-only origin "$BRANCH"
else
  git clone --branch "$BRANCH" "$REPO_URL" "$DIR"
fi

echo "==> 2/4 Voraussetzungen pruefen ..."
if ! command -v python3 >/dev/null 2>&1; then
  echo "FEHLER: python3 wurde nicht gefunden. Bitte Python 3 installieren." >&2
  exit 1
fi
echo "    python3: $(python3 --version 2>&1)"
if ! command -v pdflatex >/dev/null 2>&1 && ! command -v xelatex >/dev/null 2>&1; then
  echo "    Hinweis: kein LaTeX-Compiler gefunden – PDF-Export steht nicht zur Verfuegung (.tex-Download schon)."
fi
echo "    Keine weiteren Pakete noetig (nur Python-Standardbibliothek)."

echo "==> 3/4 Server starten auf ${URL} ..."
cd "$DIR"
python3 server.py &
SERVER_PID=$!
trap 'kill "$SERVER_PID" 2>/dev/null || true' EXIT
sleep 1
if ! kill -0 "$SERVER_PID" 2>/dev/null; then
  echo "FEHLER: Server konnte nicht starten." >&2
  exit 1
fi

echo "==> 4/4 Browser oeffnen ..."
if command -v xdg-open >/dev/null 2>&1; then
  xdg-open "$URL" >/dev/null 2>&1 || true
elif command -v open >/dev/null 2>&1; then
  open "$URL" >/dev/null 2>&1 || true
elif command -v cmd >/dev/null 2>&1; then
  cmd /c start "$URL" >/dev/null 2>&1 || true
else
  echo "    Kein Browser-Kommando gefunden – bitte manuell oeffnen: ${URL}"
fi

echo "SV App laeuft: ${URL}  (Strg+C zum Beenden)"
wait "$SERVER_PID"
