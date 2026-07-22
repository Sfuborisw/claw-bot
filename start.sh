#!/usr/bin/env bash
# CLAW BOT 一鍵啟動
# 唔單止等容器 HTTP 通，仲等到 signal 帳號真正 load 到先起 bot。
# 容器有個已知時序問題：啟動後 /v1/accounts 會短暫回 []，
# 要 restart 一次先 load 到帳號。呢個 script 自動處理。
# 下載後記得畀執行權限(WSL 覆蓋檔案會甩 executable bit,你之前撞過):
# bashcd ~/projects/claw-bot
# chmod +x start.sh
set -e
cd "$(dirname "$0")"

# 由 .env 讀你個 signal 號碼，用嚟確認帳號 load 咗未
# SIGNAL_NUMBER=$(grep -E '^SIGNAL_NUMBER=' .env | cut -d= -f2- | tr -d '"' | tr -d "'")
SIGNAL_NUMBER=$(grep -E '^SIGNAL_NUMBER=' .env | cut -d= -f2- | tr -d '"' | tr -d "'" | tr -d '\r')

echo "🦞 啟動 signal-cli 容器..."
docker compose up -d

# 等帳號真正 load。最多試 2 個 restart cycle。
account_ready() {
  # 回 0（true）如果 /v1/accounts 包含我哋個號碼
  curl -sf http://localhost:8080/v1/accounts 2>/dev/null | grep -qF "$SIGNAL_NUMBER"
}

for cycle in 1 2 3; do
  echo "🦞 等帳號 load（第 $cycle 輪，最多 40 秒）..."
  for i in $(seq 1 40); do
    if account_ready; then
      echo "🦞 帳號 ready：$SIGNAL_NUMBER ✅"
      break 2
    fi
    sleep 1
  done
  # 40 秒都仲係空 -> restart 容器再試（就係你手動做嗰下）
  echo "🦞 帳號仲未 load，restart 容器再試..."
  docker compose restart
  sleep 3
done

if ! account_ready; then
  echo "⚠️ 試咗都 load 唔到帳號。可能要重新 link。"
  echo "   檢查：curl http://localhost:8080/v1/accounts"
  echo "   （仲係 [] 就去手機 Signal 睇 linked device 仲喺唔喺）"
  # 唔 exit，照起 bot，等你可以用 /link 重新連
fi

echo "🦞 啟動 CLAW BOT..."
source .venv/bin/activate
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload