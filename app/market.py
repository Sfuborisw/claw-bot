"""Market data via yfinance. Kept defensive: Yahoo can rate-limit or return
empty frames, so every lookup degrades gracefully instead of crashing the
whole morning report.
"""
import asyncio
import logging

import yfinance as yf

logger = logging.getLogger("claw.market")


def _fetch_one(ticker: str) -> dict | None:
    """Blocking fetch for a single ticker. Returns a quote dict or None."""
    try:
        t = yf.Ticker(ticker)
        # fast_info is the cheapest call and avoids the heavy .info scrape.
        fi = t.fast_info
        last = fi.get("lastPrice") or fi.get("last_price")
        prev = fi.get("previousClose") or fi.get("previous_close")
        if last is None or prev is None:
            # Fallback: pull a 2-day history and compute from closes.
            hist = t.history(period="2d")
            if hist.empty:
                logger.warning("No data for %s", ticker)
                return None
            last = float(hist["Close"].iloc[-1])
            prev = float(hist["Close"].iloc[0])
        last = float(last)
        prev = float(prev)
        change = last - prev
        pct = (change / prev * 100) if prev else 0.0
        return {
            "ticker": ticker.upper(),
            "price": round(last, 2),
            "change": round(change, 2),
            "pct": round(pct, 2),
        }
    except Exception as exc:  # noqa: BLE001 - never let one ticker kill the batch
        logger.warning("Fetch failed for %s: %s", ticker, exc)
        return None


async def get_quotes(tickers: list[str]) -> list[dict]:
    """Fetch quotes for many tickers concurrently (in threads, since
    yfinance is blocking). Failed tickers are simply omitted."""
    if not tickers:
        return []
    results = await asyncio.gather(
        *(asyncio.to_thread(_fetch_one, t) for t in tickers)
    )
    return [r for r in results if r is not None]


def format_quote(q: dict) -> str:
    """One-line display for a quote. 🟢 up / 🔴 down (US convention)."""
    dot = "🟢" if q["change"] > 0 else "🔴" if q["change"] < 0 else "⚪"
    sign = "+" if q["change"] > 0 else ""
    return (
        f"{dot} {q['ticker']}: ${q['price']} "
        f"({sign}{q['change']} / {sign}{q['pct']}%)"
    )
