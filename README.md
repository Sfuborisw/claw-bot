# CLAW BOT — Phase 1 (Echo Bot)

獨立運作嘅 AI Agent，透過 Signal 收發訊息。Phase 1 目標：打通 Signal ↔ Python，得到一個可以收訊息、回文字同圖片嘅 echo bot。

## 架構

```
Signal app  ──(websocket)──►  Python listener  ──►  bot logic
     ▲                                                   │
     └──────────(REST POST /v2/send)──────────  signal_client
```

`signal-cli-rest-api` 跑喺 Docker，包住 signal-cli 做一個 REST + websocket API，Python 唔使掂 Java。

## 環境需求

- WSL / Ubuntu（你已有）
- Docker + Docker Compose
- Python 3.11+
- 一個 Signal 帳號（你自己嘅手機）

## 步驟

### 1. 設定環境變數

```bash
cp .env.example .env
```

編輯 `.env`，填入你嘅 Signal 號碼（國際格式，例如 `+1604xxxxxxx`）。
`SIGNAL_NUMBER` 同 `OWNER_NUMBER` 通常一樣（你 link 自己部機）。

### 2. 起 signal-cli-rest-api 容器

```bash
docker compose up -d
docker compose logs -f          # 確認 container 起到
```

### 3. Link 你嘅 Signal 帳號（只需做一次）

裝 Python 依賴後起 FastAPI（見步驟 4），然後喺瀏覽器開：

```
http://localhost:8000/link
```

會見到一個 QR code。喺手機開 Signal → 設定 → 已連結裝置 → 連結新裝置 → 掃描個 QR。

> 注意：QR code 有時效，掃唔到就 refresh 個頁面再嚟一次。

### 4. 裝依賴 + 起 bot

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

起咗之後 listener 會自動 connect websocket，log 會出 `Listener connected`。

### 5. 測試

用你嘅手機 Signal，搵返你自己個帳號（Note to Self 或者由另一部裝置）發：

- `ping` → bot 回 `pong 🦞 CLAW BOT 在線`
- `help` → bot 回指令選單
- 任何文字 → bot echo 返

或者用 API 手動測試發送：

```bash
curl -X POST "http://localhost:8000/test/send?text=hello"
```

## 檔案結構

```
claw-bot/
├── docker-compose.yml      signal-cli-rest-api 容器
├── requirements.txt
├── .env                    你嘅設定（唔好 commit）
├── app/
│   ├── config.py           環境設定
│   ├── signal_client.py    發送文字 / 圖片 / 攞 QR
│   ├── listener.py         websocket 收訊息 + 自動重連
│   ├── bot.py              訊息處理（Phase 1 = echo）
│   └── main.py             FastAPI app + 啟動 listener
```

## 常見問題

**listener 連唔到 websocket** — 確認 Docker container 喺 `MODE=json-rpc`（睇 `docker compose logs`），同埋 `.env` 個 port 啱。

**發訊息 400 / 500** — 多數係號碼格式錯（一定要國際格式 `+1...`），或者帳號未 link 成功。

**Phase 1 完成標準** — 你喺 Signal 打字，bot 即時回覆。打通之後就可以入 Phase 2（接 Claude API 做真正對話）。

## 下一步：Phase 2

`bot.py` 嘅 `handle_message` 就係之後接 orchestrator 嘅位。Phase 2 會喺呢度加 LangGraph + Claude API，把 echo 換成真正嘅 AI 對話同 intent routing。
