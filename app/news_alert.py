"""News alert flow (Phase 5).

Pipeline:
  1. For each configured keyword group, fetch recent articles from GNews.
  2. Drop articles we've already pushed (dedup via db.seen_news).
  3. If anything new, ask Claude to summarise in Cantonese, grouped.
  4. Send to owner via Signal, and record the new keys as seen.

Config-driven: keyword groups live in config.news_groups, so adding
人物 or 持倉 groups later is a config change, not a code change.

Batch mode (儲埋一次過 send) is the default; build_digest() can later
feed an immediate-push or morning-report-merge path.
"""
import logging

from . import db, news
from .claude_client import client
from .config import settings

logger = logging.getLogger("claw.news_alert")


async def _collect_new_articles() -> list[dict]:
    """Fetch all groups, then keep only articles whose key is unseen."""
    collected: list[dict] = []
    by_key: dict[str, dict] = {}
    for group in settings.news_groups:
        articles = await news.fetch_group(
            group["name"], group["query"], settings.news_max_per_group
        )
        for a in articles:
            key = news.article_key(a)
            if key and key not in by_key:
                by_key[key] = a

    unseen_keys = db.filter_unseen_news(list(by_key.keys()))
    for key in unseen_keys:
        collected.append(by_key[key])
    return collected


async def _summarise(articles: list[dict]) -> str:
    lines = []
    for a in articles:
        grp = a.get("_group", "")
        title = a.get("title", "")
        desc = a.get("description", "") or ""
        src = (a.get("source") or {}).get("name", "")
        url = a.get("url", "")
        lines.append(f"[{grp}] {title} — {desc} ({src}) {url}")
    joined = "\n".join(lines)
    if len(joined) > 12000:
        joined = joined[:12000] + " …(截斷)"

    resp = await client.messages.create(
        model=settings.claude_model,
        max_tokens=1400,
        system=(
            "你係 CLAW BOT 🦞。下面係啱啱抓到嘅半導體 / AI 相關新聞。"
            "用廣東話幫主人做一個精簡新聞摘要：\n"
            "- 按重要性揀出最值得留意嘅幾條（唔使全部列）\n"
            "- 每條一兩句，講重點同對市場/半導體嘅可能影響\n"
            "- 如果有幾條講同一件事，合併\n"
            "- 每條最後保留原文連結\n"
            "- 開頭一句總覽今日新聞氣氛\n"
            "直接、concise，唔好長篇。"
        ),
        messages=[{"role": "user", "content": joined}],
    )
    return "".join(b.text for b in resp.content if b.type == "text").strip()


async def build_digest() -> tuple[str | None, list[str]]:
    """Return (digest_text, new_keys). digest_text is None if nothing new."""
    articles = await _collect_new_articles()
    if not articles:
        return None, []
    summary = await _summarise(articles)
    keys = [news.article_key(a) for a in articles if news.article_key(a)]
    return summary, keys


async def run_news_alert() -> None:
    """Scheduled entry point: build digest, send if new, mark seen."""
    logger.info("Running news alert check")
    digest, keys = await build_digest()
    if not digest:
        logger.info("No new articles")
        return
    from .signal_client import signal_client

    marker = "\u2063"
    text = f"{marker}📰 CLAW BOT 新聞快訊\n{'─' * 20}\n{digest}"
    await signal_client.send_text(settings.owner_number, text)
    db.mark_news_seen(keys)
    db.prune_seen_news()
    logger.info("News alert sent (%d new articles)", len(keys))
