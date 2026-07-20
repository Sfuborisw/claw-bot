# CLAW BOT 🦞

An autonomous, self-hosted AI agent that runs over **Signal** — proactively delivering market intelligence and managing trading hypotheses through natural conversation.

CLAW BOT goes beyond a passive chatbot: a **LangGraph** state machine classifies each incoming message and routes it to a specialized handler, while scheduled jobs push daily market briefings and semiconductor/AI news digests without being asked. It runs entirely on your own machine and talks to a decoupled data service ([Hypothesis Log](https://github.com/Sfuborisw/hypothesis-log)) over HTTP.

> Built with a Cantonese-first conversational interface, targeting Cantonese-speaking retail investors — demonstrating localized LLM product design. Responds in English on demand.

---

## Features

- **Agentic intent routing** — a LangGraph router uses Claude to classify each message and dispatch it to the right handler: hypothesis query, natural-language trade logging, statistical analysis, or memory-aware chat.
- **Natural-language trade logging & verification** — describe a trade idea in plain language and the agent extracts structured fields (ticker, direction, confidence, timeframe), confirms, then writes it. Verify a hypothesis the same way — the agent auto-fetches the current price (or accepts a manual one), previews the hit/miss outcome, and confirms before writing. A complete create → query → verify loop over Signal.
- **Proactive scheduled delivery** — APScheduler drives a daily pre-market briefing (watchlist quotes + hypotheses due for verification) and semiconductor/AI news digests, summarized by Claude.
- **Persistent memory** — conversation history and user preferences are stored in SQLite for cross-session personalization.
- **Multi-service integration** — orchestrates the Claude API (reasoning), the Hypothesis Log API (trading data), GNews (news), and yfinance (market quotes).
- **Resilient by design** — a self-reconnecting websocket listener and a startup script that waits for the Signal account to load before serving.

---

## Architecture

```
                                          ┌─► chat ──► Claude API (memory-aware)
                                          │
Signal ─(ws)─► listener ─► bot ─► LangGraph router
   ▲                        │      ├─► hypothesis query ─┐
   └──(REST send)─ signal   │      ├─► log trade         │
                            │      ├─► verify            │─► Hypothesis Log API
                            │      └─► analysis ─────────┘     (decoupled, HTTP)
                            ▼
                        SQLite (conversation memory + profile)

Scheduled jobs (APScheduler): daily briefing · news digests
External services: Claude API · GNews · yfinance
```

**Design principle:** CLAW BOT and Hypothesis Log are two decoupled services. Hypothesis Log owns the data model and verification logic; CLAW BOT is the conversational and proactive layer. They communicate strictly over HTTP — a clean, API-first separation of concerns.

---

## Tech Stack

- **AI core:** Claude API (`claude-sonnet-4-6`) via the Anthropic SDK
- **Orchestration:** LangGraph (StateGraph + conditional routing)
- **Backend:** FastAPI + Uvicorn
- **Messaging:** signal-cli-rest-api (Docker, json-rpc mode) + a self-reconnecting websocket listener
- **Scheduling:** APScheduler
- **Memory:** SQLite + SQLAlchemy 2.0
- **Data sources:** Hypothesis Log API, GNews, yfinance
- **Environment:** WSL2 / Ubuntu, Python 3.11+, Docker

---

## How It Works

1. A message arrives over Signal (via a self-hosted signal-cli bridge in Docker).
2. The bot handles slash-commands locally; everything else goes to the LangGraph router.
3. The router uses Claude to classify intent, then dispatches to the matching handler.
4. Data handlers call the Hypothesis Log API; chat runs Claude with stored memory.
5. Independently, scheduled jobs push briefings and news digests on a fixed timetable.

---

## Commands

| Command | Description |
|---|---|
| `/help` | Show the command menu |
| `/guide` | Detailed guide for using Hypothesis Log |
| `/ping` | Liveness check |
| `/remember <fact>` | Store a fact about the user |
| `/watch <ticker>` | Add a ticker to the watchlist |
| `/mute <ticker>` | Hide a ticker's quote from the briefing |
| `/report` | Generate the market briefing on demand |
| `/news` | Check for semiconductor/AI news now |

Natural-language examples:
- Query: *"list my hypotheses"*, *"what's my hit rate?"*
- Log: *"MU buy at 145, bullish, confidence 4, 1 month"*
- Verify: *"verify MU"* (auto-fetches current price) or *"verify MU 168"* (manual price)

---

## Setup

> Requires WSL2/Ubuntu, Docker, Python 3.11+, and a Signal account. Full step-by-step setup (including device linking and troubleshooting) is in the repository.

```bash
# 1. Configure environment
cp .env.example .env      # set SIGNAL_NUMBER, ANTHROPIC_API_KEY, etc.

# 2. Start the Signal bridge (Docker)
docker compose up -d

# 3. Install dependencies and run
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
./start.sh                # waits for the Signal account to load, then starts
```

Link the Signal account once by visiting `http://localhost:8000/link` and scanning the QR code from **Signal → Settings → Linked Devices**.

---

## Project Status

Built in five phases: Signal messaging foundation → Claude conversation + memory → Hypothesis Log integration → scheduled market briefings → news alerts. The Hypothesis Log integration now supports a full loop over Signal — query, log, and verify hypotheses in natural language. Actively maintained.

Future Feature: General AI Assistant + Social Network Account Track/Analysis

---

## Related

- **[Hypothesis Log](https://github.com/Sfuborisw/hypothesis-log)** — the decoupled trading-journal service CLAW BOT integrates with ([live demo](https://hypothesis-log.vercel.app)).
- **[Portfolio](https://boris-wong.vercel.app)** — more projects.