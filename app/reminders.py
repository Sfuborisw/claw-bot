"""Reminder / idea inbox.

Two ways in:
  1. Explicit commands (/remindme, /reminders, /remindme del N) — handled
     in bot.py, write/read immediately, no confirmation needed.
  2. Smart detection via the LangGraph router (reminder_create intent) —
     when a message looks like a bare link or a "remember this" note,
     show the content and wait for yes before writing. Mirrors the
     hypothesis_verify pending-confirmation pattern.

The pending draft is held per-sender in a module-level dict, same as the
create/verify flows. Single-user bot, so in-memory is enough (a pending
question is lost on restart — acceptable).

One deliberate difference from hypothesis_verify: if the answer is
neither yes nor no, we DROP the pending draft and return None so the
router handles the message normally. The bot asked the question, not the
user — nagging "覆 yes/no" would block normal chat.
"""
import logging

from . import db

logger = logging.getLogger("claw.reminders")

# sender -> reminder content awaiting confirmation
_pending: dict[str, str] = {}

_YES = ("yes", "y", "係", "好", "確認", "ok", "得", "ye")
_NO = ("no", "n", "唔好", "唔使", "取消", "cancel", "算")


# --- Explicit command paths (no confirmation) ---

def add(content: str) -> str:
    content = content.strip()
    rid = db.add_reminder(content)
    return f"📌 記低咗 #{rid}：{content}"


def list_text() -> str:
    rows = db.list_reminders()
    if not rows:
        return "📭 暫時冇 reminder。用 /remindme <想法或連結> 加一個。"
    lines = "\n".join(f"  #{r['id']} · {r['content']}" for r in rows)
    return (
        f"💡 Reminder / Idea Inbox（{len(rows)} 個）：\n{lines}\n\n"
        "刪除用 /remindme del <編號>"
    )


def delete(arg: str) -> str:
    arg = arg.strip().lstrip("#")
    if not arg.isdigit():
        return "用法：/remindme del <編號>（編號打 /reminders 睇）"
    rid = int(arg)
    if db.delete_reminder(rid):
        return f"🗑️ 已刪除 reminder #{rid}"
    return f"⚠️ 搵唔到 #{rid}（打 /reminders 睇下有邊啲）"


# --- Smart-detection confirm flow (router path) ---

def start_confirm(sender: str, user_text: str) -> str:
    """Router detected a save-worthy message. Ask before writing."""
    _pending[sender] = user_text.strip()
    return (
        "💡 想幫你記低呢個做 reminder 嗎？\n"
        f"「{user_text.strip()}」\n"
        "覆 yes 存起，no 就當你淨係想傾下。"
    )


def has_pending(sender: str) -> bool:
    return sender in _pending


def handle_confirmation(sender: str, user_text: str) -> str | None:
    """Handle yes/no. Anything else: drop the pending draft and return
    None so run_graph falls through to normal intent routing."""
    if sender not in _pending:
        return None

    answer = user_text.strip().lower()

    if answer in _NO:
        _pending.pop(sender, None)
        return "好，唔存 👌"

    if answer in _YES:
        content = _pending.pop(sender)
        return add(content)

    # Not an answer — user moved on. Forget the question, route normally.
    _pending.pop(sender, None)
    return None
