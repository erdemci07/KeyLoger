#!/usr/bin/env bash
set -Eeuo pipefail

APP_DIR="/workspace/MinikFistikStudio"
VENV_PATH="/workspace/.venv"

if [[ ! -d "$APP_DIR" ]]; then
  echo "Hata: Studio dizini bulunamadı: $APP_DIR" >&2
  exit 1
fi
cd "$APP_DIR"

if [[ -n "$(git status --porcelain --untracked-files=no)" ]]; then
  echo "Hata: takip edilen yerel değişiklikler var. Güncellemeden önce commit veya stash yapın." >&2
  git status --short --untracked-files=no >&2
  exit 1
fi

git fetch origin
git checkout main
git pull --ff-only origin main

if [[ ! -d "$VENV_PATH" ]]; then
  echo "Hata: sanal ortam bulunamadı: $VENV_PATH" >&2
  exit 1
fi
# shellcheck disable=SC1091
source "$VENV_PATH/bin/activate"
python -m pip install -e .

exec scripts/restart_studio.sh
