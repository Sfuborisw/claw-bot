cd ~/projects/claw-bot
cat > start.sh << 'EOF'
#!/usr/bin/env bash
# CLAW BOT 一鍵啟動
set -e
cd "$(dirname "$0")"

echo "🦞 啟動 signal-cli 容器..."
docker compose up -d

echo "🦞 啟動 CLAW BOT..."
source .venv/bin/activate
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
EOF

chmod +x start.sh