"""LangGraph orchestrator. Routes an incoming message to the right handler.

Intents (Phase 3, read-only):
  - hypothesis_query : 查詢交易假設（列出 / 某 ticker / 近期 / 命中與否）
  - analysis         : 統計分析（勝率、按訊號/信心度、相關性）
  - chat             : 一般對話（交返畀 Phase 2 嘅 Claude 對話）

The router uses Claude to classify intent (cheap, robust to phrasing),
then a conditional edge dispatches to the matching node. Each data node
fetches from the Hypothesis Log API and asks Claude to summarise in
natural Cantonese.
"""
import json
import logging
from typing import TypedDict

from langgraph.graph import StateGraph, START, END

from .claude_client import client, generate_reply
from .config import settings
from .hypothesis_client import hypothesis_client
from . import hypothesis_create
from . import hypothesis_verify
from . import reminders

logger = logging.getLogger("claw.graph")


class BotState(TypedDict):
    user_text: str
    sender: str
    intent: str
    reply: str


# --- Router: classify intent ---
async def route_intent(state: BotState) -> BotState:
    user_text = state["user_text"]
    try:
        resp = await client.messages.create(
            model=settings.claude_model,
            max_tokens=20,
            system=(
                "你係一個 intent classifier。將用戶訊息分類做以下其中一個，"
                "淨係回覆個 label，唔好有其他字：\n"
                "- hypothesis_create：用戶想新增/記低一個交易假設"
                "（通常會提到股票 + 買賣/睇升跌 + 價錢或信心）\n"
                "- hypothesis_verify：用戶想驗證(verify)一個假設嘅結果"
                "（通常會講 verify / 驗證 / 睇下中咗未 / 對咗價）\n"
                "- hypothesis_query：查詢/睇現有交易假設、某股票嘅假設、"
                "近期假設、假設有冇命中\n"
                "- reminder_create：用戶想記低一個想法或連結做提醒"
                "（例如成句淨係得一條 URL、或者「記住睇呢個」"
                "「呢個 idea 唔錯，記低佢」呢類語氣）。"
                "如果佢係想討論條 link 嘅內容、問問題、或者叫你分析，"
                "唔好分做呢類。\n"
            ),
            messages=[{"role": "user", "content": user_text}],
        )
        label = "".join(
            b.text for b in resp.content if b.type == "text"
        ).strip().lower()
    except Exception:  # noqa: BLE001
        logger.exception("Intent routing failed, fallback to chat")
        label = "chat"

    # NB: check "reminder" BEFORE "create" — the label
    # "reminder_create" contains both substrings.
    if "reminder" in label:
        intent = "reminder_create"
    elif "verify" in label:
        intent = "hypothesis_verify"
    elif "create" in label:
        intent = "hypothesis_create"
    elif "hypothesis" in label:
        intent = "hypothesis_query"
    elif "analysis" in label:
        intent = "analysis"
    else:
        intent = "chat"

    logger.info("Intent for %r -> %s", user_text[:40], intent)
    return {**state, "intent": intent}


def _pick_next(state: BotState) -> str:
    return state["intent"]


async def _summarise(user_text: str, data_label: str, data: object) -> str:
    """Ask Claude to answer the user's question using fetched JSON data."""
    data_json = json.dumps(data, ensure_ascii=False, default=str)
    # Guard against huge payloads blowing the context.
    if len(data_json) > 12000:
        data_json = data_json[:12000] + " …(截斷)"
    resp = await client.messages.create(
        model=settings.claude_model,
        max_tokens=1024,
        system=(
            "你係 CLAW BOT 🦞，用廣東話、直接、concise 咁回答主人關於佢交易假設嘅問題。"
            "下面係由 Hypothesis Log 攞返嚟嘅真實數據（JSON）。"
            "根據數據回答，唔好作假。如果數據係空，照直講冇記錄。"
            "適當用 emoji 但唔好太多。命中用 ✅、未中用 ❌、待驗證用 ⏳。"
        ),
        messages=[
            {
                "role": "user",
                "content": (
                    f"我問：{user_text}\n\n"
                    f"[{data_label} 數據]\n{data_json}"
                ),
            }
        ],
    )
    return "".join(b.text for b in resp.content if b.type == "text").strip()


# --- Node: hypothesis query ---
async def handle_hypothesis(state: BotState) -> BotState:
    try:
        data = await hypothesis_client.list_hypotheses()
    except Exception:  # noqa: BLE001
        return {
            **state,
            "reply": "⚠️ 連唔到 Hypothesis Log（係咪未開？跑緊 8001 嗎？）",
        }
    reply = await _summarise(state["user_text"], "假設列表", data)
    return {**state, "reply": reply}


# --- Node: analysis ---
async def handle_analysis(state: BotState) -> BotState:
    try:
        overall = await hypothesis_client.analysis_overall()
        by_signal = await hypothesis_client.analysis_by_signal()
        by_conf = await hypothesis_client.analysis_by_confidence()
        data = {
            "overall": overall,
            "by_signal": by_signal,
            "by_confidence": by_conf,
        }
    except Exception:  # noqa: BLE001
        return {
            **state,
            "reply": "⚠️ 連唔到 Hypothesis Log 分析 API（係咪未開？）",
        }
    reply = await _summarise(state["user_text"], "分析統計", data)
    return {**state, "reply": reply}


# --- Node: general chat (Phase 2 path) ---
async def handle_chat(state: BotState) -> BotState:
    reply = await generate_reply(state["user_text"])
    return {**state, "reply": reply}


# --- Node: create hypothesis (starts the confirm flow) ---
async def handle_create(state: BotState) -> BotState:
    reply = await hypothesis_create.start_create(
        state["sender"], state["user_text"]
    )
    return {**state, "reply": reply}

# --- Node: reminder (asks for confirmation, never writes directly) ---
async def handle_reminder(state: BotState) -> BotState:
    reply = reminders.start_confirm(state["sender"], state["user_text"])
    return {**state, "reply": reply}


# --- Node: verify hypothesis (starts the confirm flow) ---
async def handle_verify(state: BotState) -> BotState:
    reply = await hypothesis_verify.start_verify(
        state["sender"], state["user_text"]
    )
    return {**state, "reply": reply}

def _build_graph():
    g = StateGraph(BotState)
    g.add_node("route", route_intent)
    g.add_node("hypothesis_query", handle_hypothesis)
    g.add_node("hypothesis_create", handle_create)
    g.add_node("hypothesis_verify", handle_verify)
    g.add_node("reminder_create", handle_reminder)
    g.add_node("analysis", handle_analysis)
    g.add_node("chat", handle_chat)

    g.add_edge(START, "route")
    g.add_conditional_edges(
        "route",
        _pick_next,
        {
            "hypothesis_query": "hypothesis_query",
            "hypothesis_create": "hypothesis_create",
            "hypothesis_verify": "hypothesis_verify",
            "reminder_create": "reminder_create",
            "analysis": "analysis",
            "chat": "chat",
        },
    )
    g.add_edge("hypothesis_query", END)
    g.add_edge("hypothesis_create", END)
    g.add_edge("hypothesis_verify", END)
    g.add_edge("reminder_create", END)
    g.add_edge("analysis", END)
    g.add_edge("chat", END)
    return g.compile()


graph = _build_graph()


async def run_graph(user_text: str, sender: str) -> str:
    # If a hypothesis draft is awaiting confirmation, this message is the
    # answer (yes / no /補充) — handle it directly, skip intent routing.
    if hypothesis_verify.has_pending(sender):
        confirm_reply = await hypothesis_verify.handle_confirmation(
            sender, user_text
        )
        if confirm_reply is not None:
            return confirm_reply

    if hypothesis_create.has_pending(sender):
        confirm_reply = await hypothesis_create.handle_confirmation(
            sender, user_text
        )
        if confirm_reply is not None:
            return confirm_reply

    # Reminder confirm: sync (no API call). If the answer is neither
    # yes nor no, handle_confirmation drops the pending draft and
    # returns None, and this message routes normally below.
    if reminders.has_pending(sender):
        confirm_reply = reminders.handle_confirmation(sender, user_text)
        if confirm_reply is not None:
            return confirm_reply

    result = await graph.ainvoke(
        {
            "user_text": user_text,
            "sender": sender,
            "intent": "",
            "reply": "",
        }
    )
    return result["reply"]
