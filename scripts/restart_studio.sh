#!/usr/bin/env bash
set -Eeuo pipefail

VENV_PATH="/workspace/.venv"
APP_DIR="/workspace/MinikFistikStudio"
export COMFYUI_URL="${COMFYUI_URL:-http://127.0.0.1:8188}"
export STUDIO_HOST="${STUDIO_HOST:-0.0.0.0}"
export STUDIO_PORT="${STUDIO_PORT:-7860}"

if [[ ! -d "$VENV_PATH" ]]; then
  echo "Hata: sanal ortam bulunamadı: $VENV_PATH" >&2
  exit 1
fi
if [[ ! -d "$APP_DIR" ]]; then
  echo "Hata: Studio dizini bulunamadı: $APP_DIR" >&2
  exit 1
fi

# shellcheck disable=SC1091
source "$VENV_PATH/bin/activate"
cd "$APP_DIR"
mkdir -p runtime
PID_FILE="runtime/studio-ui.pid"
LOG_FILE="runtime/studio-ui.log"

if [[ -f "$PID_FILE" ]]; then
  old_pid="$(cat "$PID_FILE")"
  if [[ "$old_pid" =~ ^[0-9]+$ ]] && ps -p "$old_pid" -o args= | grep -F "studio.ui" >/dev/null 2>&1; then
    echo "Mevcut MinikFıstık Studio süreci durduruluyor: $old_pid"
    kill "$old_pid" || true
    for _ in {1..20}; do
      if ! ps -p "$old_pid" >/dev/null 2>&1; then
        break
      fi
      sleep 0.5
    done
    if ps -p "$old_pid" >/dev/null 2>&1; then
      kill -TERM "$old_pid" || true
    fi
  fi
fi

nohup python -m studio.ui >"$LOG_FILE" 2>&1 &
new_pid="$!"
echo "$new_pid" >"$PID_FILE"
echo "Studio başlatıldı. PID: $new_pid"

health_url="http://127.0.0.1:${STUDIO_PORT}/"
for _ in {1..30}; do
  if python - "$health_url" <<'PY' >/dev/null 2>&1
from urllib.request import urlopen
import sys
with urlopen(sys.argv[1], timeout=2) as response:
    raise SystemExit(0 if response.status < 500 else 1)
PY
  then
    echo "MinikFıstık Studio hazır: ${health_url}"
    echo "Log: ${APP_DIR}/${LOG_FILE}"
    echo "PID: ${APP_DIR}/${PID_FILE}"
    exit 0
  fi
  sleep 1
done

echo "Studio başlatıldı ancak port yanıtı doğrulanamadı. Log dosyasını kontrol edin: ${APP_DIR}/${LOG_FILE}" >&2
exit 1
