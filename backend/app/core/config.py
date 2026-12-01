from functools import lru_cache
from pathlib import Path
import os
import secrets

from dotenv import dotenv_values
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
ROOT_DIR = BACKEND_DIR.parent
ENV_FILE = BACKEND_DIR / ".env" if (BACKEND_DIR / ".env").exists() else ROOT_DIR / ".env"
JWT_SECRET_FILE = BACKEND_DIR / ".jwt_secret"

GEMINI_KEY_ENV_NAMES: tuple[str, ...] = (
    "GOOGLE_API_KEY",
    "GOOGLE_API_KEY2",
    "GOOGLE_API_KEY3",
    "GOOGLE_API_KEY4",
    "GOOGLE_API_KEY5",
    "GOOGLE_API_KEY6",
    "GOOGLE_API_KEY7",
    "GOOGLE_API_KEY8",
    "GOOGLE_API_KEY9",
    "GOOGLE_API_KEY10",
)


class Settings(BaseSettings):
    """Application settings loaded from backend/.env (or root .env)."""

    model_config = SettingsConfigDict(
        env_file=str(ENV_FILE),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "LangChain AI Agent Studio"
    debug: bool = False
    cors_origins: list[str] = Field(
        default_factory=lambda: ["http://localhost:5173", "http://127.0.0.1:5173"]
    )
    database_url: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/langchain_agents"
    key_cooldown_seconds: int = 60
    jwt_secret_key: str = ""
    access_token_expire_minutes: int = 60 * 24

    def load_google_api_keys(self) -> list[tuple[str, str]]:
        """Return configured (alias, secret_key) pairs from environment or .env."""
        file_values = dotenv_values(ENV_FILE) if ENV_FILE.exists() else {}
        keys: list[tuple[str, str]] = []
        for idx, env_name in enumerate(GEMINI_KEY_ENV_NAMES, start=1):
            raw = os.getenv(env_name) or file_values.get(env_name) or ""
            value = raw.strip()
            if value:
                keys.append((f"Key #{idx}", value))
        return keys

    def resolve_jwt_secret(self) -> str:
        """Return configured JWT secret or persist a strong local secret once."""
        if self.jwt_secret_key.strip():
            return self.jwt_secret_key.strip()
        if JWT_SECRET_FILE.exists():
            stored = JWT_SECRET_FILE.read_text(encoding="utf-8").strip()
            if stored:
                return stored
        generated = secrets.token_urlsafe(48)
        JWT_SECRET_FILE.write_text(generated, encoding="utf-8")
        try:
            os.chmod(JWT_SECRET_FILE, 0o600)
        except OSError:
            pass
        return generated


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
