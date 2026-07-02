"""News fetching via GNews.io — config-driven so new keyword groups
(板塊 / 人物 / 持倉) can be added without touching core logic.

GNews free tier: limited requests/day, resets 00:00 UTC, returns 403 when
exhausted. We keep requests low (a few keyword groups, every few hours)
and dedup seen articles so the same story isn't pushed twice.
"""
import logging

import httpx

from .config import settings

logger = logging.getLogger("claw.news")

GNEWS_SEARCH = "https://gnews.io/api/v4/search"


async def search(query: str, max_results: int = 10) -> list[dict]:
    """Run one GNews search. Returns a list of article dicts (possibly
    empty). Never raises — network/quota errors degrade to []."""
    params = {
        "q": query,
        "lang": settings.news_lang,
        "max": max_results,
        "sortby": "publishedAt",
        "apikey": settings.gnews_api_key,
    }
    try:
        async with httpx.AsyncClient(timeout=20) as client:
            resp = await client.get(GNEWS_SEARCH, params=params)
        if resp.status_code == 403:
            logger.warning("GNews quota exhausted (403)")
            return []
        resp.raise_for_status()
        data = resp.json()
        return data.get("articles", [])
    except httpx.HTTPError as exc:
        logger.warning("GNews search failed for %r: %s", query, exc)
        return []


def article_key(article: dict) -> str:
    """Stable identity for dedup. Prefer GNews id, fall back to URL."""
    return article.get("id") or article.get("url", "")


async def fetch_group(name: str, query: str, max_results: int) -> list[dict]:
    """Fetch one keyword group, tagging each article with its group name."""
    articles = await search(query, max_results)
    for a in articles:
        a["_group"] = name
    logger.info("News group %s: %d articles", name, len(articles))
    return articles
