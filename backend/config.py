import os
from pydantic_settings import BaseSettings

DEFAULT_DATABASE_URL = "postgresql://manual_user:manual_password@db:5432/manual_db"
DEFAULT_SECRET_KEY = "manual_creator_v3_argon_secret_key"


class Settings(BaseSettings):
    DATABASE_URL: str = os.getenv("DATABASE_URL") or DEFAULT_DATABASE_URL
    GEMINI_API_KEY: str = ""
    SECRET_KEY: str = os.getenv("SECRET_KEY") or DEFAULT_SECRET_KEY
    MEDIA_DIR: str = os.getenv("MEDIA_DIR") or "/app/media"
    BACKUP_DIR: str = os.getenv("BACKUP_DIR") or "/app/backups"
    CORS_ORIGINS: str = os.getenv("CORS_ORIGINS", "")

    class Config:
        env_file = ".env"
        extra = "ignore"


settings = Settings()

# 外部サーバ等で .env に空文字が定義されている場合でも確実にデフォルト値へフォールバックさせる
if not settings.DATABASE_URL or not settings.DATABASE_URL.strip():
    settings.DATABASE_URL = DEFAULT_DATABASE_URL

if not settings.SECRET_KEY or not settings.SECRET_KEY.strip():
    settings.SECRET_KEY = DEFAULT_SECRET_KEY


