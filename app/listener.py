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

    Returns None for messages with no text body (receipts, typing
    indicators, reactions, etc.) which we ignore in Phase 1.
    """
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        logger.warning("Non-JSON frame: %s", raw[:120])
        return None

    envelope = data.get("envelope", {})
    data_message = envelope.get("dataMessage")
    if not data_message:
        return None

    text = data_message.get("message")
    sender = envelope.get("sourceNumber") or envelope.get("source")
    if not text or not sender:
        return None

    return sender, text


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
