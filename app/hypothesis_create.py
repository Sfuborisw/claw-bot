"""Create-hypothesis flow (Phase 3 write).

Three steps, because writing needs a human confirm:
  1. extract  : Claude turns free Cantonese into the strict Create schema.
  2. confirm  : we show the parsed fields and wait for the user to say yes.
  3. submit   : POST to Hypothesis Log; report success or validation error.

The pending draft is held in a tiny module-level store keyed by sender,
so the next message ("yes") can pick it up. Single-user bot, so a dict
is enough; no DB needed for this transient state.
"""
import json
import logging

import httpx

from .claude_client import client
from .config import settings
from .hypothesis_client import hypothesis_client

logger = logging.getLogger("claw.hyp_create")

# sender -> parsed draft awaiting confirmation
_pending: dict[str, dict] = {}

ACTIONS = ["observe", "buy", "sell", "hold"]
DIRECTIONS = ["up", "down", "sideways"]
TIMEFRAMES = ["1D", "3D", "1W", "2W", "1M", "3M"]
REQUIRED = [
    "ticker",
    "action",
    "entry_price",
    "predicted_direction",
    "confidence",
    "timeframe",
]

_EXTRACT_SYSTEM = (
    "你係一個資料抽取器，將用戶嘅交易假設（廣東話自然語言）轉成 JSON。"
    "淨係輸出 JSON，唔好有任何其他文字或 markdown。\n\n"
    "欄位同規則：\n"
    '- ticker：股票代號（大階），例 "MU"\n'
    f"- action：必須係 {ACTIONS} 其中一個（觀察=observe，買入=buy，沽=sell，持有=hold）\n"
    "- entry_price：數字，入場/現價，必須 > 0\n"
    f"- predicted_direction：必須係 {DIRECTIONS}（升=up，跌=down，橫行=sideways）\n"
    "- confidence：1 到 5 嘅整數。注意：如果用戶講百分比或者『幾成』，"
    "要換算做 1-5（例：5成/50%→3，7成/70%→4，9成→5，2成→1）。"
    "如果用戶直接講 1-5 就照用。\n"
    f"- timeframe：必須係 {TIMEFRAMES} 其中一個（揀最接近嘅）\n"
    "- reasoning：用戶提到嘅理由（冇就 null）\n\n"
    "如果某個必填欄位用戶冇提供又估唔到，將個值設做 null。"
    '輸出格式：{"ticker":...,"action":...,"entry_price":...,'
    '"predicted_direction":...,"confidence":...,"timeframe":...,"reasoning":...}'
)


async def extract_draft(user_text: str) -> dict:
    """Use Claude to parse free text into the Create schema shape."""
    resp = await client.messages.create(
        model=settings.claude_model,
        max_tokens=400,
        system=_EXTRACT_SYSTEM,
        messages=[{"role": "user", "content": user_text}],
    )
    raw = "".join(b.text for b in resp.content if b.type == "text").strip()
    # Strip accidental code fences.
    raw = raw.replace("```json", "").replace("```", "").strip()
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        logger.warning("Extract returned non-JSON: %s", raw[:200])
        return {}


def _missing_fields(draft: dict) -> list[str]:
    return [f for f in REQUIRED if draft.get(f) in (None, "")]


def _format_draft(draft: dict) -> str:
    return (
        f"📝 我抽到嘅假設：\n"
        f"  股票: {draft.get('ticker')}\n"
        f"  動作: {draft.get('action')}\n"
        f"  入場價: {draft.get('entry_price')}\n"
        f"  預測: {draft.get('predicted_direction')}\n"
        f"  信心: {draft.get('confidence')}/5\n"
        f"  時框: {draft.get('timeframe')}\n"
        f"  理由: {draft.get('reasoning') or '（無）'}\n\n"
        f"確認加入？覆 yes 寫入，no 取消。"
    )


async def start_create(sender: str, user_text: str) -> str:
    """Step 1+2: parse, then either ask for missing info or confirm."""
    draft = await extract_draft(user_text)
    if not draft:
        return "⚠️ 我解析唔到個假設，試下講清楚啲？例：「MU 買入 145，睇升，信心 4，時框 1M」"

    missing = _missing_fields(draft)
    if missing:
        names = {
            "ticker": "股票代號",
            "action": "動作(observe/buy/sell/hold)",
            "entry_price": "入場價",
            "predicted_direction": "預測方向(up/down/sideways)",
            "confidence": "信心(1-5)",
            "timeframe": "時框(1D/3D/1W/2W/1M/3M)",
        }
        miss_str = "、".join(names[m] for m in missing)
        # Still stash what we have so a follow-up can complete it.
        _pending[sender] = draft
        return f"仲差啲資料：{miss_str}。\n補充返畀我，或者重新講一次完整啲。"

    _pending[sender] = draft
    return _format_draft(draft)


def has_pending(sender: str) -> bool:
    return sender in _pending


async def handle_confirmation(sender: str, user_text: str) -> str | None:
    """Step 3: if there's a pending draft, interpret yes/no and act.

    Returns a reply string if this message was a confirmation response,
    or None if there's no pending draft (so normal routing continues)."""
    if sender not in _pending:
        return None

    answer = user_text.strip().lower()
    yes = answer in ("yes", "y", "係", "好", "確認", "ok", "得", "ye")
    no = answer in ("no", "n", "唔好", "取消", "cancel", "算")

    if no:
        _pending.pop(sender, None)
        return "已取消，冇寫入 🗑️"

    if not yes:
        # Not a clear yes/no — maybe they're adding missing info.
        draft = _pending[sender]
        merged_text = json.dumps(draft, ensure_ascii=False) + "\n補充：" + user_text
        new_draft = await extract_draft(merged_text)
        if new_draft:
            _pending[sender] = new_draft
            if not _missing_fields(new_draft):
                return _format_draft(new_draft)
        return "覆 yes 寫入，no 取消，或者補充缺嘅資料。"

    # yes -> submit
    draft = _pending.pop(sender)
    payload = {k: draft[k] for k in REQUIRED}
    if draft.get("reasoning"):
        payload["reasoning"] = draft["reasoning"]

    try:
        created = await hypothesis_client.create_hypothesis(payload)
    except httpx.HTTPStatusError as exc:
        detail = ""
        try:
            detail = exc.response.json().get("detail", "")
        except Exception:  # noqa: BLE001
            detail = exc.response.text[:200]
        return f"⚠️ 寫入失敗（{exc.response.status_code}）：{detail}"
    except httpx.HTTPError as exc:
        return f"⚠️ 連唔到 Hypothesis Log：{exc}"

    hid = created.get("id", "?")
    return f"✅ 已加入假設 #{hid}：{payload['ticker']} {payload['action']} @ {payload['entry_price']}"
