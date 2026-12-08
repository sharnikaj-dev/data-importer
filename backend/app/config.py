"""Application configuration loaded from environment variables."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def _as_bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


class Config:
    """Default configuration. Every value can be overridden via `.env`."""

    SECRET_KEY = os.getenv("SECRET_KEY", "dev-only-change-me")

    # MySQL / XAMPP default. Example:
    # mysql+pymysql://root:@127.0.0.1:3306/data_importer?charset=utf8mb4
    DATABASE_URL = os.getenv(
        "DATABASE_URL",
        "mysql+pymysql://root:@127.0.0.1:3306/data_importer?charset=utf8mb4",
    )
    ALLOW_SQLITE_FALLBACK = _as_bool(os.getenv("ALLOW_SQLITE_FALLBACK"), True)
    SQLITE_FALLBACK_PATH = os.getenv(
        "SQLITE_FALLBACK_PATH",
        str(BASE_DIR / "instance" / "data_importer.db"),
    )

    MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB", "10"))
    MAX_CONTENT_LENGTH = MAX_UPLOAD_MB * 1024 * 1024

    CORS_ORIGINS = os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173")
    JSON_SORT_KEYS = False
