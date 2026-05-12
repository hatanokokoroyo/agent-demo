from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


BACKEND_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATABASE_URL = (
    f"sqlite+aiosqlite:///{(BACKEND_ROOT / 'data' / 'agent_demo.db').as_posix()}"
)
DEFAULT_WORKSPACE_ROOT = BACKEND_ROOT.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "Agent Demo API"
    api_prefix: str = "/api"
    deepseek_api_key: str | None = None
    deepseek_base_url: str = "https://api.deepseek.com"
    database_url: str = DEFAULT_DATABASE_URL
    command_timeout_seconds: int = 60
    command_output_limit: int = 20_000
    workspace_root: Path = DEFAULT_WORKSPACE_ROOT
    cors_origins: list[str] = Field(default_factory=lambda: ["http://localhost:5173"])

    @field_validator("cors_origins", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: Any) -> list[str]:
        if value in (None, ""):
            return []

        if isinstance(value, str):
            stripped = value.strip()
            if not stripped:
                return []
            if stripped.startswith("["):
                parsed = json.loads(stripped)
                return [str(item) for item in parsed]
            return [item.strip() for item in stripped.split(",") if item.strip()]

        return [str(item) for item in value]

    @property
    def sqlite_file_path(self) -> Path | None:
        prefix = "sqlite+aiosqlite:///"
        if not self.database_url.startswith(prefix):
            return None

        raw_path = self.database_url.removeprefix(prefix)
        if raw_path == ":memory:":
            return None

        path = Path(raw_path)
        if not path.is_absolute():
            path = BACKEND_ROOT.parent / path
        return path


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


def reset_settings_cache() -> None:
    get_settings.cache_clear()
