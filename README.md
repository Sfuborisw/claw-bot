# CLAW BOT 🦞

獨立運作嘅個人 AI Agent，透過 **Signal** 收發訊息。跑喺自己機，唔依賴雲端。

目標係一個 24/7 幫手：追蹤交易假設（連 Hypothesis Log）、做個人助理、自動 summary 半導體 / AI 市場新聞，支援定時早報同事件觸發 alert。

---

## 開發進度

| Phase | 內容 | 狀態 |
|-------|------|------|
| **Phase 1** | Signal 收發地基（echo bot） | ✅ 完成 |
| **Phase 2** | Claude API 對話 + SQLite 記憶（對話歷史 + user profile） | ✅ 完成 |
| **Phase 3** | Hypothesis Log 整合（自然語言查詢 / 分析 / 新增）+ LangGraph routing | ✅ 完成 |
| **Phase 4a** | APScheduler 每日早報（股價 + 待驗證假設提醒）+ 關注清單 / 靜音 | ✅ 完成 |
| Phase 4b | 早報加 matplotlib 走勢圖 | 待做 |
| Phase 5 | 事件觸發 + 股價 / 新聞 alert | 待做 |

---

## 架構

```
                                          ┌─► chat ──► claude_client ─► Claude API
                                          │
Signal ─(ws)─► listener ─► bot.py ─► graph.py (LangGraph router)
   ▲                          │       │  ├─► hypothesis_query ─┐
   └──(REST /v2/send)─ signal_client  │  ├─► hypothesis_create │─► hypothesis_client
                                      │  └─► analysis ─────────┘     │ (HTTP)
                                      ▼                              ▼
                                  db.py (SQLite)            Hypothesis Log API
                                  對話記憶 + profile          (獨立 service :8001)
```

`signal-cli-rest-api` 行喺 Docker（json-rpc 模式），包住 signal-cli 做 REST + websocket API，Python 唔使掂 Java。FastAPI 啟動時把 websocket listener 當背景 task 跑。

訊息流程：listener 收到 Note to Self 訊息 → `bot.py` 判斷係 `/指令` 定一般訊息 → 一般訊息交 `graph.py` 嘅 LangGraph router，用 Claude 分類意圖（查假設 / 新增假設 / 分析 / 閒聊），route 去對應 handler。查詢同分析經 `hypothesis_client` call Hypothesis Log API；閒聊行 Claude 對話帶 SQLite 記憶；回覆經 `signal_client` 發返。

> **解耦設計**：CLAW BOT 同 Hypothesis Log 係兩個獨立 project，各有各 SQLite DB。CLAW BOT 透過 HTTP API 同 Hypothesis Log 溝通（唔直接掂佢個 db），所以兩者可以各自運行同升級。

> **定時早報**：`scheduler.py`（APScheduler）喺交易日 7am PT 觸發 → `morning_report.py` 由 `market.py`（yfinance 股價）+ `watchlist.py`（關注清單）+ Hypothesis Log API（待驗證假設）組成早報 → 經 Signal 主動發畀你。

---

## 技術棧

- **通訊**：signal-cli-rest-api（Docker, json-rpc 模式）
- **後端**：FastAPI + uvicorn
- **收訊息**：websockets（自動重連）
- **發訊息**：httpx → signal-cli REST
- **AI 核心**：Claude API（`claude-sonnet-4-6`）via anthropic SDK
- **意圖路由**：LangGraph（StateGraph + conditional edges）
- **記憶**：SQLite + SQLAlchemy 2.0（對話歷史 + user profile）
- **外部整合**：Hypothesis Log API（httpx，獨立 service :8001）
- **定時任務**：APScheduler（AsyncIOScheduler，每日早報 Mon-Fri 7am PT）
- **市場數據**：yfinance（股價，帶 error handling + 並發）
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
    ├── config.py             讀環境設定（Claude key / Hypothesis API base）
    ├── signal_client.py      發送文字 / 圖片 / 攞 link QR
    ├── listener.py           websocket 收訊息 + 自動重連 + 防迴圈
    ├── bot.py                訊息處理：/指令 + 一般訊息轉 LangGraph
    ├── graph.py              LangGraph router：意圖分類 + 分流
    ├── claude_client.py      Claude API + system prompt + 帶記憶
    ├── hypothesis_client.py  Hypothesis Log API client（HTTP）
    ├── hypothesis_create.py  新增假設流程（抽欄位 + 確認先寫）
    ├── market.py             yfinance 股價（error handling + 並發）
    ├── watchlist.py          關注清單（假設 ticker + /watch + /mute）
    ├── morning_report.py     早報生成（股價 + 待驗證假設）
    ├── scheduler.py          APScheduler 定時早報
    ├── db.py                 SQLite：對話歷史 + user profile
    └── main.py               FastAPI app + 啟動 listener + init DB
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

CLAW BOT 要連 Hypothesis Log，所以查/加假設嘅功能需要兩個 service 都開住。

```bash
# Terminal 1 — Hypothesis Log（行喺 8001）
cd ~/projects/hypothesis-log/backend
source .venv/bin/activate
uvicorn app.main:app --port 8001

# Terminal 2 — CLAW BOT
cd ~/projects/claw-bot && ./start.sh
```

`start.sh` 會起 signal 容器同 bot，並等容器 ready 先起 bot。停 bot 撳 `Ctrl+C`；停容器 `docker compose down`。

> 如果淨係想傾偈 / 用記憶功能，唔開 Hypothesis Log 都得；查/加假設嗰陣 bot 會提你「連唔到 Hypothesis Log」。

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
- `/watch <股票>` — 加落關注清單（例 `/watch MU`）
- `/unwatch <股票>` — 由手動關注清單移除
- `/watchlist` — 睇關注清單（手動 + 來自假設 + 靜音狀態）
- `/mute <股票>` — 早報唔出佢股價（假設驗證提醒照出）
- `/unmute <股票>` — 取消靜音
- `/report` — 即刻生成早報（測試用，唔使等 7am）
- 其他任何文字 — 交畀 LangGraph router 處理（查假設 / 新增假設 / 分析 / 閒聊）

**每日早報**：交易日（Mon-Fri）7:00am PT 自動 send，內容係關注清單股價（🟢升 🔴跌）+ 今日/逾期待驗證假設提醒。關注清單 = 手動 `/watch` + 有落假設嘅股票（自動），扣除 `/mute` 咗嘅（只影響股價顯示，唔影響驗證提醒）。

**自然語言操作 Hypothesis Log：**

- 查詢：「列出我嘅假設」「MU 嗰個假設點?」「近期有冇中?」
- 分析：「我嘅勝率幾多?」「邊個訊號表現最好?」「按信心度嘅命中率?」
- 新增：「MU 買入 145，睇升，信心 7 成，1 個月」→ bot 抽欄位、顯示、等你覆 `yes` 先寫入

> 新增假設備註：`confidence` 會由百分比/「幾成」自動換算做 1-5（7 成 → 4）。寫入前一定會問你確認，覆 `yes` 寫入、`no` 取消。

> CLAW BOT **淨係**回應你嘅 Note to Self，喺群組同收到其他人訊息時保持沉默。

---

## Troubleshooting（實戰踩過嘅坑）

**`docker: command not found`** — Docker Desktop 未開 WSL Integration。去 Settings → Resources → WSL Integration 開你個 distro。

**`failed to connect to docker API ... no such file or directory` / `docker.sock` 連唔到（重開機後常見）** — Docker Desktop 未開，或者 WSL Integration 甩咗。
1. 確認 Docker Desktop 開咗（右下角 whale icon，顯示 "Engine running"）。
2. 如果彈 "WSL integration with distro unexpectedly stopped" → 撳 **Restart the WSL integration**（唔好撳 Skip）。
3. 仲唔得 → Windows PowerShell 行 `wsl --shutdown`，等 10 秒，重開 terminal 再 `docker ps`。
4. 想開機自動起：Docker Desktop → Settings → General → 剔 "Start Docker Desktop when you sign in"。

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

**`git push` 卡住 / timeout，或 Claude API `APITimeoutError` / `httpcore.ConnectTimeout`，或 GNews 連唔到** — 好大機會係 **Cloudflare WARP**（或其他 VPN）干擾 WSL2 嘅 HTTPS 連線。WARP 會擋 `api.anthropic.com`、`github.com`、`gnews.io` 等 HTTPS。**閂咗 WARP（disconnect）再試**。呢個問題重開機後 WARP 自動啟動時特別容易撞到。
- 快速確認係咪網絡問題：`curl -I https://api.anthropic.com`（timeout = 網絡被擋；有回應包括 401/403 = 網絡通）。
- 想繼續用 WARP：設定 split tunnel / excluded apps，將 WSL 或上述 domain 排除。
- 提示：如果打 `ping`（無斜線）都出 Claude timeout，係因為佢當一般訊息去 route（要 call Claude 分類意圖）。打 `/ping`（有斜線）純本地回覆，可用嚟確認 bot 本體正常、問題淨係喺 Claude 網絡。

---

## 安全提示

- `.env` 同 `signal-cli-config/` 含帳號機密，已喺 `.gitignore`，**唔好 commit**。
- Commit 前一定 `git status` 確認呢兩個唔喺清單。
- Repo 設 **Private**。

---

## 下一步：Phase 4b

早報加 matplotlib 走勢圖：抽關注股票（或重點如 MU）嘅近期價格，畫成 PNG，經 Signal 圖片附件連同早報一齊發。之後 Phase 5 做事件觸發 + 股價／新聞 alert。