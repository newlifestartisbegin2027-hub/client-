import os
from datetime import timedelta


class Config:
    """Application configuration loaded from environment variables."""

    BASE_DIR = os.path.abspath(os.path.dirname(__file__))

    # Persistent data directory (e.g., /var/data on Render Persistent Disk)
    DATA_DIR = os.environ.get("DATA_DIR") or BASE_DIR

    # Environment & Debug
    DEBUG = os.environ.get("FLASK_DEBUG", "0") == "1"
    IS_RENDER = os.environ.get("RENDER", "").lower() == "true"

    # Security & Sessions
    SECRET_KEY = os.environ.get("SECRET_KEY") or "dev-change-this-secret-key-in-production"
    PERMANENT_SESSION_LIFETIME = timedelta(hours=8)
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = (
        IS_RENDER or os.environ.get("SESSION_COOKIE_SECURE", "").lower() == "true"
    )

    # Database (SQLite)
    DATABASE_PATH = os.environ.get("DATABASE_PATH") or os.path.join(DATA_DIR, "database.db")

    # File Uploads
    UPLOAD_FOLDER = os.environ.get("UPLOAD_FOLDER") or os.path.join(DATA_DIR, "uploads")
    MAX_CONTENT_LENGTH = 16 * 1024 * 1024  # 16 MB max request size
    MAX_FILE_SIZE = 10 * 1024 * 1024  # 10 MB per file
    ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "webp", "svg", "pdf", "zip", "ai", "eps"}

    # Admin Credentials (override via environment variables in production)
    ADMIN_USERNAME = os.environ.get("ADMIN_USERNAME") or "admin"
    ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD") or "admin123"
    ADMIN_PASSWORD_HASH = os.environ.get("ADMIN_PASSWORD_HASH") or ""

    # Agency Placeholders
    AGENCY_NAME = os.environ.get("AGENCY_NAME") or "[Agency Name]"
