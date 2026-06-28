"""Listens for incoming Signal messages over the json-rpc websocket."""
import asyncio
import json
import logging

import websockets

from .bot import handle_message
from .config import settings

logger = logging.getLogger("claw.listener")


def _parse_envelope(raw: str) -> tuple[str, str] | None:
    """Extract (sender, text) from a signal-cli-rest-api envelope.

    CLAW BOT is a personal assistant: it should ONLY respond to the
    owner's "Note to Self" conversation. It must stay silent in groups
    and must not auto-reply to messages other people send.

    We therefore only accept syncMessage.sentMessage where:
      - it is NOT a group message (no groupInfo), and
      - the destination is the owner's own number (Note to Self).

    Everything else (dataMessage from others, group chatter, receipts,
    typing indicators, reactions, read syncs) returns None.
    """
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        logger.warning("Non-JSON frame: %s", raw[:120])
        return None

    envelope = data.get("envelope", {})
    own_number = settings.signal_number

    sync_message = envelope.get("syncMessage")
    if not sync_message:
        return None

    sent = sync_message.get("sentMessage")
    if not sent or not sent.get("message"):
        return None

    message_text = sent["message"]

    # Skip the bot's own replies (invisible marker) to avoid a loop.
    if message_text.startswith("\u2063"):
        return None

    # Ignore ANY group message. A Note to Self has no groupInfo.
    if sent.get("groupInfo") is not None:
        return None

    # Only Note to Self: we sent it, addressed to our own number.
    destination = sent.get("destinationNumber") or sent.get("destination")
    if destination != own_number:
        return None

    return own_number, message_text


async def listen_forever() -> None:
    """Connect to the receive websocket and dispatch messages.

    Reconnects automatically with backoff if the connection drops.
    """
    ws_url = f"{settings.signal_ws_base}/v1/receive/{settings.signal_number}"
    backoff = 1

    while True:
        try:
            logger.info("Connecting to %s", ws_url)
            async with websockets.connect(ws_url, ping_interval=30) as ws:
                logger.info("Listener connected, waiting for messages")
                backoff = 1
                async for raw in ws:
                    parsed = _parse_envelope(raw)
                    if parsed is None:
                        continue
                    sender, text = parsed
                    # Don't block the receive loop on a slow handler.
                    asyncio.create_task(_safe_handle(sender, text))
        except (websockets.WebSocketException, OSError) as exc:
            logger.warning("Listener dropped (%s), retry in %ss", exc, backoff)
            await asyncio.sleep(backoff)
            backoff = min(backoff * 2, 30)


async def _safe_handle(sender: str, text: str) -> None:
    try:
        await handle_message(sender, text)
    except Exception:  # noqa: BLE001 - never let one message kill the loop
        logger.exception("Handler error for message from %s", sender)