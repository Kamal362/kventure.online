"""Production Flask entry point for Gunicorn."""
import os

from flask import flash, redirect, request, url_for
from flask_wtf.csrf import CSRFError, CSRFProtect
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


@app.errorhandler(CSRFError)
def handle_csrf_error(error):
    if request.endpoint == "login":
        flash("Please submit the refreshed sign-in form.", "error")
        return redirect(url_for("login"), code=303)
    return error


@app.after_request
def prevent_login_form_caching(response):
    if request.endpoint == "login":
        response.headers["Cache-Control"] = "no-store"
    return response
