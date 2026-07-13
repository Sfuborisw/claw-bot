"""Configuration loaded from environment / .env file."""
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    signal_number: str = "+1xxxxxxxxxx"
    owner_number: str = "+1xxxxxxxxxx"
    signal_api_host: str = "localhost"
    signal_api_port: int = 8080
    app_port: int = 8000

    # Claude API
    anthropic_api_key: str = ""
    claude_model: str = "claude-sonnet-4-6"
    # How many past turns (user+assistant messages) to send as context.
    history_turns: int = 20
    # SQLite database file for memory + profile.
    db_path: str = "claw_bot.db"

    # Hypothesis Log API (runs as a separate service, default port 8001)
    hypothesis_api_base: str = "http://localhost:8001"
    # Must match Hypothesis Log's own setting — used only for the local
    # hit/miss preview shown before verify confirmation.
    sideways_threshold_pct: float = 2.0

    # Morning report schedule (local time, weekdays only)
    report_timezone: str = "America/Vancouver"
    report_hour: int = 7
    report_minute: int = 0

    # --- News alert (Phase 5) ---
    gnews_api_key: str = ""
    news_lang: str = "en"
    news_max_per_group: int = 10
    # Fixed local times to check news (cron hour field, comma-separated).
    # e.g. "0,8,16" = 每日 00:00 / 08:00 / 16:00（本地時區）
    news_hours: str = "0,8,16"

    # Config-driven keyword groups. Add 人物 / 持倉 groups here later
    # without touching code. Each group = {name, query}. Query supports
    # GNews boolean operators (quotes, AND, OR).
    news_groups: list[dict] = [
        {
            "name": "半導體/AI",
            "query": (
                '("semiconductor" OR "HBM" OR "AI chip" OR "memory chip") '
                'OR Micron OR Nvidia OR "SK Hynix"'
            ),
        },
    ]

    @property
    def signal_api_base(self) -> str:
        return f"http://{self.signal_api_host}:{self.signal_api_port}"

    @property
    def signal_ws_base(self) -> str:
        return f"ws://{self.signal_api_host}:{self.signal_api_port}"


settings = Settings()