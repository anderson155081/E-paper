#!/usr/bin/env bash
# 一鍵啟動電子紙伺服器。用法：在 server 資料夾執行 ./run.sh
set -euo pipefail
cd "$(dirname "$0")"

if ! command -v uv >/dev/null 2>&1; then
  echo "找不到 uv。請先執行：brew install uv" >&2
  exit 1
fi
if [ ! -f .env ]; then
  cp .env.example .env
  echo "已建立 .env。要顯示天氣，請照 docs/guides/03-申請API金鑰.md 填入金鑰。"
fi

uv sync -q
uv run python -m elecpaper.secrets_init .env
if ! compgen -G "$HOME/Library/Caches/ms-playwright/chromium*" > /dev/null \
   && ! compgen -G "$HOME/.cache/ms-playwright/chromium*" > /dev/null; then
  echo "第一次執行：下載排版用的 Chromium（約 150MB）…"
  uv run playwright install chromium
fi

HOST="$(scutil --get LocalHostName 2>/dev/null || hostname -s).local"
echo
echo "伺服器啟動中。手機（連同一個 WiFi）打開： http://$HOST:8000"
echo "板子的 secrets.h： SERVER_URL \"http://$HOST:8000\"，DEVICE_TOKEN 見 server/.env"
echo "按 Ctrl+C 停止。"
echo
exec uv run python -m elecpaper.main
