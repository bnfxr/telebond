from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_ROOT_ENV = Path(__file__).resolve().parents[2] / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=(_ROOT_ENV, ".env"), extra="ignore")

    database_url: str = "sqlite:///./telebond.db"
    data_source: str = "fixtures"
    auto_seed: bool = True
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    frontend_dist: str = ""
    webstat_api_key: str = ""

    telegram_bot_token: str = ""
    telegram_admin_id: int | None = None
    allowed_user_ids: str = ""

    @field_validator("telegram_admin_id", mode="before")
    @classmethod
    def _empty_int_to_none(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def allowed_user_id_set(self) -> set[int]:
        ids: set[int] = set()
        for raw in self.allowed_user_ids.split(","):
            raw = raw.strip()
            if raw:
                ids.add(int(raw))
        return ids


settings = Settings()
