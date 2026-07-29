"""Morning report generator (Phase 4a, text-only).

Sections:
  1. Watchlist quotes (price + % change)
  2. Hypotheses due for verification (target_verification_date <= today)

Sent via Signal to the owner. Phase 4b will add a matplotlib chart.
"""
import datetime as dt
import logging

from . import db, market, watchlist
from .hypothesis_client import hypothesis_client

logger = logging.getLogger("claw.report")


async def _one_group_lines(tickers: list[str]) -> str | None:
    """Fetch and format quotes for one group. None if the group is empty."""
    if not tickers:
        return None
    quotes = await market.get_quotes(tickers)
    if not quotes:
        return "（攞唔到報價，Yahoo 可能暫時 rate-limit）"
    lines = "\n".join(market.format_quote(q) for q in quotes)
    missing = set(tickers) - {q["ticker"] for q in quotes}
    if missing:
        lines += f"\n（攞唔到：{', '.join(sorted(missing))}）"
    return lines


async def _quotes_section() -> str:
    groups = await watchlist.get_grouped_watchlist(apply_mute=True)
    if not any(groups.values()):
        return "📈 關注清單：（空）\n用 /watch MU 加股票，或者落個假設。"

    titles = {
        "manual": "📈 手動關注",
        "both": "📈 又關注又落注",
        "hypothesis": "📈 來自假設",
    }
    sections = []
    for key in ("manual", "both", "hypothesis"):
        block = await _one_group_lines(groups[key])
        if block is None:
            continue  # empty group — skip the header entirely
        sections.append(f"{titles[key]}：\n{block}")
    return "\n\n".join(sections)


async def _due_hypotheses_section() -> str:
    try:
        hyps = await hypothesis_client.list_hypotheses()
    except Exception:  # noqa: BLE001
        return "⏳ 待驗證假設：連唔到 Hypothesis Log。"

    today = dt.date.today()
    due = []
    for h in hyps:
        status = (h.get("status") or "").lower()
        if status not in ("", "pending"):
            continue  # already verified/closed
        tvd = h.get("target_verification_date")
        if not tvd:
            continue
        try:
            due_date = dt.date.fromisoformat(str(tvd)[:10])
        except ValueError:
            continue
        if due_date <= today:
            due.append((due_date, h))

    if not due:
        return "⏳ 待驗證假設：今日冇到期嘅。"

    due.sort(key=lambda x: x[0])
    lines = []
    for due_date, h in due:
        overdue = "（逾期）" if due_date < today else "（今日）"
        lines.append(
            f"  • #{h.get('id')} {h.get('ticker')} "
            f"{h.get('predicted_direction')} @ {h.get('entry_price')} "
            f"{overdue}"
        )
    return "⏳ 待驗證假設（記得去 verify）：\n" + "\n".join(lines)


def _reminders_section() -> str | None:
    """All saved reminders. None if the inbox is empty (skip the
    section entirely, matching the quotes-section skip pattern)."""
    rows = db.list_reminders()
    if not rows:
        return None
    lines = "\n".join(f"  #{r['id']} · {r['content']}" for r in rows)
    return f"💡 Idea Inbox（{len(rows)} 個）：\n{lines}"


async def build_report() -> str:
    """Assemble the full morning report text."""
    today_str = dt.date.today().strftime("%Y-%m-%d (%a)")
    quotes = await _quotes_section()
    due = await _due_hypotheses_section()
    body_sections = [quotes, due]
    rems = _reminders_section()
    if rems is not None:
        body_sections.append(rems)
    body = "\n\n".join(body_sections)
    return (
        f"🦞 CLAW BOT 早報 · {today_str}\n"
        f"{'─' * 20}\n"
        f"{body}\n\n"
        f"祝今日順利 📊"
    )
