"""Bot logic. Phase 2: Claude-powered conversation with memory.

Special commands (start with '/') are handled locally; everything else
goes to Claude with stored conversation context.
"""
import logging

from . import db
from .graph import run_graph
from .signal_client import signal_client

logger = logging.getLogger("claw.bot")

# Invisible marker prefixed to every bot reply, so the listener can
# recognise and skip the bot's own Note-to-Self echoes (see listener.py).
BOT_MARKER = "\u2063"

HELP_TEXT = (
    "CLAW BOT 🦞 (Phase 3)\n"
    "識傾偈、記住對話，仲識查你嘅交易假設。\n\n"
    "指令：\n"
    "  /help    — 顯示呢個選單\n"
    "  /ping    — 測試在線\n"
    "  /forget  — 清走對話記憶（重新開始）\n"
    "  /remember <事情> — 叫我記住一件關於你嘅事\n\n"
    "你可以問我：\n"
    "  「列出我嘅假設」「MU 嗰個假設點?」「近期有冇中?」\n"
    "  「我嘅勝率幾多?」「邊個訊號表現最好?」\n\n"
    "新增假設（會問你確認）：\n"
    "  「MU 買入 145，睇升，信心 4，時框 1M」\n\n"
    "或者隨便傾偈，我會用 Claude 答你。"
)


async def _reply(recipient: str, text: str) -> None:
    await signal_client.send_text(recipient, f"{BOT_MARKER}{text}")


async def _handle_command(sender: str, text: str) -> bool:
    """Handle a /command. Returns True if it was a command (and handled)."""
    parts = text.split(maxsplit=1)
    cmd = parts[0].lower()
    arg = parts[1].strip() if len(parts) > 1 else ""

    if cmd == "/ping":
        await _reply(sender, "pong 🦞 CLAW BOT 在線")
        return True

    if cmd == "/help":
        await _reply(sender, HELP_TEXT)
        return True

    if cmd == "/forget":
        removed = db.clear_messages()
        await _reply(sender, f"已清走 {removed} 條對話記憶，重新開始 🧹")
        return True

    if cmd == "/remember":
        if not arg:
            await _reply(sender, "用法：/remember <要記住嘅事>")
            return True
        existing = db.get_profile()
        idx = sum(1 for k in existing if k.startswith("fact_")) + 1
        db.set_profile(f"fact_{idx}", arg)
        await _reply(sender, f"記住咗 ✅：{arg}")
        return True

    return False


async def handle_message(sender: str, text: str) -> None:
    """Process one incoming message and reply."""
    text = text.strip()
    logger.info("Message from %s: %r", sender, text)

    if not text:
        return

    if text.startswith("/"):
        handled = await _handle_command(sender, text)
        if handled:
            return

    # Everything else -> LangGraph router (hypothesis / analysis / chat).
    reply = await run_graph(text, sender)
    await _reply(sender, reply)
