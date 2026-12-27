import os
from pathlib import Path
from zoneinfo import ZoneInfo

try:
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover
    def load_dotenv(*_args, **_kwargs):
        return False

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env", override=False)


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "dev-secret-change-me")
    SQLALCHEMY_DATABASE_URI = os.getenv("DATABASE_URL", "sqlite:///kventures.db")
    AVATAR_DIR = Path(os.getenv("AVATAR_DIR", str(BASE_DIR / "static" / "uploads" / "avatars")))
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    APP_TIMEZONE = ZoneInfo(os.getenv("APP_TIMEZONE", "Africa/Accra"))
    BASE_URL = os.getenv("BASE_URL", "http://127.0.0.1:5000").rstrip("/")

    # Email: Resend
    RESEND_API_KEY = os.getenv("RESEND_API_KEY", "").strip()
    RESEND_FROM_EMAIL = os.getenv("RESEND_FROM_EMAIL", "noreply@kventures.online").strip()

    # Email: SMTP fallback
    SMTP_HOST = os.getenv("SMTP_HOST", "").strip()
    SMTP_PORT = int(os.getenv("SMTP_PORT", "587") or 587)
    SMTP_USER = os.getenv("SMTP_USER", "").strip()
    SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "").strip()
    SMTP_USE_TLS = os.getenv("SMTP_USE_TLS", "true").lower() in {"1", "true", "yes"}
    SMTP_FROM_EMAIL = os.getenv("SMTP_FROM_EMAIL", "").strip() or SMTP_USER

    # SMS: AkomaSMS takes precedence when configured.
    AKOMASMS_API_KEY = os.getenv("AKOMASMS_API_KEY", "").strip()
    AKOMASMS_SENDER_ID = os.getenv("AKOMASMS_SENDER_ID", "").strip()

    # SMS: Hubtel
    HUBTEL_CLIENT_ID = os.getenv("HUBTEL_CLIENT_ID", "").strip()
    HUBTEL_CLIENT_SECRET = os.getenv("HUBTEL_CLIENT_SECRET", "").strip()
    HUBTEL_SENDER_ID = os.getenv("HUBTEL_SENDER_ID", "KVentures").strip()
