"""Watchlist (方案 C).

Final watchlist = tickers that appear in Hypothesis Log hypotheses
               ∪ tickers the user added via /watch (stored in CLAW BOT profile).

This keeps Hypothesis Log pure (只係假設) and holds the manual watch list
in CLAW BOT's own profile store — no new UI, no duplicated data.
"""
import logging

from . import db
from .hypothesis_client import hypothesis_client

logger = logging.getLogger("claw.watchlist")

_WATCH_KEY = "watchlist"  # profile key holding comma-separated tickers
_MUTE_KEY = "mutelist"    # tickers hidden from the quote section only


def get_manual_watchlist() -> list[str]:
    profile = db.get_profile()
    raw = profile.get(_WATCH_KEY, "")
    return [t for t in (s.strip().upper() for s in raw.split(",")) if t]


def get_mutelist() -> list[str]:
    profile = db.get_profile()
    raw = profile.get(_MUTE_KEY, "")
    return [t for t in (s.strip().upper() for s in raw.split(",")) if t]


def add_mute(ticker: str) -> list[str]:
    ticker = ticker.strip().upper()
    current = get_mutelist()
    if ticker not in current:
        current.append(ticker)
        db.set_profile(_MUTE_KEY, ",".join(current))
    return current


def remove_mute(ticker: str) -> list[str]:
    ticker = ticker.strip().upper()
    current = [t for t in get_mutelist() if t != ticker]
    db.set_profile(_MUTE_KEY, ",".join(current))
    return current


def add_watch(ticker: str) -> list[str]:
    ticker = ticker.strip().upper()
    current = get_manual_watchlist()
    if ticker not in current:
        current.append(ticker)
        db.set_profile(_WATCH_KEY, ",".join(current))
    return current


def remove_watch(ticker: str) -> list[str]:
    ticker = ticker.strip().upper()
    current = [t for t in get_manual_watchlist() if t != ticker]
    db.set_profile(_WATCH_KEY, ",".join(current))
    return current


async def get_hypothesis_tickers() -> list[str]:
    """Distinct tickers that appear in Hypothesis Log. Empty on failure."""
    try:
        hyps = await hypothesis_client.list_hypotheses()
    except Exception:  # noqa: BLE001
        logger.warning("Could not fetch hypotheses for watchlist")
        return []
    seen = []
    for h in hyps:
        tk = (h.get("ticker") or "").strip().upper()
        if tk and tk not in seen:
            seen.append(tk)
    return seen


async def get_full_watchlist(apply_mute: bool = False) -> list[str]:
    """Union of manual watch + hypothesis tickers, order-stable, deduped.

    When apply_mute=True, tickers on the mute list are removed. Used for
    the quote section of the morning report, so muted tickers don't show
    their price — but they still surface in verification reminders."""
    manual = get_manual_watchlist()
    hyp = await get_hypothesis_tickers()
    combined = []
    for tk in manual + hyp:
        if tk not in combined:
            combined.append(tk)
    if apply_mute:
        muted = set(get_mutelist())
        combined = [tk for tk in combined if tk not in muted]
    return combined
