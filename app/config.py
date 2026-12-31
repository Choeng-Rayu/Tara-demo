"""Application configuration loaded from environment variables and `.env`."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

MIN_EMBEDDING_DIMENSION = 64
MAX_EMBEDDING_DIMENSION = 4096


class Settings(BaseSettings):
    """Runtime settings for the Tara Angkor Hotel assistant."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "production"
    log_level: str = "INFO"
    log_format: Literal["json", "text"] = "json"
    port: int = 8000

    database_url: str

    rayucode_api_key: SecretStr
    rayucode_base_url: str = "https://gateway.rayucode.com/v1"
    rayucode_model: str = "gpt-6-luna"
    rayucode_timeout_seconds: float = 45.0
    rayucode_max_retries: int = 3

    voice_enabled: bool = True
    rayucode_stt_model: str = "rayu-stt"
    rayucode_tts_model: str = "rayu-tts"
    rayucode_tts_voice: str = "nova"
    voice_max_duration_seconds: int = 120

    telegram_bot_token: SecretStr
    telegram_mode: Literal["polling", "webhook"] = "polling"
    telegram_webhook_url: str = ""
    telegram_webhook_secret: str = ""
    telegram_rate_limit_per_minute: int = 20
    booking_staff_chat_id: str = ""

    embedding_provider: Literal["local", "openai"] = "local"
    embedding_model: str = "intfloat/multilingual-e5-small"
    embedding_dimension: int = 384
    embedding_api_base_url: str = ""
    embedding_api_key: SecretStr | None = None
    fastembed_cache_path: str = "/app/.cache/fastembed"

    kb_dir: str = "data/knowledge_base"
    auto_ingest_on_startup: bool = False
    show_sources: bool = False

    rag_mode: Literal["full_doc", "hybrid"] = "full_doc"
    rag_top_k: int = 8
    rag_history_turns: int = 6
    rag_min_score: float = 0.0
    chunk_size_chars: int = 1000
    chunk_overlap_chars: int = 150

    hotel_name: str = "Tara Angkor Hotel"
    hotel_contact_fallback: str = (
        "Reservations: reservation@taraangkorhotel.com | "
        "Phone: +855 63 966 661 / +855 63 966 662 | "
        "Mobile: +855 68 966 675, 099 966 675, 093 966 675, 070 966 675 | "
        "Telegram: @taraangkor (front desk), @taraangkorchannel | "
        "Restaurant bookings: 098 614 700 | Website: taraangkorhotel.com"
    )

    @field_validator("embedding_dimension")
    @classmethod
    def _check_embedding_dimension(cls, value: int) -> int:
        if not MIN_EMBEDDING_DIMENSION <= value <= MAX_EMBEDDING_DIMENSION:
            raise ValueError(
                f"embedding_dimension must be between {MIN_EMBEDDING_DIMENSION} "
                f"and {MAX_EMBEDDING_DIMENSION}, got {value}"
            )
        return value

    @model_validator(mode="after")
    def _check_chunking(self) -> Settings:
        if not 0 <= self.chunk_overlap_chars < self.chunk_size_chars:
            raise ValueError(
                "chunk_overlap_chars must be >= 0 and smaller than chunk_size_chars"
            )
        return self


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return the cached application settings."""
    return Settings()
