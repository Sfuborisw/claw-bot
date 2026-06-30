#!/usr/bin/env bash
# CLAW BOT 一鍵啟動
set -e
cd "$(dirname "$0")"

echo "🦞 啟動 signal-cli 容器..."
docker compose up -d

echo "🦞 等容器 ready..."
for i in $(seq 1 30); do
  if curl -sf http://localhost:8080/v1/accounts >/dev/null 2>&1; then
    echo "🦞 容器 ready！"
    break
  fi
  sleep 1
done

echo "🦞 啟動 CLAW BOT..."
source .venv/bin/activate
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
