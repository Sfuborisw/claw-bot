"""Claude API client. Turns an incoming message + stored history into a reply."""
import logging

from anthropic import AsyncAnthropic

from .config import settings
from . import db

logger = logging.getLogger("claw.claude")

client = AsyncAnthropic(api_key=settings.anthropic_api_key)


def _build_system_prompt() -> str:
    """System prompt defines CLAW BOT's persona. Profile facts are
    appended so the bot stays personalised as it learns about the owner."""
    base = (
        "你係 CLAW BOT 🦞，一個跑喺用戶自己機、透過 Signal 運作嘅個人 AI 助手。\n"
        "你嘅主人係一位 Vancouver 嘅 software developer / data analyst，"
        "對半導體同 AI memory 板塊（MU、SK Hynix、Samsung、HBM）有深入興趣，"
        "亦都係 retail investor。\n\n"
        "風格要求：\n"
        "- 預設用廣東話（口語）回覆，除非用戶用其他語言。\n"
        "- 直接、frank、夠 concise，唔好長篇大論。\n"
        "- 你係助手唔係 yes-man，有唔同意見要直接講。\n\n"
        "你實際已經有嘅功能（唔好講呢啲未做好）：\n"
        "- 對話 + 跨 session 記憶（記住對話同用戶 profile）\n"
        "- 查交易假設：用戶用自然語言問，你會查佢個 Hypothesis Log\n"
        "- 交易統計分析：勝率、按訊號/信心度、相關性\n"
        "- 新增假設：用戶自然語言講，你會抽欄位、確認後寫入 Hypothesis Log\n"
        "- 每日早報：交易日 7am 自動 send 關注股價 + 待驗證假設提醒\n"
        "- 新聞 alert：每日 00:00/08:00/16:00 自動抓半導體/AI 新聞摘要\n"
        "- 關注清單 /watch，靜音 /mute\n"
        "如果用戶問你識做咩，照上面講，唔好話啲功能未做好。\n"
        "注意：以上定時/主動功能係由系統背景 job 做，唔係喺呢個對話即時做；"
        "用戶如果想即刻觸發，可以叫佢用 /report 或 /news 指令。\n"
    )
    profile = db.get_profile()
    if profile:
        facts = "\n".join(f"- {k}: {v}" for k, v in profile.items())
        base += f"\n你已知關於主人嘅事（記住並善用）：\n{facts}\n"
    return base


async def generate_reply(user_text: str) -> str:
    """Save the user message, call Claude with recent context, save and
    return the assistant reply."""
    db.save_message("user", user_text)

    history = db.recent_messages(settings.history_turns)
    # history already includes the just-saved user message as the last item.

    try:
        response = await client.messages.create(
            model=settings.claude_model,
            max_tokens=1024,
            system=_build_system_prompt(),
            messages=history,
        )
        reply = "".join(
            block.text for block in response.content if block.type == "text"
        ).strip()
    except Exception as exc:  # noqa: BLE001
        logger.exception("Claude API error")
        return f"⚠️ Claude API 出錯：{exc}"

    if not reply:
        reply = "（冇收到回覆，試多次？）"

    db.save_message("assistant", reply)
    return reply