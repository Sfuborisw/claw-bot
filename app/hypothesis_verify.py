"""Verify-hypothesis flow (Signal).

Flexible input, strict confirm — mirrors hypothesis_create.py:
  1. parse   : Claude extracts which hypothesis (ticker and/or id) and an
               optional price from free Cantonese.
  2. resolve : find the matching pending hypothesis. If several match a
               ticker, list them and ask which (never guess).
  3. price   : use the user's price if given, else auto-fetch the current
               price via yfinance (market._fetch_one).
  4. confirm : show a preview (predicted vs actual, hit/miss) and wait for
               yes before writing.
  5. submit  : POST to the verify API; the backend computes hit/miss.

The pending draft is held per-sender in a module-level dict, same as the
create flow. Single-user bot, so a dict is enough.
"""
import asyncio
import json
import logging

import httpx

from .claude_client import client
from .config import settings
from .hypothesis_client import hypothesis_client
from . import market

logger = logging.getLogger("claw.hyp_verify")

# sender -> pending verify draft awaiting confirmation
_pending: dict[str, dict] = {}

_EXTRACT_SYSTEM = (
    "你係一個資料抽取器。用戶想驗證(verify)一個交易假設。"
    "由佢句說話抽出 JSON，淨係輸出 JSON，唔好有其他文字或 markdown。\n\n"
    "欄位：\n"
    '- ticker：股票代號（大階），例如 "MU"。如果用戶淨係講 id 就設 null。\n'
    "- hypothesis_id：如果用戶明確指定編號（例如「verify #3」「#3」「3 號」）"
    "就填個數字，否則 null。\n"
    "- price：如果用戶有講驗證價錢（例如「verify MU 168」「用 170」）就填數字，"
    "冇講就設 null（之後會自動攞現價）。\n"
    "- post_notes：用戶額外備註（冇就 null）。\n\n"
    '輸出格式：{"ticker":...,"hypothesis_id":...,"price":...,"post_notes":...}'
)


async def _extract(user_text: str) -> dict:
    resp = await client.messages.create(
        model=settings.claude_model,
        max_tokens=200,
        system=_EXTRACT_SYSTEM,
        messages=[{"role": "user", "content": user_text}],
    )
    raw = "".join(b.text for b in resp.content if b.type == "text").strip()
    raw = raw.replace("```json", "").replace("```", "").strip()
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        logger.warning("Verify extract non-JSON: %s", raw[:200])
        return {}


def _is_pending(h: dict) -> bool:
    return (h.get("status") or "").lower() in ("", "pending")


async def _find_candidates(draft: dict) -> list[dict]:
    """Return pending hypotheses matching the draft (by id or ticker)."""
    hyps = await hypothesis_client.list_hypotheses()
    pending = [h for h in hyps if _is_pending(h)]

    hid = draft.get("hypothesis_id")
    if hid is not None:
        return [h for h in pending if h.get("id") == hid]

    ticker = (draft.get("ticker") or "").strip().upper()
    if ticker:
        return [h for h in pending if (h.get("ticker") or "").upper() == ticker]

    return pending  # nothing specified — caller will list all


def _format_candidates(cands: list[dict]) -> str:
    lines = []
    for h in cands:
        lines.append(
            f"  #{h.get('id')} {h.get('ticker')} "
            f"{h.get('action')} @ {h.get('entry_price')} "
            f"→ {h.get('predicted_direction')} ({h.get('timeframe')})"
        )
    return "\n".join(lines)


async def _build_preview(h: dict, price: float) -> dict:
    """Compute a local preview of hit/miss (mirrors backend logic) so the
    user sees the outcome before confirming. Backend is still the source
    of truth on submit."""
    entry = float(h.get("entry_price") or 0)
    predicted = (h.get("predicted_direction") or "").lower()
    threshold = settings.sideways_threshold_pct
    pct = ((price - entry) / entry * 100) if entry else 0.0

    if abs(pct) <= threshold:
        actual = "sideways"
    elif pct > 0:
        actual = "up"
    else:
        actual = "down"

    hit = actual == predicted
    return {
        "id": h.get("id"),
        "ticker": h.get("ticker"),
        "entry_price": entry,
        "verification_price": price,
        "predicted": predicted,
        "actual": actual,
        "pct": round(pct, 2),
        "hit": hit,
    }


def _format_preview(p: dict, notes: str | None) -> str:
    mark = "✅ 命中" if p["hit"] else "❌ 未中"
    sign = "+" if p["pct"] > 0 else ""
    return (
        f"📋 驗證預覽：\n"
        f"  #{p['id']} {p['ticker']}\n"
        f"  入場價: {p['entry_price']} → 驗證價: {p['verification_price']}\n"
        f"  預測: {p['predicted']} / 實際: {p['actual']} "
        f"({sign}{p['pct']}%)\n"
        f"  結果: {mark}\n"
        + (f"  備註: {notes}\n" if notes else "")
        + "\n確認驗證？覆 yes 寫入，no 取消。"
    )


async def _resolve_price(draft: dict, h: dict) -> tuple[float | None, str | None]:
    """Return (price, error). Use user's price if given, else auto-fetch."""
    if draft.get("price") is not None:
        try:
            return float(draft["price"]), None
        except (TypeError, ValueError):
            return None, "價錢格式唔啱。"

    ticker = h.get("ticker")
    quote = await asyncio.to_thread(market._fetch_one, ticker)
    if not quote:
        return None, (
            f"攞唔到 {ticker} 現價（Yahoo 可能暫時 rate-limit）。"
            f"你可以手動畀價，例如「verify #{h.get('id')} 168」。"
        )
    return quote["price"], None


async def start_verify(sender: str, user_text: str) -> str:
    """Step 1-4: parse, resolve, price, preview."""
    draft = await _extract(user_text)
    if not draft:
        return "⚠️ 我解析唔到你想驗證邊個假設。試下：「verify MU」或者「verify #3 168」。"

    try:
        cands = await _find_candidates(draft)
    except Exception:  # noqa: BLE001
        return "⚠️ 連唔到 Hypothesis Log（係咪未開？跑緊 8001 嗎？）"

    if not cands:
        who = draft.get("ticker") or (
            f"#{draft.get('hypothesis_id')}" if draft.get("hypothesis_id") else "呢個"
        )
        return f"揾唔到 {who} 嘅待驗證假設。打「列出我嘅假設」睇下有咩 pending。"

    if len(cands) > 1:
        _pending[sender] = {"draft": draft, "await_pick": True}
        return (
            f"有 {len(cands)} 個待驗證假設，覆「verify #<編號>」指定邊個：\n"
            + _format_candidates(cands)
        )

    # exactly one candidate
    h = cands[0]
    price, err = await _resolve_price(draft, h)
    if err:
        return err

    preview = await _build_preview(h, price)
    _pending[sender] = {
        "hypothesis_id": h["id"],
        "price": price,
        "post_notes": draft.get("post_notes"),
        "await_pick": False,
    }
    return _format_preview(preview, draft.get("post_notes"))


def has_pending(sender: str) -> bool:
    return sender in _pending


async def handle_confirmation(sender: str, user_text: str) -> str | None:
    """Handle yes/no, or a pick when multiple candidates were shown."""
    if sender not in _pending:
        return None

    state = _pending[sender]

    # If we're waiting for the user to pick among several, treat this
    # message as a new verify targeting the chosen id.
    if state.get("await_pick"):
        _pending.pop(sender, None)
        return await start_verify(sender, user_text)

    answer = user_text.strip().lower()
    yes = answer in ("yes", "y", "係", "好", "確認", "ok", "得", "ye")
    no = answer in ("no", "n", "唔好", "取消", "cancel", "算")

    if no:
        _pending.pop(sender, None)
        return "已取消，冇寫入 🗑️"

    if not yes:
        return "覆 yes 寫入，no 取消。"

    # yes -> submit
    draft = _pending.pop(sender)
    payload = {"verification_price": draft["price"]}
    if draft.get("post_notes"):
        payload["post_notes"] = draft["post_notes"]

    try:
        result = await hypothesis_client.verify_hypothesis(
            draft["hypothesis_id"], payload
        )
    except httpx.HTTPStatusError as exc:
        detail = ""
        try:
            detail = exc.response.json().get("detail", "")
        except Exception:  # noqa: BLE001
            detail = exc.response.text[:200]
        return f"⚠️ 驗證失敗（{exc.response.status_code}）：{detail}"
    except httpx.HTTPError as exc:
        return f"⚠️ 連唔到 Hypothesis Log：{exc}"

    hit = result.get("is_hit")
    mark = "✅ 命中" if hit in (1, True) else "❌ 未中"
    pct = result.get("price_change_pct")
    sign = "+" if (pct or 0) > 0 else ""
    return (
        f"✅ 已驗證 #{result.get('id')} {result.get('ticker')}：{mark} "
        f"({sign}{pct}%)"
    )
