"""Signal client — sends text and image attachments via signal-cli-rest-api."""
import base64
import logging
from pathlib import Path

import httpx

from .config import settings

logger = logging.getLogger("claw.signal")


class SignalClient:
    def __init__(self) -> None:
        self.base = settings.signal_api_base
        self.number = settings.signal_number

    async def send_text(self, recipient: str, message: str) -> bool:
        """Send a plain text message to a recipient."""
        payload = {
            "message": message,
            "number": self.number,
            "recipients": [recipient],
        }
        return await self._post_send(payload)

    async def send_image(
        self, recipient: str, image_path: str | Path, caption: str = ""
    ) -> bool:
        """Send an image (PNG/JPG) with an optional caption.

        signal-cli-rest-api accepts base64 attachments; we read the file,
        encode it, and prefix with a data URI so the mime type is detected.
        """
        path = Path(image_path)
        if not path.exists():
            logger.error("Image not found: %s", path)
            return False

        mime = "image/png" if path.suffix.lower() == ".png" else "image/jpeg"
        encoded = base64.b64encode(path.read_bytes()).decode("ascii")
        data_uri = f"data:{mime};filename={path.name};base64,{encoded}"

        payload = {
            "message": caption,
            "number": self.number,
            "recipients": [recipient],
            "base64_attachments": [data_uri],
        }
        return await self._post_send(payload)

    async def _post_send(self, payload: dict) -> bool:
        url = f"{self.base}/v2/send"
        try:
            async with httpx.AsyncClient(timeout=30) as client:
                resp = await client.post(url, json=payload)
            if resp.status_code in (200, 201):
                logger.info("Sent message to %s", payload["recipients"])
                return True
            logger.error("Send failed %s: %s", resp.status_code, resp.text)
            return False
        except httpx.HTTPError as exc:
            logger.error("Send error: %s", exc)
            return False

    async def link_qr(self, device_name: str = "claw-bot") -> bytes | None:
        """Fetch a QR code PNG to link this as a Signal secondary device.

        Scan the returned PNG with: Signal app -> Settings ->
        Linked Devices -> Link New Device.
        """
        url = f"{self.base}/v1/qrcodelink?device_name={device_name}"
        try:
            async with httpx.AsyncClient(timeout=30) as client:
                resp = await client.get(url)
            if resp.status_code == 200:
                return resp.content
            logger.error("QR link failed %s: %s", resp.status_code, resp.text)
            return None
        except httpx.HTTPError as exc:
            logger.error("QR link error: %s", exc)
            return None


signal_client = SignalClient()
