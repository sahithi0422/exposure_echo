"""
Central configuration for ExposureEcho.

Every value can be overridden with an environment variable (see .env.example).
Prototype hotspot parameters live here so they are easy to find and explain.
"""

import os
from pathlib import Path

from dotenv import load_dotenv

# Load variables from .env (if the file exists) before reading them below.
BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


def _as_bool(value, default=False):
    if value is None:
        return default
    return str(value).strip().lower() in {"1", "true", "yes", "on"}


class Config:
    # ------------------------------------------------------------------
    # Flask / security
    # ------------------------------------------------------------------
    SECRET_KEY = os.getenv(
        "FLASK_SECRET_KEY",
        # Development-only fallback. Always set FLASK_SECRET_KEY in production.
        "dev-only-secret-change-me-please",
    )
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    # Set SESSION_COOKIE_SECURE=1 when the app is served over HTTPS.
    SESSION_COOKIE_SECURE = _as_bool(os.getenv("SESSION_COOKIE_SECURE"), False)
    PERMANENT_SESSION_LIFETIME = 60 * 60 * 8  # 8 hours
    WTF_CSRF_TIME_LIMIT = 60 * 60 * 8
    MAX_CONTENT_LENGTH = 5 * 1024 * 1024  # 5 MB request limit (image upload)

    # ------------------------------------------------------------------
    # Storage
    # ------------------------------------------------------------------
    DATABASE = os.getenv(
        "DATABASE_PATH", str(BASE_DIR / "instance" / "exposureecho.db")
    )
    UPLOAD_FOLDER = os.getenv("UPLOAD_FOLDER", str(BASE_DIR / "uploads"))
    ALLOWED_IMAGE_EXTENSIONS = {"jpg", "jpeg", "png", "webp"}

    # ------------------------------------------------------------------
    # Bootstrap administrator (optional).
    # When both values are set, the app recreates this admin account on
    # startup if it is missing, so the login survives a deleted/reset
    # database. Keep these in .env only - never commit real credentials.
    # ------------------------------------------------------------------
    ADMIN_EMAIL = os.getenv("ADMIN_EMAIL", "").strip().lower()
    ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "")

    # ------------------------------------------------------------------
    # Gemini (optional). When GEMINI_API_KEY is empty the app silently
    # falls back to the keyword classifier and keeps working.
    # ------------------------------------------------------------------
    GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
    GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip()
    GEMINI_TIMEOUT_MS = int(os.getenv("GEMINI_TIMEOUT_MS", "15000"))

    # ------------------------------------------------------------------
    # Hotspot prototype parameters (NOT scientific pollution thresholds)
    # ------------------------------------------------------------------
    HOTSPOT_RADIUS_M = int(os.getenv("HOTSPOT_RADIUS_M", "500"))
    HOTSPOT_TIME_WINDOW_DAYS = int(os.getenv("HOTSPOT_TIME_WINDOW_DAYS", "7"))
    HOTSPOT_MIN_REPORTS = int(os.getenv("HOTSPOT_MIN_REPORTS", "3"))
    HOTSPOT_MIN_CONTRIBUTORS = int(os.getenv("HOTSPOT_MIN_CONTRIBUTORS", "2"))

    # ------------------------------------------------------------------
    # Misc
    # ------------------------------------------------------------------
    DEBUG = _as_bool(os.getenv("FLASK_DEBUG"), True)
    JSON_SORT_KEYS = False
