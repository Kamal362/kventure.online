"""Production Flask entry point for Gunicorn."""
import os

from flask_wtf.csrf import CSRFProtect
from werkzeug.middleware.proxy_fix import ProxyFix

from app import create_app

secret = os.environ.get("SECRET_KEY", "")
if len(secret) < 32 or secret == "dev-secret-change-me":
    raise RuntimeError("Set a strong SECRET_KEY before running the production server.")

app = create_app({
    "SECRET_KEY": secret,
    "SESSION_COOKIE_SECURE": True,
    "SESSION_COOKIE_HTTPONLY": True,
    "SESSION_COOKIE_SAMESITE": "Lax",
    "MAX_CONTENT_LENGTH": 8 * 1024 * 1024,
})
app.wsgi_app = ProxyFix(app.wsgi_app, x_proto=1)
CSRFProtect(app)
