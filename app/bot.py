"""Bot logic. Phase 1 = echo. Later phases swap this for the orchestrator."""
import logging

from .signal_client import signal_client

logger = logging.getLogger("claw.bot")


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
        await signal_client.send_text(sender, "pong 🦞 CLAW BOT 在線")
        return

    if lowered == "help":
        await signal_client.send_text(
            sender,
            "CLAW BOT (Phase 1)\n"
            "  ping  — 測試在線\n"
            "  help  — 顯示呢個選單\n"
            "  其他  — 我會 echo 返你",
        )
        return

    # Default: echo
    await signal_client.send_text(sender, f"你講: {text}")
