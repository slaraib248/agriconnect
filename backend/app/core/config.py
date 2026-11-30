"""Application settings loaded from environment variables and .env."""

from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_DIR = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    """Typed runtime configuration; secrets must stay strictly server-side."""

    APP_NAME: str = "AgriConnect AI"
    APP_ENV: str = "development"
    AUTO_SEED_DEMO: bool = True
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"

    JWT_SECRET: str = "dev-agriconnect-shivamogga-local-secret-key-2026"
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 1440
    DEMO_OTP_CODE: str = "123456"
    ALLOW_DEMO_OTP: bool = True

    DATABASE_URL: str = "sqlite:///./agriconnect.db"

    LLM_PROVIDER: str = "gemini"
    GEMINI_API_KEY: str = ""
    ANTHROPIC_API_KEY: str = ""

    SPEECH_PROVIDER: str = "web_speech"
    WHISPER_API_KEY: str = ""
    BHASHINI_API_KEY: str = ""
    BHASHINI_USER_ID: str = ""

    # Automated Invoices, PDFs & Reports
    STORAGE_DIR: str = "./storage"
    DOCUMENT_SANDBOX_STAMP: bool = True
    DOCUMENT_SIGNING_TTL_SECONDS: int = 300
    PDF_FONT_DIR: str = "./app/assets/fonts"
    PUBLIC_APP_URL: str = "http://localhost:5173"
    ENABLE_REPORT_SCHEDULER: bool = True

    # Optional SMTP Email Delivery
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM_EMAIL: str = "noreply@agriconnect.local"

    # Dataset Import & External Sources
    KAGGLE_USERNAME: str = ""
    KAGGLE_KEY: str = ""
    DATA_GOV_IN_API_KEY: str = ""
    DATASET_URL_ALLOWLIST: str = "api.data.gov.in,data.gov.in,raw.githubusercontent.com,localhost,127.0.0.1"

    # 22-Language Voice Providers
    AI4BHARAT_API_KEY: str = ""
    INDIC_TTS_API_KEY: str = ""
    VOICE_ENABLE_DEMO_MOCK: bool = True

    @property
    def dataset_allowlist(self) -> List[str]:
        return [d.strip().lower() for d in self.DATASET_URL_ALLOWLIST.split(",") if d.strip()]

    model_config = SettingsConfigDict(
        env_file=str(ROOT_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def cors_origin_list(self) -> List[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]

    @property
    def resolved_storage_dir(self) -> Path:
        p = Path(self.STORAGE_DIR)
        if not p.is_absolute():
            p = Path(__file__).resolve().parents[2] / p
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def resolved_font_dir(self) -> Path:
        p = Path(self.PDF_FONT_DIR)
        if not p.is_absolute():
            p = Path(__file__).resolve().parents[2] / p
        return p


@lru_cache
def get_settings() -> Settings:
    return Settings()
