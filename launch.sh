#!/usr/bin/env bash
# Asset Studio launcher: starts the dev server and opens the browser.
#
#   bash launch.sh                 # Python webapp on http://127.0.0.1:5174/
#   bash launch.sh --port 8080     # custom port
#   bash launch.sh --static       # serve the standalone debug/index.html tool
#   bash launch.sh --no-open      # start the server only
#
# Note: this workspace lives on /sdcard (mounted noexec), so run it with `bash launch.sh`.
set -euo pipefail

PORT=5174
OPEN=1
MODE=webapp
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

while [ $# -gt 0 ]; do
  case "$1" in
    --port) PORT="${2:?missing port}"; shift 2 ;;
    --no-open) OPEN=0; shift ;;
    --static) MODE=static; shift ;;
    -h|--help) sed -n '2,9p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "Unknown option: $1" >&2; exit 2 ;;
  esac
done

URL="http://127.0.0.1:${PORT}/"
if [ "$MODE" = webapp ]; then READY_URL="${URL}api/health"; else READY_URL="$URL"; fi

probe() {
  python3 - "$READY_URL" <<'PY'
import sys
import urllib.request
try:
    urllib.request.urlopen(sys.argv[1], timeout=2).read()
except Exception:
    sys.exit(1)
PY
}

open_url() {
  [ "$OPEN" = 1 ] || return 0
  if command -v xdg-open >/dev/null 2>&1; then
    xdg-open "$URL" >/dev/null 2>&1 &
  elif command -v termux-open >/dev/null 2>&1; then
    termux-open "$URL"
  elif command -v am >/dev/null 2>&1; then
    am start -a android.intent.action.VIEW -d "$URL" >/dev/null 2>&1
  elif command -v open >/dev/null 2>&1; then
    open "$URL"
  else
    echo "Open $URL in your browser."
  fi
}

if probe; then
  echo "Asset Studio is already running at $URL"
  open_url
  exit 0
fi

cd "$ROOT"
if [ "$MODE" = static ]; then
  python3 -m http.server "$PORT" --bind 127.0.0.1 --directory debug &
else
  python3 python_webapp/app.py --port "$PORT" &
fi
SERVER_PID=$!
cleanup() {
  kill "$SERVER_PID" 2>/dev/null || true
  wait "$SERVER_PID" 2>/dev/null || true
}
trap cleanup EXIT
trap 'cleanup; exit 130' INT
trap 'cleanup; exit 143' TERM

for _ in $(seq 1 50); do
  probe && break
  if ! kill -0 "$SERVER_PID" 2>/dev/null; then
    echo "Server failed to start." >&2
    exit 1
  fi
  sleep 0.2
done

if ! probe; then
  echo "Server did not become ready at $URL" >&2
  exit 1
fi

echo "Asset Studio running at $URL  (Ctrl+C to stop)"
open_url
wait "$SERVER_PID"
