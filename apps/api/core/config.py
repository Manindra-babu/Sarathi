from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    ENV: Literal["dev", "prod"] = "dev"
    APP_SECRET_KEY: str = "dev-sarathi-secret-change-in-production"
    FERNET_KEY: str = ""
    DATABASE_URL: str = "sqlite:///./sarathi.db"
    REDIS_URL: str = "redis://localhost:6379"
    FRONTEND_ORIGIN: str = "http://localhost:3000"

    # LLMs
    GROQ_API_KEY: str = ""
    GEMINI_API_KEY: str = ""
    OLLAMA_BASE_URL: str = "http://localhost:11434"

    # Search & Geo
    TAVILY_API_KEY: str = ""
    NOMINATIM_USER_AGENT: str = "sarathi-app (contact@example.com)"
    OSRM_BASE_URL: str = "https://router.project-osrm.org"

    # Integrations
    GOOGLE_CLIENT_ID: str = ""
    GOOGLE_CLIENT_SECRET: str = ""
    GITHUB_CLIENT_ID: str = ""
    GITHUB_CLIENT_SECRET: str = ""
    GITHUB_TOKEN: str = ""
    TELEGRAM_BOT_TOKEN: str = ""
    TELEGRAM_WEBHOOK_SECRET: str = "sarathi-tg-webhook-secret"
    TELEGRAM_BOT_USERNAME: str = "SarathiCharioteerBot"

    # Storage
    SCREENSHOT_DIR: str = "./storage/screenshots"
    SCREENSHOT_BUCKET: str = ""

    # Playwright memory safety (especially Render Free 512MB)
    PLAYWRIGHT_MAX_CONCURRENCY: int = 1

    @property
    def is_postgres(self) -> bool:
        return self.DATABASE_URL.startswith(("postgres://", "postgresql://"))

    @property
    def screenshot_path(self) -> Path:
        p = Path(self.SCREENSHOT_DIR)
        p.mkdir(parents=True, exist_ok=True)
        return p


@lru_cache
def get_settings() -> Settings:
    return Settings()
