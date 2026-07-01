"""CLAW BOT — FastAPI entrypoint.

Starts the Signal websocket listener as a background task and exposes
a few helper endpoints (health check, QR linking, manual send for testing).
"""
import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import Response

from .config import settings
from . import db
from .listener import listen_forever
from .scheduler import start_scheduler, shutdown_scheduler
from .signal_client import signal_client

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(name)s %(levelname)s %(message)s",
)
logger = logging.getLogger("claw.main")


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Initialising database")
    db.init_db()
    logger.info("Starting scheduler")
    start_scheduler()
    logger.info("Starting CLAW BOT listener task")
    task = asyncio.create_task(listen_forever())
    yield
    logger.info("Shutting down scheduler")
    shutdown_scheduler()
    logger.info("Shutting down listener task")
    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        pass


app = FastAPI(title="CLAW BOT", version="0.1.0", lifespan=lifespan)


@app.get("/health")
async def health() -> dict:
    return {"status": "ok", "number": settings.signal_number}


@app.get("/link")
async def link_device():
    """Returns a QR PNG. Open http://localhost:8000/link in a browser,
    then scan it from Signal -> Settings -> Linked Devices."""
    png = await signal_client.link_qr()
    if png is None:
        return {"error": "could not generate QR; is the Docker container up?"}
    return Response(content=png, media_type="image/png")


@app.post("/test/send")
async def test_send(text: str = "CLAW BOT 測試訊息"):
    """Manually trigger a message to OWNER_NUMBER for testing."""
    ok = await signal_client.send_text(settings.owner_number, text)
    return {"sent": ok}
