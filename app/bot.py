"""Bot logic. Phase 2: Claude-powered conversation with memory.

Special commands (start with '/') are handled locally; everything else
goes to Claude with stored conversation context.
"""
import logging

from . import db, reminders, watchlist
from .graph import run_graph
from .news_alert import run_news_alert
from .scheduler import send_morning_report
from .signal_client import signal_client

logger = logging.getLogger("claw.bot")

# Invisible marker prefixed to every bot reply, so the listener can
# recognise and skip the bot's own Note-to-Self echoes (see listener.py).
BOT_MARKER = "\u2063"

HELP_TEXT = (
    "CLAW BOT 🦞\n"
    "識傾偈、記憶、查/加交易假設、每日早報 + 新聞。\n\n"
    "指令：\n"
    "  /help    — 呢個選單\n"
    "  /guide   — 詳細教點用 Hypothesis Log 📖\n"
    "  /ping    — 測試在線\n"
    "  /forget  — 清走對話記憶\n"
    "  /remember <事情> — 記住一件關於你嘅事\n"
    "  /watch <股票>   — 加落關注清單（例 /watch MU）\n"
    "  /unwatch <股票> — 由關注清單移除\n"
    "  /watchlist      — 睇關注清單\n"
    "  /mute <股票>    — 早報唔出佢股價\n"
    "  /unmute <股票>  — 取消靜音\n"
    "  /remindme <想法或連結> — 存低一個 reminder 💡\n"
    "  /reminders      — 列出全部 reminder\n"
    "  /remindme del <編號> — 刪除某個 reminder\n"
    "  /report         — 即刻生成早報\n"
    "  /news           — 即刻檢查半導體/AI 新聞\n\n"
    "自動功能：交易日 7am 早報；每日 0/8/16 點新聞。\n"
    "查/加假設用自然語言，詳情打 /guide。\n"
    "貼 link 或者話「記住呢個」，我會問你要唔要存做 reminder；"
    "早報會列晒全部 reminder。"
)

GUIDE_TEXT = (
    "📖 Hypothesis Log 使用指南\n"
    "────────────────────\n\n"
    "【1. 新增假設】\n"
    "用自然語言講，我會抽欄位再問你確認。要素：\n"
    "  • 股票代號（例 MU）\n"
    "  • 動作：買入 / 沽 / 觀察 / 持有\n"
    "  • 入場價（例 145）\n"
    "  • 預測方向：升 / 跌 / 橫行\n"
    "  • 信心：1-5，或講「幾成」（7成→4）\n"
    "  • 時框：1D/3D/1W/2W/1M/3M\n"
    "例：「MU 買入 145，睇升，信心 7 成，1 個月」\n"
    "我會顯示抽到嘅嘢，你覆 yes 寫入、no 取消。\n\n"
    "【2. 查假設】\n"
    "  「列出我嘅假設」\n"
    "  「MU 嗰個假設點?」\n"
    "  「近期有冇中?」\n\n"
    "【3. 睇分析】\n"
    "  「我勝率幾多?」\n"
    "  「邊個訊號表現最好?」\n"
    "  「按信心度嘅命中率?」\n\n"
    "【4. 驗證假設 (verify)】\n"
    "直接同我講就得，我會攞現價、計中唔中、等你確認先寫入。\n"
    "  「verify MU」→ 自動攞 MU 現價\n"
    "  「verify MU 168」→ 用你畀嘅價\n"
    "  「verify #3」→ 用編號指定\n"
    "如果同一隻股有幾個待驗證，我會列出等你揀（覆「verify #<編號>」）。\n"
    "我會顯示預覽（預測 vs 實際、命中與否），你覆 yes 先寫入。\n"
    "未到驗證日都 verify 得，唔使等。\n\n"
    "每朝早報會提你邊啲假設到期；想即刻睇打 /report。"
)


async def _reply(recipient: str, text: str) -> None:
    await signal_client.send_text(recipient, f"{BOT_MARKER}{text}")


async def _handle_command(sender: str, text: str) -> bool:
    """Handle a /command. Returns True if it was a command (and handled)."""
    parts = text.split(maxsplit=1)
    cmd = parts[0].lower()
    arg = parts[1].strip() if len(parts) > 1 else ""

    if cmd == "/ping":
        await _reply(sender, "pong 🦞 CLAW BOT 在線")
        return True

    if cmd == "/help":
        await _reply(sender, HELP_TEXT)
        return True

    if cmd == "/guide":
        await _reply(sender, GUIDE_TEXT)
        return True

    if cmd == "/forget":
        removed = db.clear_messages()
        await _reply(sender, f"已清走 {removed} 條對話記憶，重新開始 🧹")
        return True

    if cmd == "/remember":
        if not arg:
            await _reply(sender, "用法：/remember <要記住嘅事>")
            return True
        existing = db.get_profile()
        idx = sum(1 for k in existing if k.startswith("fact_")) + 1
        db.set_profile(f"fact_{idx}", arg)
        await _reply(sender, f"記住咗 ✅：{arg}")
        return True

    if cmd == "/watch":
        if not arg:
            await _reply(sender, "用法：/watch MU（加股票落關注清單）")
            return True
        current = watchlist.add_watch(arg)
        await _reply(sender, f"已加入關注 👀：{', '.join(current) or '（空）'}")
        return True

    if cmd == "/unwatch":
        if not arg:
            await _reply(sender, "用法：/unwatch MU（由關注清單移除）")
            return True
        current = watchlist.remove_watch(arg)
        await _reply(sender, f"已移除。手動關注：{', '.join(current) or '（空）'}")
        return True

    if cmd == "/watchlist":
        # apply_mute=False so muted tickers still show in the list —
        # they're just marked separately below.
        groups = await watchlist.get_grouped_watchlist(apply_mute=False)
        muted = watchlist.get_mutelist()
        msg = "👀 關注清單：\n"
        msg += f"  手動：{', '.join(groups['manual']) or '（無）'}\n"
        msg += f"  又關注又落注：{', '.join(groups['both']) or '（無）'}\n"
        msg += f"  來自假設：{', '.join(groups['hypothesis']) or '（無）'}"
        if muted:
            msg += f"\n  🔇 靜音（早報唔出價）：{', '.join(muted)}"
        await _reply(sender, msg)
        return True

    if cmd == "/mute":
        if not arg:
            await _reply(sender, "用法：/mute TSLA（早報唔出佢股價，但驗證提醒照出）")
            return True
        current = watchlist.add_mute(arg)
        await _reply(sender, f"🔇 已靜音：{', '.join(current)}\n（早報唔會再出佢股價；假設驗證提醒照出）")
        return True

    if cmd == "/unmute":
        if not arg:
            await _reply(sender, "用法：/unmute TSLA")
            return True
        current = watchlist.remove_mute(arg)
        await _reply(sender, f"🔊 已取消靜音。仲靜音緊：{', '.join(current) or '（無）'}")
        return True

    if cmd == "/muted":
        muted = watchlist.get_mutelist()
        await _reply(sender, f"🔇 靜音清單：{', '.join(muted) or '（無）'}")
        return True

    if cmd == "/remindme":
        if not arg:
            await _reply(
                sender,
                "用法：/remindme <想法或連結>\n刪除：/remindme del <編號>",
            )
            return True
        # "/remindme del 3" -> delete; anything else is content to save.
        first, _, rest = arg.partition(" ")
        if first.lower() == "del":
            await _reply(sender, reminders.delete(rest))
            return True
        await _reply(sender, reminders.add(arg))
        return True

    if cmd == "/reminders":
        await _reply(sender, reminders.list_text())
        return True

    if cmd == "/report":
        await _reply(sender, "生成緊早報… ⏳")
        await send_morning_report()
        return True

    if cmd == "/news":
        await _reply(sender, "檢查緊新聞… 📰")
        await run_news_alert()
        return True

    return False


async def handle_message(sender: str, text: str) -> None:
    """Process one incoming message and reply."""
    text = text.strip()
    logger.info("Message from %s: %r", sender, text)

    if not text:
        return

    if text.startswith("/"):
        handled = await _handle_command(sender, text)
        if handled:
            return

    # Everything else -> LangGraph router (hypothesis / analysis / chat).
    reply = await run_graph(text, sender)
    await _reply(sender, reply)