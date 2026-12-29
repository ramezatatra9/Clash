from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Telegram
    bot_token: str = Field(default="", description="Telegram bot token from @BotFather")
    admin_ids: list[int] = Field(default_factory=list, description="Admin Telegram user IDs")

    # Official Clash of Clans API
    coc_api_token: str = Field(default="", description="Bearer token from developer.clashofclans.com")
    coc_api_base_url: str = Field(default="https://api.clashofclans.com/v1")
    coc_api_timeout: float = Field(default=15.0, ge=2.0, le=60.0)
    coc_api_max_retries: int = Field(default=3, ge=0, le=6)

    # Databases
    database_url: str = Field(
        default="postgresql+asyncpg://cocbot:cocbot_password@localhost:5432/cocbot"
    )
    redis_url: str = Field(default="redis://localhost:6379/0")

    # Localization & defaults
    default_language: Literal["ar", "en"] = "ar"
    default_location_id: str = "global"

    # Scheduler
    scheduler_enabled: bool = True
    monitor_check_interval_minutes: int = Field(default=5, ge=1, le=120)
    reminder_check_interval_minutes: int = Field(default=15, ge=1, le=120)
    snapshot_interval_hours: int = Field(default=6, ge=1, le=24)

    # Logging & Environment
    log_level: str = "INFO"
    environment: str = "production"

    @field_validator("admin_ids", mode="before")
    @classmethod
    def _parse_admin_ids(cls, value: object) -> list[int]:
        if value is None or value == "":
            return []
        if isinstance(value, int):
            return [value]
        if isinstance(value, (list, tuple, set)):
            return [int(x) for x in value if str(x).strip()]
        if isinstance(value, str):
            result: list[int] = []
            for part in value.replace(";", ",").split(","):
                part = part.strip()
                if part:
                    result.append(int(part))
            return result
        return []

    @property
    def is_coc_configured(self) -> bool:
        token = self.coc_api_token.strip()
        return bool(token and not token.startswith("YOUR_"))

    @property
    def is_bot_configured(self) -> bool:
        token = self.bot_token.strip()
        return bool(token and not token.startswith("YOUR_"))


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
