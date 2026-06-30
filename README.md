# CLAW BOT 🦞

獨立運作嘅個人 AI Agent，透過 **Signal** 收發訊息。跑喺自己機，唔依賴雲端。

目標係一個 24/7 幫手：追蹤交易假設（連 Hypothesis Log）、做個人助理、自動 summary 半導體 / AI 市場新聞，支援定時早報同事件觸發 alert。

---

## 開發進度

| Phase | 內容 | 狀態 |
|-------|------|------|
| **Phase 1** | Signal 收發地基（echo bot） | ✅ 完成 |
| **Phase 2** | Claude API 對話 + SQLite 記憶（對話歷史 + user profile） | ✅ 完成 |
| Phase 3 | Hypothesis Log 整合（自然語言查詢 / 新增 / 更新）+ LangGraph routing | ⏳ 進行中 |
| Phase 4 | APScheduler 定時任務 + 每日早報（含圖表） | 待做 |
| Phase 5 | 事件觸發 + 股價 / 新聞 alert | 待做 |

---

## 架構

```
Signal app ──(websocket)──► listener ──► bot.py ──► claude_client ──► Claude API
     ▲                                      │              │
     └────(REST /v2/send)──── signal_client │              ▼
                                            └────────► db.py (SQLite)
                                                       對話記憶 + user profile
```

`signal-cli-rest-api` 行喺 Docker（json-rpc 模式），包住 signal-cli 做 REST + websocket API，Python 唔使掂 Java。FastAPI 啟動時把 websocket listener 當背景 task 跑。

訊息流程：listener 收到 Note to Self 訊息 → `bot.py` 判斷係 `/指令` 定一般對話 → 一般對話交 `claude_client` 帶埋 SQLite 記憶 call Claude → 回覆經 `signal_client` 發返。

---

## 技術棧

- **通訊**：signal-cli-rest-api（Docker, json-rpc 模式）
- **後端**：FastAPI + uvicorn
- **收訊息**：websockets（自動重連）
- **發訊息**：httpx → signal-cli REST
- **AI 核心**：Claude API（`claude-sonnet-4-6`）via anthropic SDK
- **記憶**：SQLite + SQLAlchemy 2.0（對話歷史 + user profile）
- **設定**：pydantic-settings（讀 `.env`）
- **環境**：WSL2 / Ubuntu、Python 3.11+、Docker Desktop

---

## 檔案結構

```
claw-bot/
├── docker-compose.yml      signal-cli-rest-api 容器設定
├── start.sh                一鍵啟動（容器 + bot）
├── requirements.txt
├── .env                    你嘅設定（唔會 commit）
├── .env.example            範本
├── .gitignore
└── app/
    ├── config.py           讀環境設定（含 Claude API key / model）
    ├── signal_client.py    發送文字 / 圖片 / 攞 link QR
    ├── listener.py         websocket 收訊息 + 自動重連 + 防迴圈
    ├── bot.py              訊息處理：/指令 + 一般對話轉 Claude
    ├── claude_client.py    Claude API + system prompt + 帶記憶
    ├── db.py               SQLite：對話歷史 + user profile
    └── main.py             FastAPI app + 啟動 listener + init DB
```

---

## 首次安裝

### 0. 前置：Docker + WSL

確認 WSL 入面用到 Docker：

```bash
docker --version
docker compose version
```

如果 `command not found`，去 Docker Desktop → Settings → **Resources → WSL Integration**，開啟你個 Ubuntu，撳 Apply & restart。

> ⚠️ 唔好喺 WSL `apt install docker.io` 另裝 Docker，會同 Docker Desktop 撞。
> ⚠️ Project 要放喺 WSL 檔案系統（`~/projects/...`），唔好放 `/mnt/c/...`，否則又慢又出問題。

### 1. 設定環境變數

```bash
cp .env.example .env
nano .env
```

兩個號碼都填**你 Signal 帳號註冊嗰個號碼**（國際格式，例如 `+852...`）。
**重要**：呢個號碼一定要同下面 step 3 容器報嘅號碼**一模一樣**（連每個數字都要啱）。

同時填埋 Claude API key（去 console.anthropic.com 拮，**唔同** claude.ai 訂閱，要另外充值）：

```dotenv
ANTHROPIC_API_KEY=sk-ant-你嘅key
CLAUDE_MODEL=claude-sonnet-4-6
```

### 2. 起容器

```bash
docker compose up -d
docker compose logs -f      # 確認冇 fatal，停喺 running
```

### 3. Link Signal 帳號（只需一次）

容器 ready 後，開瀏覽器去 `http://localhost:8000/link`（要先起 bot，見 step 4），會出 QR code。

1. 手機 Signal → 設定 → 已連結裝置 → 連結新裝置
2. 開到掃描畫面 **ready**，再 refresh 個 QR 頁面攞最新 QR，即刻掃（QR 有時效）
3. 掃完**等 30 秒到 1 分鐘**，畀容器完成 registration

確認帳號入咗容器（呢個號碼係權威，`.env` 要同佢一致）：

```bash
curl http://localhost:8080/v1/accounts
# 應該出 ["+852..."]，copy 呢個號碼落 .env
```

### 4. 裝依賴 + 起 bot

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

成功會見到：

```
claw.listener INFO Listener connected, waiting for messages
```

---

## 日常啟動

第一次裝完之後，每次開機淨係要：

```bash
cd ~/projects/claw-bot && ./start.sh
```

`start.sh` 會起容器同 bot。停 bot 撳 `Ctrl+C`；停容器 `docker compose down`。

---

## 測試

確認號碼讀啱：

```bash
curl http://localhost:8000/health        # number 要同 /v1/accounts 一致
```

測發送：

```bash
curl -X POST "http://localhost:8000/test/send?text=hello"
# {"sent": true} = OK，手機 Note to Self 會收到
```

測雙向：手機 Note to Self 打 `/ping` → 應回 `pong 🦞 CLAW BOT 在線`。

## 指令（Note to Self 入面打）

- `/help` — 顯示指令選單
- `/ping` — 測試在線
- `/forget` — 清走對話記憶，重新開始
- `/remember <事情>` — 叫 bot 記住一件關於你嘅事（存入 profile，之後對話都會帶）
- 其他任何文字 — 交畀 Claude 回覆，帶埋最近對話記憶

> CLAW BOT **淨係**回應你嘅 Note to Self，喺群組同收到其他人訊息時保持沉默。

---

## Troubleshooting（實戰踩過嘅坑）

**`docker: command not found`** — Docker Desktop 未開 WSL Integration。去 Settings → Resources → WSL Integration 開你個 distro。

**`permission denied ... docker.sock`** — user 未入 docker group：
```bash
sudo usermod -aG docker $USER
```
然後喺 Windows PowerShell 行 `wsl --shutdown`，重開 terminal。

**容器一起就 fatal / 不停 restart** — 睇 `docker compose logs --tail 50`。曾撞過 `AUTO_RECEIVE_SCHEDULE can't be used with mode json-rpc`：json-rpc 模式唔可以用嗰個 env var，移除即可。

**`/link` 出唔到 QR / listener 一直 Connection refused** — 容器未 running。`docker ps` 確認，再 `docker compose up -d`。

**Linking device failed** — QR 過期（要 ready 好手機先 refresh 即掃）；或者 config 污糟，清走重 link：
```bash
docker compose down
sudo rm -rf signal-cli-config
docker compose up -d
```
（記得手機「已連結裝置」移除舊嗰個殭屍 claw-bot）

**`{"sent": false}` / `Specified account does not exist`** — `.env` 號碼同容器帳號唔一致。以 `curl http://localhost:8080/v1/accounts` 報嘅為準，逐個數字核對（試過 `685` vs `648` 一個 typo 搞咗好耐）。改完 `Ctrl+C` 完全重啟 uvicorn，`curl .../health` 確認。

**Note to Self 打字冇反應** — 自己發畀自己嘅訊息行 `syncMessage` 唔係 `dataMessage`，listener 已 handle。若仍冇反應，確認 `/health` 同 `/v1/accounts` 號碼一致、listener log 有 `Listener connected`。

**`git push` 卡住 / timeout** — 多數係 Cloudflare WARP 干擾 WSL2 HTTPS，暫時閂 WARP 再 push。

---

## 安全提示

- `.env` 同 `signal-cli-config/` 含帳號機密，已喺 `.gitignore`，**唔好 commit**。
- Commit 前一定 `git status` 確認呢兩個唔喺清單。
- Repo 設 **Private**。

---

## 下一步：Phase 3

接你現有嘅 **Hypothesis Log**（市場假設誌）SQLite DB，等你可以喺 Signal 直接用自然語言查 / 加 / 更新交易假設（例如「幫我查下昨天嘅 Hypothesis 有冇錯」）。同時引入 LangGraph 做 intent routing，判斷你嘅訊息係查假設、問市場、定一般對話，route 去對應嘅 handler。