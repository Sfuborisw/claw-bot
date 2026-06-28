"""Bot logic. Phase 1 = echo. Later phases swap this for the orchestrator."""

import logging

from .signal_client import signal_client

logger = logging.getLogger("claw.bot")

# Invisible marker prefixed to every bot reply. Because Note to Self
# mirrors our own outgoing messages back to the listener, we use this
# to recognise and skip the bot's own messages (see listener.py).
BOT_MARKER = "\u2063"


async def _reply(recipient: str, text: str) -> None:
    await signal_client.send_text(recipient, f"{BOT_MARKER}{text}")


async def handle_message(sender: str, text: str) -> None:
    """Process one incoming message and reply.

    Phase 1: echo back, plus a couple of demo commands so you can
    confirm both text and image sending work end-to-end.
    """
    text = text.strip()
    logger.info("Message from %s: %r", sender, text)

    if not text:
        return

    lowered = text.lower()

    if lowered == "ping":
        await _reply(sender, "pong 🦞 CLAW BOT 在線")
        return

    if lowered == "help":
        await _reply(
            sender,
            "CLAW BOT (Phase 1)\n"
            "  ping  — 測試在線\n"
            "  help  — 顯示呢個選單\n"
            "  其他  — 我會 echo 返你",
        )
        return

    # Default: echo
    await _reply(sender, f"你講: {text}")
