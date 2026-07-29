"""APScheduler: fires the morning report on weekdays at a set local time.

Uses America/Vancouver so DST is handled automatically. The report is
sent to OWNER_NUMBER via Signal (with the same invisible bot marker as
normal replies, so the listener won't echo it back).
"""
import logging

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

from .config import settings
from .morning_report import build_report
from .news_alert import run_news_alert
from .signal_client import signal_client

logger = logging.getLogger("claw.scheduler")

BOT_MARKER = "\u2063"  # keep in sync with bot.py

scheduler: AsyncIOScheduler | None = None


async def send_morning_report() -> None:
    """Build and send the morning report. Called by the scheduler and by
    the /report command for on-demand testing."""
    logger.info("Generating morning report")
    try:
        text = await build_report()
        await signal_client.send_text(
            settings.owner_number, f"{BOT_MARKER}{text}"
        )
        logger.info("Morning report sent")
    except Exception:  # noqa: BLE001
        logger.exception("Morning report failed")


def start_scheduler() -> None:
    global scheduler
    if scheduler is not None:
        return
    scheduler = AsyncIOScheduler(timezone=settings.report_timezone)
    scheduler.add_job(
        send_morning_report,
        CronTrigger(
            day_of_week="mon-fri",
            hour=settings.report_hour,
            minute=settings.report_minute,
            timezone=settings.report_timezone,
        ),
        id="morning_report",
        replace_existing=True,
        misfire_grace_time=3600,  # 遲最多 5 分鐘都照做，唔會 miss
    )
    scheduler.add_job(
        run_news_alert,
        CronTrigger(
            hour=settings.news_hours,
            minute=0,
            timezone=settings.report_timezone,
        ),
        id="news_alert",
        replace_existing=True,
        misfire_grace_time=3600,  # 遲最多 5 分鐘都照做，唔會 miss
    )
    scheduler.start()
    logger.info(
        "Scheduler started: morning report at %02d:%02d %s (Mon-Fri), "
        "news at %s %s",
        settings.report_hour,
        settings.report_minute,
        settings.report_timezone,
        settings.news_hours,
        settings.report_timezone,
    )


def shutdown_scheduler() -> None:
    global scheduler
    if scheduler is not None:
        scheduler.shutdown(wait=False)
        scheduler = None