"""Configuration loaded from environment / .env file."""
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    signal_number: str = "+1xxxxxxxxxx"
    owner_number: str = "+1xxxxxxxxxx"
    signal_api_host: str = "localhost"
    signal_api_port: int = 8080
    app_port: int = 8000

    @property
    def signal_api_base(self) -> str:
        return f"http://{self.signal_api_host}:{self.signal_api_port}"

    @property
    def signal_ws_base(self) -> str:
        return f"ws://{self.signal_api_host}:{self.signal_api_port}"


settings = Settings()
