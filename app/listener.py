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

    Handles two cases:
      - dataMessage: a normal message someone sent to us.
      - syncMessage.sentMessage: a message WE sent from another device,
        which includes "Note to Self". signal-cli mirrors these as sync
        messages, so the personal-assistant flow depends on reading them.

    Returns None for envelopes with no text body (receipts, typing
    indicators, reactions, read syncs, etc.).
    """
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        logger.warning("Non-JSON frame: %s", raw[:120])
        return None

    envelope = data.get("envelope", {})
    own_number = settings.signal_number

    # Case 1: normal incoming message.
    data_message = envelope.get("dataMessage")
    if data_message and data_message.get("message"):
        sender = envelope.get("sourceNumber") or envelope.get("source")
        if sender:
            return sender, data_message["message"]

    # Case 2: a message we sent ourselves from another device.
    # For Note to Self, sync destination == our own number.
    sync_message = envelope.get("syncMessage")
    if sync_message:
        sent = sync_message.get("sentMessage")
        if sent and sent.get("message"):
            message_text = sent["message"]
            # Skip the bot's own replies (they carry an invisible marker)
            # to avoid an infinite Note-to-Self loop.
            if message_text.startswith("\u2063"):
                return None
            destination = (
                sent.get("destinationNumber") or sent.get("destination") or own_number
            )
            # Only react to Note to Self (we sent it to ourselves),
            # not to outgoing messages we sent to other people.
            if destination == own_number:
                return own_number, message_text

    return None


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
