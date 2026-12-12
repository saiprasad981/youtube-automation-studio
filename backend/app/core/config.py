from __future__ import annotations

from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


STUDIO_ROOT = Path(__file__).resolve().parents[3]
BACKEND_ROOT = Path(__file__).resolve().parents[2]
STORAGE_ROOT = STUDIO_ROOT / "storage"
THUMBNAILS_DIR = STORAGE_ROOT / "thumbnails"
TEMP_DIR = STORAGE_ROOT / "temp"
LOGS_DIR = STORAGE_ROOT / "logs"
BACKUPS_DIR = STORAGE_ROOT / "backups"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(STUDIO_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "YouTube Automation Studio"
    app_env: str = "development"
    host: str = "127.0.0.1"
    port: int = 8000
    frontend_url: str = "http://127.0.0.1:5173"

    database_url: str = f"sqlite:///{(STORAGE_ROOT / 'studio.db').as_posix()}"

    studio_auth_enabled: bool = False
    studio_auth_username: str = "admin"
    studio_auth_password: str = "change-me-strong-password"
    studio_session_secret: str = ""

    google_client_id: str = ""
    google_client_secret: str = ""
    google_redirect_uri: str = "http://127.0.0.1:8000/api/accounts/oauth/callback"

    whop_api_base_url: str = "https://api.whop.com/api/v1"
    whop_api_version_date: str = "2026-08-21-1"
    whop_api_token: str = ""

    default_timezone: str = "Asia/Kolkata"
    dry_run_mode: bool = True
    max_concurrent_uploads: int = 1
    upload_delay_seconds: int = 15
    max_uploads_per_hour: int = 10
    default_daily_upload_limit: int = 6

    ai_daily_spend_limit_usd: float = 5.0
    ai_monthly_spend_limit_usd: float = 50.0
    ai_max_rpm: int = 30
    ai_disable_expensive_models: bool = False

    desktop_notifications_enabled: bool = True


settings = Settings()

for _dir in (STORAGE_ROOT, THUMBNAILS_DIR, TEMP_DIR, LOGS_DIR, BACKUPS_DIR):
    _dir.mkdir(parents=True, exist_ok=True)
