"""
Single-file builder for the complete pure-Python K-Ventures Mobile Money Management System
(Flask + SQLAlchemy + Jinja2 + Chart.js — NO Node.js/npm required).

Usage:
    python build_sales_management.py
    python build_sales_management.py --zip
    python build_sales_management.py --no-run
"""

import argparse
import os
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path("kventures_py")

FILES = {
    ".env.example": """SECRET_KEY=change-me-in-production
DATABASE_URL=sqlite:///kventures.db
APP_TIMEZONE=Africa/Accra
BASE_URL=http://127.0.0.1:5000

# --- Email Option 1: Resend API (recommended for production) ---
RESEND_API_KEY=
RESEND_FROM_EMAIL=noreply@kventures.online

# --- Email Option 2: Standard SMTP (e.g. Gmail App Password) ---
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USER=
SMTP_PASSWORD=
SMTP_USE_TLS=true
SMTP_FROM_EMAIL=

# --- SMS: Hubtel (Ghana) ---
HUBTEL_CLIENT_ID=
HUBTEL_CLIENT_SECRET=
HUBTEL_SENDER_ID=KVentures
""",
    "requirements.txt": """flask>=3.0.0
flask-sqlalchemy>=3.1.1
werkzeug>=3.0.0
python-dotenv>=1.0.1
requests>=2.31.0
tzdata>=2024.1
pytest>=8.0.0
""",
    "config.py": """import os
from pathlib import Path
from zoneinfo import ZoneInfo

try:
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover
    def load_dotenv(*_args, **_kwargs):
        return False

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env", override=True)


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "dev-secret-change-me")
    SQLALCHEMY_DATABASE_URI = os.getenv("DATABASE_URL", "sqlite:///kventures.db")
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

    # SMS: Hubtel
    HUBTEL_CLIENT_ID = os.getenv("HUBTEL_CLIENT_ID", "").strip()
    HUBTEL_CLIENT_SECRET = os.getenv("HUBTEL_CLIENT_SECRET", "").strip()
    HUBTEL_SENDER_ID = os.getenv("HUBTEL_SENDER_ID", "KVentures").strip()
""",
    "models.py": """from datetime import datetime, timezone
from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()


def utcnow():
    return datetime.now(timezone.utc)


class User(db.Model):
    __tablename__ = "users"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(180), unique=True, nullable=False, index=True)
    phone = db.Column(db.String(40), default="")
    avatar_path = db.Column(db.String(255), default="")
    role = db.Column(db.String(20), nullable=False, default="employee")
    password_hash = db.Column(db.String(255), nullable=True)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    is_archived = db.Column(db.Boolean, default=False, nullable=False)
    setup_token = db.Column(db.String(128), nullable=True, index=True)
    reset_token = db.Column(db.String(128), nullable=True, index=True)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow)


class Wallet(db.Model):
    __tablename__ = "wallets"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    provider = db.Column(db.String(50), default="")
    phone_number = db.Column(db.String(40), default="")
    is_archived = db.Column(db.Boolean, default=False, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow)


class DailyClose(db.Model):
    __tablename__ = "daily_closes"
    id = db.Column(db.Integer, primary_key=True)
    close_date = db.Column(db.String(10), unique=True, nullable=False, index=True)
    opening_equity = db.Column(db.Float, nullable=False, default=0.0)
    physical_cash = db.Column(db.Float, nullable=False, default=0.0)
    bank_cash = db.Column(db.Float, nullable=False, default=0.0)
    receivables = db.Column(db.Float, nullable=False, default=0.0)
    payables = db.Column(db.Float, nullable=False, default=0.0)
    owner_contributions = db.Column(db.Float, nullable=False, default=0.0)
    owner_withdrawals = db.Column(db.Float, nullable=False, default=0.0)
    wallet_total = db.Column(db.Float, nullable=False, default=0.0)
    closing_equity = db.Column(db.Float, nullable=False, default=0.0)
    operating_result = db.Column(db.Float, nullable=False, default=0.0)
    subsequent_pnl = db.Column(db.Float, nullable=False, default=0.0)
    report_email_summary = db.Column(db.String(120), default="pending")
    notes = db.Column(db.Text, default="")
    created_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow)
    wallet_balances = db.relationship("DailyCloseWallet", backref="daily_close", cascade="all, delete-orphan")


class DailyCloseWallet(db.Model):
    __tablename__ = "daily_close_wallets"
    id = db.Column(db.Integer, primary_key=True)
    daily_close_id = db.Column(db.Integer, db.ForeignKey("daily_closes.id"), nullable=False)
    wallet_id = db.Column(db.Integer, db.ForeignKey("wallets.id"), nullable=True)
    wallet_name_snapshot = db.Column(db.String(100), nullable=False)
    balance = db.Column(db.Float, nullable=False, default=0.0)


class Attendance(db.Model):
    __tablename__ = "attendance"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    clock_in_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)
    clock_out_at = db.Column(db.DateTime(timezone=True), nullable=True)
    latitude = db.Column(db.Float, nullable=True)
    longitude = db.Column(db.Float, nullable=True)
    notes = db.Column(db.String(255), default="")
    user = db.relationship("User", backref=db.backref("attendances", passive_deletes=True))


class PayrollRecord(db.Model):
    __tablename__ = "payroll_records"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    month = db.Column(db.String(7), nullable=False)
    amount_ghs = db.Column(db.Float, nullable=False, default=0.0)
    status = db.Column(db.String(20), nullable=False, default="unpaid")
    payment_reference = db.Column(db.String(120), default="")
    email_notice_status = db.Column(db.String(40), default="not_sent")
    sms_notice_status = db.Column(db.String(40), default="not_sent")
    recorded_at = db.Column(db.DateTime(timezone=True), default=utcnow)
    user = db.relationship("User", backref=db.backref("payroll_records", passive_deletes=True))


class DebtRecord(db.Model):
    __tablename__ = "debt_records"
    id = db.Column(db.Integer, primary_key=True)
    counterparty = db.Column(db.String(140), nullable=False)
    contact_email = db.Column(db.String(180), default="")
    contact_phone = db.Column(db.String(40), default="")
    due_date = db.Column(db.String(10), default="", index=True)
    last_reminder_status = db.Column(db.String(120), default="none")
    direction = db.Column(db.String(20), nullable=False)
    money_pool = db.Column(db.String(20), nullable=False, default="active")
    principal_ghs = db.Column(db.Float, nullable=False)
    repaid_ghs = db.Column(db.Float, nullable=False, default=0.0)
    notes = db.Column(db.Text, default="")
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow)
    repayments = db.relationship(
        "DebtRepayment",
        backref="debt",
        cascade="all, delete-orphan",
        order_by="DebtRepayment.paid_at.desc()",
    )

    @property
    def outstanding_ghs(self):
        return max(0.0, round(self.principal_ghs - self.repaid_ghs, 2))


class DebtRepayment(db.Model):
    __tablename__ = "debt_repayments"
    id = db.Column(db.Integer, primary_key=True)
    debt_id = db.Column(db.Integer, db.ForeignKey("debt_records.id"), nullable=False, index=True)
    amount_ghs = db.Column(db.Float, nullable=False)
    balance_after_ghs = db.Column(db.Float, nullable=False, default=0.0)
    money_pool = db.Column(db.String(20), nullable=False, default="active")
    reference = db.Column(db.String(120), default="")
    paid_at = db.Column(db.DateTime(timezone=True), default=utcnow)


class CustodyAccount(db.Model):
    __tablename__ = "custody_accounts"
    id = db.Column(db.Integer, primary_key=True)
    client_name = db.Column(db.String(140), nullable=False)
    email = db.Column(db.String(180), default="")
    phone = db.Column(db.String(40), default="")
    balance_ghs = db.Column(db.Float, nullable=False, default=0.0)
    notes = db.Column(db.Text, default="")
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow)
    transactions = db.relationship(
        "CustodyTransaction",
        backref="account",
        cascade="all, delete-orphan",
        order_by="CustodyTransaction.created_at.desc()",
    )


class CustodyTransaction(db.Model):
    __tablename__ = "custody_transactions"
    id = db.Column(db.Integer, primary_key=True)
    account_id = db.Column(db.Integer, db.ForeignKey("custody_accounts.id"), nullable=False, index=True)
    tx_date = db.Column(db.String(10), nullable=False, index=True)
    tx_type = db.Column(db.String(30), nullable=False)
    delta_ghs = db.Column(db.Float, nullable=False, default=0.0)
    balance_before_ghs = db.Column(db.Float, nullable=False, default=0.0)
    balance_after_ghs = db.Column(db.Float, nullable=False, default=0.0)
    reference = db.Column(db.String(120), default="")
    notes = db.Column(db.String(255), default="")
    recipient_name = db.Column(db.String(140), default="")
    recipient_contact = db.Column(db.String(180), default="")
    recipient_phone = db.Column(db.String(40), default="")
    recipient_timestamp = db.Column(db.String(40), default="")
    cash_taken = db.Column(db.Boolean, default=False, nullable=False)
    cash_taken_at = db.Column(db.String(40), default="")
    alert_status = db.Column(db.String(140), default="pending")
    created_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow)


class TransactionLedger(db.Model):
    __tablename__ = "transaction_ledger"
    id = db.Column(db.Integer, primary_key=True)
    tx_date = db.Column(db.String(10), nullable=False, index=True)
    tx_type = db.Column(db.String(30), nullable=False)
    money_pool = db.Column(db.String(20), nullable=False, default="active")
    amount_ghs = db.Column(db.Float, nullable=False, default=0.0)
    counterparty = db.Column(db.String(140), default="")
    reference = db.Column(db.String(120), default="")
    notes = db.Column(db.String(255), default="")
    debt_id = db.Column(db.Integer, db.ForeignKey("debt_records.id"), nullable=True)
    created_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow)
    created_by = db.relationship("User", backref="transactions")


class AppSetting(db.Model):
    __tablename__ = "app_settings"
    key = db.Column(db.String(80), primary_key=True)
    value = db.Column(db.Text, default="")


class AuditLog(db.Model):
    __tablename__ = "audit_logs"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    action = db.Column(db.String(100), nullable=False)
    details = db.Column(db.Text, default="")
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow)
    user = db.relationship("User", backref="audit_logs")
""",
    "services/__init__.py": "",
    "services/accounting.py": """def compute_daily_close_metrics(
    opening_equity: float,
    physical_cash: float,
    bank_cash: float,
    wallet_total: float,
    receivables: float,
    payables: float,
    owner_contributions: float,
    owner_withdrawals: float,
    subsequent_pnl: float = 0.0,
) -> dict:
    total_assets = physical_cash + bank_cash + wallet_total + receivables
    closing_equity = round(total_assets - payables, 2)
    operating_result = round(
        closing_equity - opening_equity - owner_contributions + owner_withdrawals + subsequent_pnl,
        2,
    )
    return {"closing_equity": closing_equity, "operating_result": operating_result}


def compute_subsequent_pnl(transactions) -> dict:
    profit = 0.0
    loss = 0.0
    for tx in transactions:
        amt = float(tx.amount_ghs or 0.0)
        if amt >= 0:
            profit += amt
        else:
            loss += abs(amt)
    net = round(profit - loss, 2)
    return {
        "profit_ghs": round(profit, 2),
        "loss_ghs": round(loss, 2),
        "net_pnl_ghs": net,
    }
""",
    "services/providers.py": """import os
import smtplib
from email.message import EmailMessage

import requests
from flask import current_app, has_app_context
from config import Config


def _cfg(key: str, default: str = "") -> str:
    is_testing = bool(has_app_context() and current_app.config.get("TESTING"))
    if is_testing and key in current_app.config:
        val = current_app.config.get(key)
        return str(val).strip() if val is not None else default

    env_val = os.getenv(key)
    if env_val is not None and env_val.strip() != "":
        return env_val.strip()
    if has_app_context() and key in current_app.config:
        val = current_app.config.get(key)
        if isinstance(val, str) and val.strip() != "":
            return val.strip()
    val = getattr(Config, key, default)
    return str(val).strip() if val is not None else default


def _normalize_gh_phone(phone: str) -> str:
    digits = "".join(ch for ch in (phone or "") if ch.isdigit())
    if digits.startswith("0") and len(digits) == 10:
        return "233" + digits[1:]
    return digits


def get_integration_status():
    resend_key = _cfg("RESEND_API_KEY")
    smtp_host = _cfg("SMTP_HOST")
    smtp_user = _cfg("SMTP_USER")
    smtp_pass = _cfg("SMTP_PASSWORD")

    has_resend = bool(resend_key)
    has_smtp = bool(smtp_host and smtp_user and smtp_pass)
    email_mode = "resend" if has_resend else ("smtp" if has_smtp else "mock")

    client_id = _cfg("HUBTEL_CLIENT_ID")
    client_secret = _cfg("HUBTEL_CLIENT_SECRET")
    has_hubtel = bool(client_id and client_secret)

    return {
        "email": {
            "configured": has_resend or has_smtp,
            "mode": email_mode,
            "from_address": _cfg("RESEND_FROM_EMAIL", "onboarding@resend.dev") if has_resend else (smtp_user or "mock"),
        },
        "sms": {
            "provider": "hubtel",
            "configured": has_hubtel,
            "mode": "live" if has_hubtel else "mock",
            "sender_id": _cfg("HUBTEL_SENDER_ID", "KVentures"),
        },
    }


def send_email_notice(to_email: str, subject: str, body: str, html_body: str = "") -> str:
    if not to_email:
        return "skipped_no_email"

    resend_key = _cfg("RESEND_API_KEY")
    from_email = _cfg("RESEND_FROM_EMAIL", "onboarding@resend.dev")

    if resend_key:
        try:
            payload = {
                "from": from_email,
                "to": [to_email],
                "subject": subject,
                "text": body,
            }
            if html_body:
                payload["html"] = html_body
            resp = requests.post(
                "https://api.resend.com/emails",
                headers={
                    "Authorization": f"Bearer {resend_key}",
                    "Content-Type": "application/json",
                },
                json=payload,
                timeout=12,
            )
            if 200 <= resp.status_code < 300:
                return "sent_resend"
            detail = ""
            try:
                err_json = resp.json()
                detail = str(err_json.get("message") or err_json.get("error") or "")
            except Exception:
                detail = resp.text[:140]
            return f"failed_resend_{resp.status_code}: {detail}".strip(": ")
        except Exception as exc:
            return f"failed_resend_exc: {exc}"

    smtp_host = _cfg("SMTP_HOST")
    smtp_user = _cfg("SMTP_USER")
    smtp_pass = _cfg("SMTP_PASSWORD")
    if smtp_host and smtp_user and smtp_pass:
        try:
            smtp_port = int(_cfg("SMTP_PORT", "587") or 587)
            use_tls = _cfg("SMTP_USE_TLS", "true").lower() in {"1", "true", "yes"}
            smtp_from = _cfg("SMTP_FROM_EMAIL") or smtp_user

            msg = EmailMessage()
            msg["Subject"] = subject
            msg["From"] = smtp_from
            msg["To"] = to_email
            msg.set_content(body)
            if html_body:
                msg.add_alternative(html_body, subtype="html")

            with smtplib.SMTP(smtp_host, smtp_port, timeout=15) as server:
                if use_tls:
                    server.starttls()
                server.login(smtp_user, smtp_pass)
                server.send_message(msg)
            return "sent_smtp"
        except Exception as exc:
            return f"failed_smtp: {exc}"

    return "mock_sent"


def send_sms_notice(to_phone: str, body: str) -> str:
    if not to_phone:
        return "skipped_no_phone"

    client_id = _cfg("HUBTEL_CLIENT_ID")
    client_secret = _cfg("HUBTEL_CLIENT_SECRET")
    if not (client_id and client_secret):
        return "mock_sent"

    sender = (_cfg("HUBTEL_SENDER_ID", "KVentures") or "KVentures")[:11]
    recipient = _normalize_gh_phone(to_phone)

    try:
        resp = requests.post(
            "https://sms.hubtel.com/v1/messages/send",
            auth=(client_id, client_secret),
            json={
                "From": sender,
                "To": recipient,
                "Content": body,
            },
            timeout=12,
        )
        if 200 <= resp.status_code < 300:
            return "sent_hubtel"
        detail = ""
        try:
            err = resp.json()
            detail = str(err.get("message") or err.get("error") or err)
        except Exception:
            detail = resp.text[:180]
        return f"failed_hubtel_{resp.status_code}: {detail}".strip(": ")
    except Exception as exc:
        return f"failed_hubtel_exc: {exc}"


def send_debt_reminder(debt, channel: str = "both") -> str:
    due_txt = debt.due_date or "not set"
    msg = (
        f"K-Ventures Payment Reminder\\n"
        f"Hello {debt.counterparty}, your balance is GHS {debt.outstanding_ghs:,.2f} "
        f"({debt.direction}). Scheduled due date: {due_txt}."
    )
    parts = []
    if channel in {"email", "both"} and debt.contact_email:
        parts.append("email:" + send_email_notice(debt.contact_email, f"K-Ventures Payment Reminder — Due {due_txt}", msg))
    if channel in {"sms", "both"} and debt.contact_phone:
        parts.append("sms:" + send_sms_notice(debt.contact_phone, msg))
    return " | ".join(parts) if parts else "skipped_no_contact"


def send_custody_balance_alert(
    account,
    tx_type: str,
    delta_ghs: float,
    balance_before: float,
    balance_after: float,
    reference: str = "",
    recipient_info: str = "",
    cash_taken: bool = False,
) -> str:
    extra = f"\\nRecipient/Deposit To: {recipient_info}" if recipient_info else ""
    cash_line = "\\nCash pickup: YES (cash taken by client/recipient)" if cash_taken else ""
    msg = (
        f"K-Ventures Custody Alert\\n"
        f"Hello {account.client_name}, a {tx_type} ({delta_ghs:+,.2f} GHS) was recorded.\\n"
        f"Previous balance: GHS {balance_before:,.2f}\\n"
        f"New balance:      GHS {balance_after:,.2f}\\n"
        f"Reference: {reference or 'N/A'}{extra}{cash_line}"
    )
    parts = []
    if account.email:
        parts.append("email:" + send_email_notice(account.email, f"K-Ventures Balance Alert: GHS {balance_after:,.2f}", msg))
    if account.phone:
        parts.append("sms:" + send_sms_notice(account.phone, msg))
    return " | ".join(parts) if parts else "skipped_no_contact"


def broadcast_daily_close_report(daily_close, employees) -> dict:
    if not employees:
        return {"sent": 0, "total": 0, "summary": "no_employees"}

    subject = f"K-Ventures Daily Close Report — {daily_close.close_date}"
    body = (
        f"K-Ventures Daily Close Report ({daily_close.close_date})\\n"
        f"----------------------------------------\\n"
        f"Physical Cash:     GHS {daily_close.physical_cash:,.2f}\\n"
        f"Bank Cash:         GHS {daily_close.bank_cash:,.2f}\\n"
        f"Digital Wallets:   GHS {daily_close.wallet_total:,.2f}\\n"
        f"Receivables:       GHS {daily_close.receivables:,.2f}\\n"
        f"Payables:          GHS {daily_close.payables:,.2f}\\n"
        f"Closing Equity:    GHS {daily_close.closing_equity:,.2f}\\n"
        f"Subsequent P&L:    GHS {daily_close.subsequent_pnl:+,.2f}\\n"
        f"Operating Result:  GHS {daily_close.operating_result:+,.2f}\\n"
        f"Notes: {daily_close.notes or 'None'}\\n"
    )

    statuses = []
    for emp in employees:
        if emp.email:
            statuses.append(send_email_notice(emp.email, subject, body))

    sent_ok = sum(1 for s in statuses if s.startswith("sent") or s == "mock_sent")
    mode = statuses[0] if statuses else "skipped"
    return {
        "sent": sent_ok,
        "total": len(statuses),
        "summary": f"{sent_ok}/{len(statuses)} ({mode})",
    }
""",
    "app.py": """import csv
import io
import secrets
from datetime import datetime
from functools import wraps
from pathlib import Path

from flask import (
    Flask, Response, flash, redirect,
    render_template, request, session, url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename

from config import Config, load_dotenv
from models import (
    Attendance, AuditLog, CustodyAccount, CustodyTransaction,
    DailyClose, DailyCloseWallet, DebtRecord, DebtRepayment,
    PayrollRecord, TransactionLedger, User, Wallet, db,
)
from services.accounting import compute_daily_close_metrics, compute_subsequent_pnl
from services.providers import (
    broadcast_daily_close_report, get_integration_status,
    send_custody_balance_alert, send_debt_reminder,
    send_email_notice, send_sms_notice,
)

BASE_DIR = Path(__file__).resolve().parent
AVATAR_DIR = BASE_DIR / "static" / "uploads" / "avatars"
ALLOWED_AVATAR_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".gif"}

DAILY_CLOSE_NUMERIC_FIELDS = {
    "opening_equity": "Opening Equity",
    "physical_cash": "Physical Cash",
    "bank_cash": "Bank Cash",
    "receivables": "Receivables",
    "payables": "Payables",
    "owner_contributions": "Contributions",
    "owner_withdrawals": "Withdrawals",
}


def fmt_ghana(dt):
    if not dt:
        return "—"
    return dt.astimezone(Config.APP_TIMEZONE).strftime("%Y-%m-%d %H:%M:%S GMT")


def _ensure_sqlite_schema():
    engine = db.engine
    if engine.dialect.name != "sqlite":
        return
    migrations = {
        "users": [
            ("avatar_path", "VARCHAR(255) DEFAULT ''"),
        ],
        "daily_closes": [
            ("subsequent_pnl", "FLOAT NOT NULL DEFAULT 0.0"),
            ("report_email_summary", "VARCHAR(120) DEFAULT 'pending'"),
        ],
        "debt_records": [
            ("money_pool", "VARCHAR(20) NOT NULL DEFAULT 'active'"),
            ("contact_email", "VARCHAR(180) DEFAULT ''"),
            ("contact_phone", "VARCHAR(40) DEFAULT ''"),
            ("due_date", "VARCHAR(10) DEFAULT ''"),
            ("last_reminder_status", "VARCHAR(120) DEFAULT 'none'"),
        ],
        "debt_repayments": [
            ("balance_after_ghs", "FLOAT NOT NULL DEFAULT 0.0"),
            ("money_pool", "VARCHAR(20) NOT NULL DEFAULT 'active'"),
        ],
        "custody_transactions": [
            ("recipient_name", "VARCHAR(140) DEFAULT ''"),
            ("recipient_contact", "VARCHAR(180) DEFAULT ''"),
            ("recipient_phone", "VARCHAR(40) DEFAULT ''"),
            ("recipient_timestamp", "VARCHAR(40) DEFAULT ''"),
            ("cash_taken", "BOOLEAN NOT NULL DEFAULT 0"),
            ("cash_taken_at", "VARCHAR(40) DEFAULT ''"),
        ],
    }
    with engine.begin() as conn:
        for table, cols in migrations.items():
            existing = {
                row[1]
                for row in conn.exec_driver_sql(f"PRAGMA table_info({table})").fetchall()
            }
            if not existing:
                continue
            for col_name, col_def in cols:
                if col_name not in existing:
                    conn.exec_driver_sql(
                        f"ALTER TABLE {table} ADD COLUMN {col_name} {col_def}"
                    )


def _recompute_daily_close(dc: DailyClose):
    day_txs = TransactionLedger.query.filter_by(tx_date=dc.close_date).all()
    dc.subsequent_pnl = compute_subsequent_pnl(day_txs)["net_pnl_ghs"]
    dc.wallet_total = round(sum(float(wb.balance or 0.0) for wb in dc.wallet_balances), 2)
    m = compute_daily_close_metrics(
        dc.opening_equity, dc.physical_cash, dc.bank_cash, dc.wallet_total,
        dc.receivables, dc.payables, dc.owner_contributions, dc.owner_withdrawals,
        subsequent_pnl=dc.subsequent_pnl,
    )
    dc.closing_equity = m["closing_equity"]
    dc.operating_result = m["operating_result"]


def _sync_daily_close_sub_pnl(close_date: str):
    dc = DailyClose.query.filter_by(close_date=close_date).first()
    if not dc:
        return
    _recompute_daily_close(dc)


def _recompute_custody_account(account: CustodyAccount):
    txs = CustodyTransaction.query.filter_by(account_id=account.id).order_by(CustodyTransaction.id.asc()).all()
    running = 0.0
    for tx in txs:
        tx.balance_before_ghs = round(running, 2)
        running = round(running + float(tx.delta_ghs or 0.0), 2)
        tx.balance_after_ghs = running
    account.balance_ghs = running


def create_app(test_config=None):
    load_dotenv(BASE_DIR / ".env", override=True)
    app = Flask(__name__)
    app.config.from_object(Config)
    if test_config:
        app.config.update(test_config)

    db.init_app(app)
    app.jinja_env.filters["ghana"] = fmt_ghana

    with app.app_context():
        AVATAR_DIR.mkdir(parents=True, exist_ok=True)
        db.create_all()
        _ensure_sqlite_schema()

    def log_action(user_id, action, details=""):
        db.session.add(AuditLog(user_id=user_id, action=action, details=details))
        db.session.commit()

    def current_user():
        uid = session.get("user_id")
        if not uid:
            return None
        user = db.session.get(User, uid)
        if not user or not user.is_active or user.is_archived:
            return None
        return user

    @app.context_processor
    def inject_user():
        return {"current_user": current_user()}

    def login_required(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            user = current_user()
            if not user:
                flash("Session expired or not signed in.", "error")
                return redirect(url_for("login"))
            return fn(user, *args, **kwargs)
        return wrapper

    def owner_required(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            user = current_user()
            if not user:
                flash("Session expired or not signed in.", "error")
                return redirect(url_for("login"))
            if user.role != "owner":
                flash("Owner permission required.", "error")
                return redirect(url_for("attendance_page"))
            return fn(user, *args, **kwargs)
        return wrapper

    @app.route("/info")
    def public_info():
        return render_template("public_info.html")

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if request.method == "POST":
            email = (request.form.get("email") or "").strip().lower()
            password = request.form.get("password") or ""
            user = User.query.filter_by(email=email).first()
            if not user or not user.is_active or user.is_archived or not user.password_hash:
                flash("Invalid credentials or account disabled.", "error")
            elif not check_password_hash(user.password_hash, password):
                flash("Invalid credentials.", "error")
            else:
                session["user_id"] = user.id
                log_action(user.id, "login", f"Signed in as {user.role}")
                return redirect(url_for("overview" if user.role == "owner" else "attendance_page"))
        return render_template("login.html")

    @app.route("/logout", methods=["POST"])
    def logout():
        user = current_user()
        if user:
            log_action(user.id, "logout", "Signed out")
        session.clear()
        return redirect(url_for("login"))

    @app.route("/setup/<token>", methods=["GET", "POST"])
    def setup_account(token):
        user = User.query.filter_by(setup_token=token, is_archived=False).first()
        if not user:
            flash("Invalid or expired invite link.", "error")
            return redirect(url_for("login"))
        if request.method == "POST":
            pw = request.form.get("password") or ""
            pw2 = request.form.get("password_confirm") or ""
            if len(pw) < 6:
                flash("Password must be at least 6 characters.", "error")
            elif pw != pw2:
                flash("Passwords do not match.", "error")
            else:
                user.password_hash = generate_password_hash(pw)
                user.setup_token = None
                user.is_active = True
                db.session.commit()
                log_action(user.id, "account_setup", f"{user.email} activated account")
                flash("Account activated! You can now sign in.", "success")
                return redirect(url_for("login"))
        return render_template("setup.html", invited_user=user)

    @app.route("/reset", methods=["GET", "POST"])
    def reset_password():
        dev_token = None
        if request.method == "POST":
            action = request.form.get("action")
            if action == "request":
                email = (request.form.get("email") or "").strip().lower()
                user = User.query.filter_by(email=email, is_archived=False).first()
                if user:
                    token = secrets.token_urlsafe(24)
                    user.reset_token = token
                    db.session.commit()
                    status = send_email_notice(
                        user.email,
                        "K-Ventures Password Reset",
                        f"Hello {user.name},\\n\\nToken: {token}\\nReset URL: {Config.BASE_URL}/reset",
                    )
                    if status == "mock_sent":
                        dev_token = token
                    log_action(user.id, "password_reset_requested", f"Email: {status}")
                flash("If the account exists, a reset token has been sent.", "success")
            elif action == "complete":
                token = (request.form.get("token") or "").strip()
                new_pw = request.form.get("password") or ""
                user = User.query.filter_by(reset_token=token).first()
                if not user or len(new_pw) < 6:
                    flash("Invalid token or password shorter than 6 characters.", "error")
                else:
                    user.password_hash = generate_password_hash(new_pw)
                    user.reset_token = None
                    db.session.commit()
                    log_action(user.id, "password_reset_completed", "Password updated")
                    flash("Password updated. You can now sign in.", "success")
                    return redirect(url_for("login"))
        return render_template("reset.html", dev_token=dev_token)

    @app.route("/profile", methods=["GET", "POST"])
    @login_required
    def profile_page(user):
        if request.method == "POST":
            action = request.form.get("action")
            if action == "update_info":
                name = (request.form.get("name") or "").strip()
                email = (request.form.get("email") or "").strip().lower()
                phone = (request.form.get("phone") or "").strip()
                if name:
                    user.name = name
                if email and email != user.email:
                    if User.query.filter(User.email == email, User.id != user.id).first():
                        flash("That email is already in use.", "error")
                        return redirect(url_for("profile_page"))
                    user.email = email
                user.phone = phone

                avatar = request.files.get("avatar")
                if avatar and avatar.filename:
                    ext = Path(secure_filename(avatar.filename)).suffix.lower()
                    if ext in ALLOWED_AVATAR_EXTS:
                        fname = f"user_{user.id}_{secrets.token_hex(6)}{ext}"
                        avatar.save(AVATAR_DIR / fname)
                        user.avatar_path = f"uploads/avatars/{fname}"
                    else:
                        flash("Unsupported image format (use png, jpg, jpeg, webp, or gif).", "error")
                        return redirect(url_for("profile_page"))

                db.session.commit()
                log_action(user.id, "profile_updated", f"{user.name} <{user.email}>")
                flash("Profile updated.", "success")
            elif action == "change_password":
                old_pw = request.form.get("current_password") or ""
                new_pw = request.form.get("new_password") or ""
                if not check_password_hash(user.password_hash, old_pw):
                    flash("Current password is incorrect.", "error")
                elif len(new_pw) < 6:
                    flash("New password must be at least 6 characters.", "error")
                else:
                    user.password_hash = generate_password_hash(new_pw)
                    db.session.commit()
                    log_action(user.id, "password_changed", "Changed own password")
                    flash("Password changed successfully.", "success")
            return redirect(url_for("profile_page"))
        return render_template("profile.html", page="profile")

    @app.route("/")
    @owner_required
    def overview(user):
        closes = DailyClose.query.order_by(DailyClose.close_date.asc()).all()
        latest = closes[-1] if closes else None
        open_shifts = Attendance.query.filter_by(clock_out_at=None).count()
        debts = DebtRecord.query.all()
        today = datetime.now(Config.APP_TIMEZONE).strftime("%Y-%m-%d")
        due_debts = [d for d in debts if d.outstanding_ghs > 0 and d.due_date and d.due_date <= today]
        custody_accounts = CustodyAccount.query.all()
        custody_total = sum(a.balance_ghs for a in custody_accounts)
        tx_stats = compute_subsequent_pnl(TransactionLedger.query.all())

        trend = {
            "labels": [c.close_date for c in closes[-30:]],
            "equity": [round(c.closing_equity, 2) for c in closes[-30:]],
            "profit": [round(c.operating_result, 2) for c in closes[-30:]],
            "sub_pnl": [round(c.subsequent_pnl, 2) for c in closes[-30:]],
        }
        recent_logs = AuditLog.query.order_by(AuditLog.created_at.desc()).limit(50).all()
        summary_rows = [
            {"category": "Daily Close", "item": latest.close_date if latest else "None", "metric": f"Equity GHS {(latest.closing_equity if latest else 0):,.2f}", "status": f"Result {(latest.operating_result if latest else 0):+,.2f}"},
            {"category": "Custody", "item": f"{len(custody_accounts)} clients", "metric": f"GHS {custody_total:,.2f}", "status": "Active"},
            {"category": "Debts", "item": f"{len(due_debts)} due/overdue", "metric": f"GHS {sum(d.outstanding_ghs for d in debts):,.2f}", "status": "Alerts ready"},
            {"category": "Attendance", "item": f"{open_shifts} open shifts", "metric": f"{Attendance.query.count()} total", "status": "GMT"},
            {"category": "Sub-Tx P&L", "item": f"+{tx_stats['profit_ghs']:,.2f} / -{tx_stats['loss_ghs']:,.2f}", "metric": f"Net {tx_stats['net_pnl_ghs']:+,.2f}", "status": "Synced"},
        ]
        return render_template(
            "overview.html",
            page="overview",
            latest=latest,
            open_shifts=open_shifts,
            due_debts_count=len(due_debts),
            custody_total=custody_total,
            tx_stats=tx_stats,
            trend=trend,
            summary_rows=summary_rows,
            recent_closes=list(reversed(closes[-15:])),
            recent_logs=recent_logs,
        )

    # --- CSV Exports ---
    @app.route("/exports/closings.csv")
    @owner_required
    def export_closings_csv(user):
        closes = DailyClose.query.order_by(DailyClose.close_date.desc()).all()
        out = io.StringIO()
        w = csv.writer(out)
        w.writerow(["Date", "Opening Equity", "Physical Cash", "Bank Cash", "Wallets", "Receivables", "Payables", "Contributions", "Withdrawals", "Subsequent P&L", "Closing Equity", "Operating Result", "Report Email", "Notes"])
        for c in closes:
            w.writerow([c.close_date, c.opening_equity, c.physical_cash, c.bank_cash, c.wallet_total, c.receivables, c.payables, c.owner_contributions, c.owner_withdrawals, c.subsequent_pnl, c.closing_equity, c.operating_result, c.report_email_summary, c.notes])
        return Response(out.getvalue(), mimetype="text/csv", headers={"Content-Disposition": "attachment; filename=kventures_closings.csv"})

    @app.route("/exports/attendance.csv")
    @owner_required
    def export_attendance_csv(user):
        rows = Attendance.query.order_by(Attendance.clock_in_at.desc()).all()
        out = io.StringIO()
        w = csv.writer(out)
        w.writerow(["Employee", "Clock In (GMT)", "Clock Out (GMT)", "Latitude", "Longitude", "Notes"])
        for r in rows:
            w.writerow([r.user.name if r.user else "", fmt_ghana(r.clock_in_at), fmt_ghana(r.clock_out_at), r.latitude or "", r.longitude or "", r.notes])
        return Response(out.getvalue(), mimetype="text/csv", headers={"Content-Disposition": "attachment; filename=kventures_attendance.csv"})

    @app.route("/exports/payroll.csv")
    @owner_required
    def export_payroll_csv(user):
        rows = PayrollRecord.query.order_by(PayrollRecord.recorded_at.desc()).all()
        out = io.StringIO()
        w = csv.writer(out)
        w.writerow(["Employee", "Month", "Amount (GHS)", "Status", "Reference", "Email Notice", "SMS Notice", "Recorded At"])
        for r in rows:
            w.writerow([r.user.name if r.user else "", r.month, r.amount_ghs, r.status, r.payment_reference, r.email_notice_status, r.sms_notice_status, fmt_ghana(r.recorded_at)])
        return Response(out.getvalue(), mimetype="text/csv", headers={"Content-Disposition": "attachment; filename=kventures_payroll.csv"})

    @app.route("/exports/debts.csv")
    @owner_required
    def export_debts_csv(user):
        rows = DebtRecord.query.order_by(DebtRecord.created_at.desc()).all()
        out = io.StringIO()
        w = csv.writer(out)
        w.writerow(["Counterparty", "Email", "Phone", "Due Date", "Direction", "Money Pool", "Principal (GHS)", "Repaid (GHS)", "Outstanding (GHS)", "Last Reminder", "Notes"])
        for d in rows:
            w.writerow([d.counterparty, d.contact_email, d.contact_phone, d.due_date, d.direction, d.money_pool, d.principal_ghs, d.repaid_ghs, d.outstanding_ghs, d.last_reminder_status, d.notes])
        return Response(out.getvalue(), mimetype="text/csv", headers={"Content-Disposition": "attachment; filename=kventures_debts.csv"})

    @app.route("/exports/transactions.csv")
    @owner_required
    def export_transactions_csv(user):
        rows = TransactionLedger.query.order_by(TransactionLedger.created_at.desc()).all()
        out = io.StringIO()
        w = csv.writer(out)
        w.writerow(["Date", "Type", "Money Pool", "P&L Impact (GHS)", "Counterparty", "Reference", "Notes"])
        for t in rows:
            w.writerow([t.tx_date, t.tx_type, t.money_pool, t.amount_ghs, t.counterparty, t.reference, t.notes])
        return Response(out.getvalue(), mimetype="text/csv", headers={"Content-Disposition": "attachment; filename=kventures_transactions.csv"})

    @app.route("/exports/custody.csv")
    @owner_required
    def export_custody_csv(user):
        rows = CustodyAccount.query.order_by(CustodyAccount.id.desc()).all()
        out = io.StringIO()
        w = csv.writer(out)
        w.writerow(["Client", "Email", "Phone", "Balance (GHS)", "Notes"])
        for a in rows:
            w.writerow([a.client_name, a.email, a.phone, a.balance_ghs, a.notes])
        return Response(out.getvalue(), mimetype="text/csv", headers={"Content-Disposition": "attachment; filename=kventures_custody.csv"})

    # --- Daily Close ---
    @app.route("/daily-close", methods=["GET", "POST"])
    @owner_required
    def daily_close_page(user):
        if request.method == "POST":
            action = request.form.get("action")
            if action == "add_wallet":
                name = (request.form.get("name") or "").strip()
                if name:
                    db.session.add(Wallet(
                        name=name,
                        provider=(request.form.get("provider") or "").strip(),
                        phone_number=(request.form.get("phone_number") or "").strip(),
                    ))
                    db.session.commit()
                    log_action(user.id, "wallet_added", name)
                    flash("Wallet field added.", "success")
            elif action == "edit_wallet":
                w = db.session.get(Wallet, int(request.form.get("wallet_id", 0)))
                if w:
                    old_name = w.name
                    w.name = (request.form.get("name") or w.name).strip()
                    w.provider = (request.form.get("provider") or "").strip()
                    w.phone_number = (request.form.get("phone_number") or "").strip()
                    db.session.commit()
                    log_action(user.id, "wallet_edited", f"{old_name} -> {w.name}")
                    flash("Wallet field updated.", "success")
            elif action == "archive_wallet":
                w = db.session.get(Wallet, int(request.form.get("wallet_id", 0)))
                if w:
                    w.is_archived = True
                    db.session.commit()
                    log_action(user.id, "wallet_archived", w.name)
                    flash("Wallet archived.", "success")
            elif action == "resend_report":
                dc = db.session.get(DailyClose, int(request.form.get("close_id", 0)))
                if dc:
                    staff = User.query.filter_by(role="employee", is_active=True, is_archived=False).all()
                    res = broadcast_daily_close_report(dc, staff)
                    dc.report_email_summary = res["summary"]
                    db.session.commit()
                    log_action(user.id, "daily_report_resent", f"{dc.close_date}: {res['summary']}")
                    flash(f"Report sent: {res['summary']}", "success")
            elif action == "set_field":
                dc = db.session.get(DailyClose, int(request.form.get("close_id", 0)))
                field_name = (request.form.get("field_name") or "").strip()
                raw_val = (request.form.get("field_value") or "").strip()
                if dc and field_name in DAILY_CLOSE_NUMERIC_FIELDS:
                    val = float(raw_val or 0.0)
                    setattr(dc, field_name, val)
                    _recompute_daily_close(dc)
                    db.session.commit()
                    log_action(user.id, "daily_field_set", f"{dc.close_date} {field_name}={val:,.2f}")
                    flash(f"Updated {DAILY_CLOSE_NUMERIC_FIELDS[field_name]} to GHS {val:,.2f}.", "success")
                elif dc and field_name == "notes":
                    dc.notes = raw_val
                    db.session.commit()
                    log_action(user.id, "daily_field_set", f"{dc.close_date} notes updated")
                    flash("Updated Notes field.", "success")
                else:
                    flash("Unknown daily record field.", "error")
            elif action == "clear_field":
                dc = db.session.get(DailyClose, int(request.form.get("close_id", 0)))
                field_name = (request.form.get("field_name") or "").strip()
                if dc and field_name in DAILY_CLOSE_NUMERIC_FIELDS:
                    setattr(dc, field_name, 0.0)
                    _recompute_daily_close(dc)
                    db.session.commit()
                    log_action(user.id, "daily_field_cleared", f"{dc.close_date} {field_name} -> 0.0")
                    flash(f"Cleared {DAILY_CLOSE_NUMERIC_FIELDS[field_name]} to 0.00.", "success")
                elif dc and field_name == "notes":
                    dc.notes = ""
                    db.session.commit()
                    log_action(user.id, "daily_field_cleared", f"{dc.close_date} notes cleared")
                    flash("Cleared Notes field.", "success")
                else:
                    flash("Unknown daily record field.", "error")
            elif action == "upsert_wallet_field":
                dc = db.session.get(DailyClose, int(request.form.get("close_id", 0)))
                w_name = (request.form.get("wallet_name") or "").strip()
                bal = float(request.form.get("balance") or 0.0)
                wallet_id_raw = (request.form.get("wallet_id") or "").strip()
                if dc and w_name:
                    wb = DailyCloseWallet.query.filter_by(daily_close_id=dc.id, wallet_name_snapshot=w_name).first()
                    if wb:
                        wb.balance = bal
                    else:
                        wid = int(wallet_id_raw) if wallet_id_raw.isdigit() else None
                        db.session.add(DailyCloseWallet(daily_close_id=dc.id, wallet_id=wid, wallet_name_snapshot=w_name, balance=bal))
                    db.session.flush()
                    _recompute_daily_close(dc)
                    db.session.commit()
                    log_action(user.id, "daily_wallet_field_upserted", f"{dc.close_date} {w_name}={bal:,.2f}")
                    flash(f"Saved wallet field {w_name} (GHS {bal:,.2f}).", "success")
            elif action == "delete_wallet_field":
                wb = db.session.get(DailyCloseWallet, int(request.form.get("dc_wallet_id", 0)))
                if wb:
                    dc = db.session.get(DailyClose, wb.daily_close_id)
                    w_name = wb.wallet_name_snapshot
                    db.session.delete(wb)
                    db.session.flush()
                    if dc:
                        _recompute_daily_close(dc)
                    db.session.commit()
                    log_action(user.id, "daily_wallet_field_deleted", f"{dc.close_date if dc else ''} {w_name}")
                    flash(f"Removed wallet field {w_name}.", "success")
            elif action == "edit_close":
                dc = db.session.get(DailyClose, int(request.form.get("close_id", 0)))
                if dc:
                    dc.opening_equity = float(request.form.get("opening_equity") or 0.0)
                    dc.physical_cash = float(request.form.get("physical_cash") or 0.0)
                    dc.bank_cash = float(request.form.get("bank_cash") or 0.0)
                    dc.receivables = float(request.form.get("receivables") or 0.0)
                    dc.payables = float(request.form.get("payables") or 0.0)
                    dc.owner_contributions = float(request.form.get("owner_contributions") or 0.0)
                    dc.owner_withdrawals = float(request.form.get("owner_withdrawals") or 0.0)
                    dc.notes = (request.form.get("notes") or "").strip()
                    for wb in dc.wallet_balances:
                        key = f"dc_wallet_{wb.id}"
                        if key in request.form:
                            wb.balance = float(request.form.get(key) or 0.0)
                    _recompute_daily_close(dc)
                    db.session.commit()
                    log_action(user.id, "daily_close_edited", dc.close_date)
                    flash(f"Updated close for {dc.close_date}.", "success")
            elif action == "delete_close":
                dc = db.session.get(DailyClose, int(request.form.get("close_id", 0)))
                if dc:
                    d_str = dc.close_date
                    db.session.delete(dc)
                    db.session.commit()
                    log_action(user.id, "daily_close_deleted", d_str)
                    flash(f"Deleted close for {d_str}.", "success")
            elif action == "save_close":
                close_date = request.form.get("close_date") or datetime.now(Config.APP_TIMEZONE).strftime("%Y-%m-%d")
                if DailyClose.query.filter_by(close_date=close_date).first():
                    flash(f"Close for {close_date} already exists.", "error")
                else:
                    prev = DailyClose.query.filter(DailyClose.close_date < close_date).order_by(DailyClose.close_date.desc()).first()
                    opening = float(request.form.get("opening_equity") or (prev.closing_equity if prev else 0.0))
                    phys = float(request.form.get("physical_cash") or 0.0)
                    bank = float(request.form.get("bank_cash") or 0.0)
                    rec = float(request.form.get("receivables") or 0.0)
                    pay = float(request.form.get("payables") or 0.0)
                    contrib = float(request.form.get("owner_contributions") or 0.0)
                    withdraw = float(request.form.get("owner_withdrawals") or 0.0)

                    active_wallets = Wallet.query.filter_by(is_archived=False).all()
                    wallet_items = [(w, float(request.form.get(f"wallet_{w.id}") or 0.0)) for w in active_wallets]
                    w_total = sum(b for _, b in wallet_items)
                    sub_pnl = compute_subsequent_pnl(TransactionLedger.query.filter_by(tx_date=close_date).all())["net_pnl_ghs"]
                    m = compute_daily_close_metrics(opening, phys, bank, w_total, rec, pay, contrib, withdraw, subsequent_pnl=sub_pnl)

                    dc = DailyClose(
                        close_date=close_date, opening_equity=opening, physical_cash=phys, bank_cash=bank,
                        wallet_total=w_total, receivables=rec, payables=pay,
                        owner_contributions=contrib, owner_withdrawals=withdraw,
                        subsequent_pnl=sub_pnl, closing_equity=m["closing_equity"],
                        operating_result=m["operating_result"],
                        notes=request.form.get("notes", ""), created_by_id=user.id,
                    )
                    db.session.add(dc)
                    db.session.flush()
                    for w, bal in wallet_items:
                        db.session.add(DailyCloseWallet(daily_close_id=dc.id, wallet_id=w.id, wallet_name_snapshot=w.name, balance=bal))

                    staff = User.query.filter_by(role="employee", is_active=True, is_archived=False).all()
                    email_res = broadcast_daily_close_report(dc, staff)
                    dc.report_email_summary = email_res["summary"]
                    db.session.commit()
                    log_action(user.id, "daily_close_saved", f"{close_date} | Email {email_res['summary']}")
                    flash(f"Saved close for {close_date}. Report: {email_res['summary']}", "success")
            return redirect(url_for("daily_close_page"))

        wallets = Wallet.query.filter_by(is_archived=False).order_by(Wallet.id.asc()).all()
        closings = DailyClose.query.order_by(DailyClose.close_date.desc()).all()
        default_opening = closings[0].closing_equity if closings else 0.0
        today = datetime.now(Config.APP_TIMEZONE).strftime("%Y-%m-%d")
        return render_template(
            "daily_close.html",
            page="daily_close",
            wallets=wallets,
            closings=closings,
            default_opening=default_opening,
            today=today,
            numeric_fields=DAILY_CLOSE_NUMERIC_FIELDS,
        )

    # --- Subsequent Transactions ---
    @app.route("/transactions", methods=["GET", "POST"])
    @owner_required
    def transactions_page(user):
        today = datetime.now(Config.APP_TIMEZONE).strftime("%Y-%m-%d")
        if request.method == "POST":
            action = request.form.get("action") or "add"
            if action == "edit":
                tx = db.session.get(TransactionLedger, int(request.form.get("tx_id", 0)))
                if tx:
                    old_date = tx.tx_date
                    tx.tx_date = request.form.get("tx_date") or tx.tx_date
                    tx.tx_type = request.form.get("tx_type", tx.tx_type)
                    pool = request.form.get("money_pool", tx.money_pool)
                    tx.money_pool = pool if pool in {"reserve", "active"} else "active"
                    tx.amount_ghs = float(request.form.get("amount_ghs") or 0.0)
                    tx.counterparty = (request.form.get("counterparty") or "").strip()
                    tx.reference = (request.form.get("reference") or "").strip()
                    tx.notes = (request.form.get("notes") or "").strip()
                    db.session.flush()
                    _sync_daily_close_sub_pnl(old_date)
                    _sync_daily_close_sub_pnl(tx.tx_date)
                    db.session.commit()
                    log_action(user.id, "transaction_edited", f"#{tx.id} {tx.tx_date} GHS {tx.amount_ghs:+,.2f}")
                    flash("Transaction updated.", "success")
            elif action == "delete":
                tx = db.session.get(TransactionLedger, int(request.form.get("tx_id", 0)))
                if tx:
                    d_str = tx.tx_date
                    tid = tx.id
                    db.session.delete(tx)
                    db.session.flush()
                    _sync_daily_close_sub_pnl(d_str)
                    db.session.commit()
                    log_action(user.id, "transaction_deleted", f"#{tid} ({d_str})")
                    flash("Transaction deleted.", "success")
            else:
                tx_date = request.form.get("tx_date") or today
                tx_type = request.form.get("tx_type", "commission")
                pool = request.form.get("money_pool", "active")
                money_pool = pool if pool in {"reserve", "active"} else "active"
                amount = float(request.form.get("amount_ghs") or 0.0)
                tx = TransactionLedger(
                    tx_date=tx_date, tx_type=tx_type, money_pool=money_pool,
                    amount_ghs=amount,
                    counterparty=(request.form.get("counterparty") or "").strip(),
                    reference=(request.form.get("reference") or "").strip(),
                    notes=(request.form.get("notes") or "").strip(),
                    created_by_id=user.id,
                )
                db.session.add(tx)
                db.session.flush()
                _sync_daily_close_sub_pnl(tx_date)
                db.session.commit()
                log_action(user.id, "transaction_logged", f"{tx_date} {tx_type} [{money_pool}] GHS {amount:+,.2f}")
                flash(f"Logged {tx_type} ({money_pool}) GHS {amount:+,.2f}.", "success")
            return redirect(url_for("transactions_page"))

        txs = TransactionLedger.query.order_by(TransactionLedger.created_at.desc()).limit(200).all()
        stats = compute_subsequent_pnl(txs)
        return render_template("transactions.html", page="transactions", txs=txs, stats=stats, today=today)

    # --- Attendance ---
    @app.route("/attendance", methods=["GET", "POST"])
    @login_required
    def attendance_page(user):
        if request.method == "POST":
            action = request.form.get("action")
            if action == "clock_in":
                if Attendance.query.filter_by(user_id=user.id, clock_out_at=None).first():
                    flash("You already have an open shift.", "error")
                else:
                    lat = request.form.get("latitude")
                    lng = request.form.get("longitude")
                    db.session.add(Attendance(user_id=user.id, latitude=float(lat) if lat else None, longitude=float(lng) if lng else None, notes=request.form.get("notes", "")))
                    db.session.commit()
                    log_action(user.id, "clock_in", "Shift started")
                    flash("Clocked in.", "success")
            elif action == "clock_out":
                rec = Attendance.query.filter_by(user_id=user.id, clock_out_at=None).first()
                if not rec:
                    flash("No open shift found.", "error")
                else:
                    rec.clock_out_at = datetime.now(Config.APP_TIMEZONE)
                    db.session.commit()
                    log_action(user.id, "clock_out", "Shift ended")
                    flash("Clocked out.", "success")
            elif action == "edit_record" and user.role == "owner":
                rec = db.session.get(Attendance, int(request.form.get("att_id", 0)))
                if rec:
                    rec.notes = (request.form.get("notes") or "").strip()
                    if request.form.get("close_now") == "1" and not rec.clock_out_at:
                        rec.clock_out_at = datetime.now(Config.APP_TIMEZONE)
                    db.session.commit()
                    log_action(user.id, "attendance_edited", f"#{rec.id}")
                    flash("Attendance record updated.", "success")
            elif action == "delete_record" and user.role == "owner":
                rec = db.session.get(Attendance, int(request.form.get("att_id", 0)))
                if rec:
                    aid = rec.id
                    db.session.delete(rec)
                    db.session.commit()
                    log_action(user.id, "attendance_deleted", f"#{aid}")
                    flash("Attendance record deleted.", "success")
            return redirect(url_for("attendance_page"))

        if user.role == "owner":
            records = Attendance.query.order_by(Attendance.clock_in_at.desc()).limit(100).all()
        else:
            records = Attendance.query.filter_by(user_id=user.id).order_by(Attendance.clock_in_at.desc()).limit(50).all()
        has_open = Attendance.query.filter_by(user_id=user.id, clock_out_at=None).first() is not None
        return render_template("attendance.html", page="attendance", records=records, has_open=has_open)

    # --- Employees ---
    @app.route("/employees", methods=["GET", "POST"])
    @owner_required
    def employees_page(user):
        if request.method == "POST":
            action = request.form.get("action")
            if action == "invite":
                name = (request.form.get("name") or "").strip()
                email = (request.form.get("email") or "").strip().lower()
                if not name or not email:
                    flash("Name and email are required.", "error")
                elif User.query.filter_by(email=email).first():
                    flash("Email already exists.", "error")
                else:
                    token = secrets.token_urlsafe(24)
                    db.session.add(User(name=name, email=email, phone=request.form.get("phone", ""), role="employee", setup_token=token))
                    db.session.commit()
                    setup_url = f"{Config.BASE_URL}/setup/{token}"
                    em_status = send_email_notice(email, "You're invited to K-Ventures", f"Hello {name},\\n\\nActivate here:\\n{setup_url}\\n")
                    log_action(user.id, "employee_invited", f"{email} ({em_status})")
                    flash(f"Invited {name}. Email status: {em_status}. Setup URL: {setup_url}", "success")
            elif action == "toggle":
                emp = db.session.get(User, int(request.form.get("emp_id", 0)))
                if emp and emp.id != user.id:
                    emp.is_active = not emp.is_active
                    db.session.commit()
                    log_action(user.id, "employee_toggled", f"{emp.email} active={emp.is_active}")
                    flash(f"Updated access for {emp.name}.", "success")
            elif action == "edit":
                emp = db.session.get(User, int(request.form.get("emp_id", 0)))
                if emp:
                    emp.name = (request.form.get("name") or emp.name).strip()
                    emp.phone = (request.form.get("phone") or "").strip()
                    role = request.form.get("role", emp.role)
                    if emp.id != user.id and role in {"owner", "employee"}:
                        emp.role = role
                    db.session.commit()
                    log_action(user.id, "employee_edited", emp.email)
                    flash(f"Updated {emp.name}.", "success")
            elif action == "delete":
                emp = db.session.get(User, int(request.form.get("emp_id", 0)))
                if emp and emp.id != user.id:
                    email = emp.email
                    emp_id = emp.id
                    db.session.execute(
                        db.text("DELETE FROM attendance WHERE user_id = :uid"),
                        {"uid": emp_id},
                    )
                    db.session.execute(
                        db.text("DELETE FROM payroll_records WHERE user_id = :uid"),
                        {"uid": emp_id},
                    )
                    db.session.execute(
                        db.text("UPDATE daily_closes SET created_by_id = NULL WHERE created_by_id = :uid"),
                        {"uid": emp_id},
                    )
                    db.session.execute(
                        db.text("UPDATE custody_transactions SET created_by_id = NULL WHERE created_by_id = :uid"),
                        {"uid": emp_id},
                    )
                    db.session.execute(
                        db.text("UPDATE transaction_ledger SET created_by_id = NULL WHERE created_by_id = :uid"),
                        {"uid": emp_id},
                    )
                    db.session.execute(
                        db.text("DELETE FROM audit_logs WHERE user_id = :uid"),
                        {"uid": emp_id},
                    )
                    db.session.flush()
                    db.session.delete(emp)
                    db.session.commit()
                    log_action(user.id, "employee_deleted", email)
                    flash(f"Deleted {email}.", "success")
            return redirect(url_for("employees_page"))

        employees = User.query.order_by(User.id.asc()).all()
        return render_template("employees.html", page="employees", employees=employees)

    # --- Payroll ---
    @app.route("/payroll", methods=["GET", "POST"])
    @owner_required
    def payroll_page(user):
        if request.method == "POST":
            action = request.form.get("action") or "create"
            if action == "edit":
                rec = db.session.get(PayrollRecord, int(request.form.get("pay_id", 0)))
                if rec:
                    rec.month = (request.form.get("month") or rec.month).strip()
                    rec.amount_ghs = float(request.form.get("amount_ghs") or rec.amount_ghs)
                    rec.status = request.form.get("status", rec.status)
                    rec.payment_reference = (request.form.get("payment_reference") or "").strip()
                    db.session.commit()
                    log_action(user.id, "payroll_edited", f"#{rec.id}")
                    flash("Payroll record updated.", "success")
            elif action == "delete":
                rec = db.session.get(PayrollRecord, int(request.form.get("pay_id", 0)))
                if rec:
                    pid = rec.id
                    db.session.delete(rec)
                    db.session.commit()
                    log_action(user.id, "payroll_deleted", f"#{pid}")
                    flash("Payroll record deleted.", "success")
            else:
                emp = db.session.get(User, int(request.form.get("user_id", 0)))
                if emp:
                    month = request.form.get("month") or datetime.now(Config.APP_TIMEZONE).strftime("%Y-%m")
                    amount = float(request.form.get("amount_ghs") or 0.0)
                    status = request.form.get("status", "paid")
                    ref = request.form.get("payment_reference", "")
                    em = send_email_notice(emp.email, f"K-Ventures Salary Notice — {month}", f"Hello {emp.name},\\n\\nSalary {month}: GHS {amount:,.2f} ({status}). Ref: {ref or 'N/A'}")
                    sm = send_sms_notice(emp.phone, f"K-Ventures salary {month}: GHS {amount:,.2f} ({status}). Ref: {ref or 'N/A'}")
                    db.session.add(PayrollRecord(user_id=emp.id, month=month, amount_ghs=amount, status=status, payment_reference=ref, email_notice_status=em, sms_notice_status=sm))
                    db.session.commit()
                    log_action(user.id, "payroll_recorded", f"{emp.name} {month} GHS {amount:,.2f}")
                    flash(f"Recorded payroll. Email: {em}, SMS: {sm}.", "success")
            return redirect(url_for("payroll_page"))

        employees = User.query.filter_by(role="employee", is_archived=False).all()
        records = PayrollRecord.query.order_by(PayrollRecord.recorded_at.desc()).all()
        return render_template("payroll.html", page="payroll", employees=employees, records=records)

    # --- Debts & Due-Date Reminders ---
    @app.route("/debts", methods=["GET", "POST"])
    @owner_required
    def debts_page(user):
        today = datetime.now(Config.APP_TIMEZONE).strftime("%Y-%m-%d")
        if request.method == "POST":
            action = request.form.get("action")
            if action == "add":
                cp = (request.form.get("counterparty") or "").strip()
                amt = float(request.form.get("principal_ghs") or 0.0)
                pool = request.form.get("money_pool", "active")
                db.session.add(DebtRecord(
                    counterparty=cp,
                    contact_email=(request.form.get("contact_email") or "").strip().lower(),
                    contact_phone=(request.form.get("contact_phone") or "").strip(),
                    due_date=(request.form.get("due_date") or "").strip(),
                    direction=request.form.get("direction", "receivable"),
                    money_pool=pool if pool in {"reserve", "active"} else "active",
                    principal_ghs=amt,
                    notes=(request.form.get("notes") or "").strip(),
                ))
                db.session.commit()
                log_action(user.id, "debt_added", f"{cp} GHS {amt:,.2f}")
                flash("Debt record saved.", "success")
            elif action == "edit":
                d = db.session.get(DebtRecord, int(request.form.get("debt_id", 0)))
                if d:
                    d.counterparty = (request.form.get("counterparty") or d.counterparty).strip()
                    d.contact_email = (request.form.get("contact_email") or "").strip().lower()
                    d.contact_phone = (request.form.get("contact_phone") or "").strip()
                    d.due_date = (request.form.get("due_date") or "").strip()
                    d.direction = request.form.get("direction", d.direction)
                    pool = request.form.get("money_pool", d.money_pool)
                    d.money_pool = pool if pool in {"reserve", "active"} else "active"
                    d.principal_ghs = float(request.form.get("principal_ghs") or d.principal_ghs)
                    d.notes = (request.form.get("notes") or "").strip()
                    db.session.commit()
                    log_action(user.id, "debt_edited", d.counterparty)
                    flash("Debt record updated.", "success")
            elif action == "delete":
                d = db.session.get(DebtRecord, int(request.form.get("debt_id", 0)))
                if d:
                    cp = d.counterparty
                    db.session.delete(d)
                    db.session.commit()
                    log_action(user.id, "debt_deleted", cp)
                    flash("Debt record deleted.", "success")
            elif action == "remind":
                d = db.session.get(DebtRecord, int(request.form.get("debt_id", 0)))
                channel = request.form.get("channel", "both")
                if d:
                    res = send_debt_reminder(d, channel=channel)
                    d.last_reminder_status = f"{today}: {res}"
                    db.session.commit()
                    log_action(user.id, "debt_reminder_sent", f"{d.counterparty}: {res}")
                    flash(f"Reminder to {d.counterparty}: {res}", "success")
            elif action == "remind_due":
                due_list = [d for d in DebtRecord.query.all() if d.outstanding_ghs > 0 and d.due_date and d.due_date <= today]
                sent_count = 0
                for d in due_list:
                    res = send_debt_reminder(d, channel="both")
                    d.last_reminder_status = f"{today}: {res}"
                    sent_count += 1
                db.session.commit()
                log_action(user.id, "debt_due_reminders", f"Sent {sent_count} due/overdue reminders")
                flash(f"Sent due/overdue reminders for {sent_count} account(s).", "success")
            elif action == "repay":
                d = db.session.get(DebtRecord, int(request.form.get("debt_id", 0)))
                amt = float(request.form.get("amount_ghs") or 0.0)
                ref = (request.form.get("reference") or "").strip()
                pool = request.form.get("money_pool") or (d.money_pool if d else "active")
                if d and 0 < amt <= d.outstanding_ghs:
                    d.repaid_ghs = round(d.repaid_ghs + amt, 2)
                    rem = d.outstanding_ghs
                    db.session.add(DebtRepayment(debt_id=d.id, amount_ghs=amt, balance_after_ghs=rem, money_pool=pool if pool in {"reserve", "active"} else "active", reference=ref))
                    db.session.add(TransactionLedger(tx_date=today, tx_type="debt_repayment", money_pool=pool if pool in {"reserve", "active"} else "active", amount_ghs=0.0, counterparty=d.counterparty, reference=ref, notes=f"Paid GHS {amt:,.2f} (Balance: GHS {rem:,.2f})", debt_id=d.id, created_by_id=user.id))
                    db.session.commit()
                    log_action(user.id, "debt_repaid", f"{d.counterparty}: GHS {amt:,.2f}")
                    flash(f"Paid GHS {amt:,.2f}. Remaining: GHS {rem:,.2f}.", "success")
                else:
                    flash("Invalid repayment amount.", "error")
            elif action == "delete_repayment":
                rp = db.session.get(DebtRepayment, int(request.form.get("repayment_id", 0)))
                if rp:
                    d = db.session.get(DebtRecord, rp.debt_id)
                    rid = rp.id
                    db.session.delete(rp)
                    db.session.flush()
                    if d:
                        d.repaid_ghs = round(sum(x.amount_ghs for x in d.repayments), 2)
                    db.session.commit()
                    log_action(user.id, "repayment_deleted", f"#{rid}")
                    flash("Repayment deleted.", "success")
            return redirect(url_for("debts_page"))

        debts = DebtRecord.query.order_by(DebtRecord.created_at.desc()).all()
        active_total = sum(d.outstanding_ghs for d in debts if d.money_pool == "active")
        reserve_total = sum(d.outstanding_ghs for d in debts if d.money_pool == "reserve")
        due_count = sum(1 for d in debts if d.outstanding_ghs > 0 and d.due_date and d.due_date <= today)
        return render_template("debts.html", page="debts", debts=debts, active_total=active_total, reserve_total=reserve_total, due_count=due_count, today=today)

    # --- Client Custody & Automatic Balance Alerts ---
    @app.route("/custody", methods=["GET", "POST"])
    @owner_required
    def custody_page(user):
        tz = Config.APP_TIMEZONE
        today = datetime.now(tz).strftime("%Y-%m-%d")
        now_stamp = datetime.now(tz).strftime("%Y-%m-%d %H:%M:%S")
        if request.method == "POST":
            action = request.form.get("action")
            if action == "add_account":
                name = (request.form.get("client_name") or "").strip()
                if name:
                    acc = CustodyAccount(
                        client_name=name,
                        email=(request.form.get("email") or "").strip().lower(),
                        phone=(request.form.get("phone") or "").strip(),
                        notes=(request.form.get("notes") or "").strip(),
                    )
                    db.session.add(acc)
                    db.session.flush()
                    opening = float(request.form.get("opening_balance") or 0.0)
                    if opening != 0.0:
                        tx = CustodyTransaction(
                            account_id=acc.id, tx_date=today, tx_type="deposit",
                            delta_ghs=opening, balance_before_ghs=0.0, balance_after_ghs=opening,
                            reference="OPENING", notes="Opening custody deposit",
                            recipient_timestamp=now_stamp, created_by_id=user.id,
                        )
                        acc.balance_ghs = opening
                        tx.alert_status = send_custody_balance_alert(acc, "deposit", opening, 0.0, opening, "OPENING")
                        db.session.add(tx)
                    db.session.commit()
                    log_action(user.id, "custody_account_added", name)
                    flash(f"Added custody client {name}.", "success")
            elif action == "edit_account":
                acc = db.session.get(CustodyAccount, int(request.form.get("account_id", 0)))
                if acc:
                    acc.client_name = (request.form.get("client_name") or acc.client_name).strip()
                    acc.email = (request.form.get("email") or "").strip().lower()
                    acc.phone = (request.form.get("phone") or "").strip()
                    acc.notes = (request.form.get("notes") or "").strip()
                    db.session.commit()
                    log_action(user.id, "custody_account_edited", acc.client_name)
                    flash("Client details updated.", "success")
            elif action == "delete_account":
                acc = db.session.get(CustodyAccount, int(request.form.get("account_id", 0)))
                if acc:
                    cname = acc.client_name
                    db.session.delete(acc)
                    db.session.commit()
                    log_action(user.id, "custody_account_deleted", cname)
                    flash("Client custody account deleted.", "success")
            elif action == "tx":
                acc = db.session.get(CustodyAccount, int(request.form.get("account_id", 0)))
                tx_type = request.form.get("tx_type", "deposit")
                amt = abs(float(request.form.get("amount_ghs") or 0.0))
                delta = -amt if tx_type in {"withdrawal", "fee"} else amt
                if tx_type == "adjustment":
                    delta = float(request.form.get("amount_ghs") or 0.0)
                if acc and delta != 0.0:
                    before = acc.balance_ghs
                    after = round(before + delta, 2)
                    ref = (request.form.get("reference") or "").strip()
                    r_name = (request.form.get("recipient_name") or "").strip()
                    r_contact = (request.form.get("recipient_contact") or "").strip().lower()
                    r_phone = (request.form.get("recipient_phone") or "").strip()
                    r_stamp = (request.form.get("recipient_timestamp") or now_stamp).strip()
                    cash_taken = request.form.get("cash_taken") == "1"
                    cash_taken_at = now_stamp if cash_taken else ""
                    r_summary = " | ".join([p for p in [r_name, r_contact, r_phone, r_stamp] if p])

                    alert_res = send_custody_balance_alert(
                        acc, tx_type, delta, before, after, ref,
                        recipient_info=r_summary, cash_taken=cash_taken,
                    )
                    tx = CustodyTransaction(
                        account_id=acc.id, tx_date=request.form.get("tx_date") or today,
                        tx_type=tx_type, delta_ghs=delta, balance_before_ghs=before,
                        balance_after_ghs=after, reference=ref,
                        notes=(request.form.get("notes") or "").strip(),
                        recipient_name=r_name, recipient_contact=r_contact,
                        recipient_phone=r_phone, recipient_timestamp=r_stamp,
                        cash_taken=cash_taken, cash_taken_at=cash_taken_at,
                        alert_status=alert_res, created_by_id=user.id,
                    )
                    acc.balance_ghs = after
                    db.session.add(tx)
                    db.session.commit()
                    log_action(user.id, "custody_tx_alert", f"{acc.client_name} {delta:+,.2f} -> {alert_res}")
                    flash(f"Updated {acc.client_name} balance to GHS {after:,.2f}. Alert: {alert_res}", "success")
            elif action == "delete_tx":
                tx = db.session.get(CustodyTransaction, int(request.form.get("tx_id", 0)))
                if tx:
                    acc = db.session.get(CustodyAccount, tx.account_id)
                    tid = tx.id
                    db.session.delete(tx)
                    db.session.flush()
                    if acc:
                        _recompute_custody_account(acc)
                    db.session.commit()
                    log_action(user.id, "custody_tx_deleted", f"#{tid}")
                    flash("Custody transaction deleted & balance recalculated.", "success")
            return redirect(url_for("custody_page"))

        accounts = CustodyAccount.query.order_by(CustodyAccount.client_name.asc()).all()
        total_custody = sum(a.balance_ghs for a in accounts)
        return render_template("custody.html", page="custody", accounts=accounts, total_custody=total_custody, today=today, now_stamp=now_stamp)

    # --- Settings ---
    @app.route("/settings", methods=["GET", "POST"])
    @owner_required
    def settings_page(user):
        if request.method == "POST":
            action = request.form.get("action")
            if action == "test_email":
                target = (request.form.get("test_email") or user.email).strip()
                status = send_email_notice(target, "K-Ventures Email Test", "This is a test email from K-Ventures.")
                log_action(user.id, "email_test", f"To {target}: {status}")
                flash(f"Test email to {target}: {status}", "success" if status.startswith("sent") else "error")
            elif action == "test_sms":
                phone = (request.form.get("test_phone") or user.phone).strip()
                status = send_sms_notice(phone, "K-Ventures SMS test message.")
                log_action(user.id, "sms_test", f"To {phone}: {status}")
                flash(f"Test SMS to {phone}: {status}", "success" if status.startswith("sent") else "error")
            return redirect(url_for("settings_page"))

        status = get_integration_status()
        return render_template("settings.html", page="settings", status=status)

    # --- Audit Log ---
    @app.route("/audit", methods=["GET", "POST"])
    @owner_required
    def audit_page(user):
        if request.method == "POST" and request.form.get("action") == "delete_log":
            entry = db.session.get(AuditLog, int(request.form.get("log_id", 0)))
            if entry:
                db.session.delete(entry)
                db.session.commit()
                flash("Audit log entry deleted.", "success")
            return redirect(url_for("audit_page"))

        logs = AuditLog.query.order_by(AuditLog.created_at.desc()).limit(200).all()
        return render_template("audit.html", page="audit", logs=logs)

    return app


if __name__ == "__main__":
    create_app().run(debug=True, port=5000)
""",
    "seed.py": """from werkzeug.security import generate_password_hash
from app import create_app
from models import CustodyAccount, CustodyTransaction, DailyClose, DailyCloseWallet, DebtRecord, DebtRepayment, TransactionLedger, User, Wallet, db

app = create_app()
with app.app_context():
    if not User.query.filter_by(email="owner@kventures.online").first():
        db.session.add_all([
            User(name="K-Ventures Owner", email="owner@kventures.online", phone="+233240000001", role="owner", password_hash=generate_password_hash("owner123")),
            User(name="Ama Mensah", email="ama@kventures.online", phone="+233240000002", role="employee", password_hash=generate_password_hash("staff123")),
        ])
    if Wallet.query.count() == 0:
        w1 = Wallet(name="MTN MoMo Main", provider="MTN MoMo", phone_number="0240001111")
        w2 = Wallet(name="Telecel Cash", provider="Telecel Cash", phone_number="0200002222")
        db.session.add_all([w1, w2])
        db.session.flush()
        dc = DailyClose(
            close_date="2026-12-25", opening_equity=45000, physical_cash=12500, bank_cash=8000,
            wallet_total=26200, receivables=1500, payables=700, owner_contributions=0,
            owner_withdrawals=0, subsequent_pnl=120, closing_equity=47500, operating_result=2620,
            report_email_summary="1/1 (mock_sent)", notes="Sample close",
        )
        db.session.add(dc)
        db.session.flush()
        db.session.add_all([
            DailyCloseWallet(daily_close_id=dc.id, wallet_id=w1.id, wallet_name_snapshot=w1.name, balance=18200),
            DailyCloseWallet(daily_close_id=dc.id, wallet_id=w2.id, wallet_name_snapshot=w2.name, balance=8000),
        ])
    if DebtRecord.query.count() == 0:
        d1 = DebtRecord(counterparty="Kwame Osei (Agent Float)", contact_email="kwame@example.com", contact_phone="+233240000111", due_date="2026-12-26", direction="receivable", money_pool="active", principal_ghs=2000, repaid_ghs=500, notes="Float advance")
        d2 = DebtRecord(counterparty="Jasikan Reserve Vault", contact_email="vault@example.com", contact_phone="+233240000222", due_date="2026-12-30", direction="payable", money_pool="reserve", principal_ghs=1200, repaid_ghs=500, notes="Reserve allocation")
        db.session.add_all([d1, d2])
        db.session.flush()
        db.session.add(DebtRepayment(debt_id=d1.id, amount_ghs=500, balance_after_ghs=1500, money_pool="active", reference="SEED-1"))
    if CustodyAccount.query.count() == 0:
        acc = CustodyAccount(client_name="Efua Mensah", email="efua@example.com", phone="+233240000333", balance_ghs=1000.0, notes="Savings custody")
        db.session.add(acc)
        db.session.flush()
        db.session.add(CustodyTransaction(account_id=acc.id, tx_date="2026-12-25", tx_type="deposit", delta_ghs=1000.0, balance_before_ghs=0.0, balance_after_ghs=1000.0, reference="CUST-1", notes="Initial deposit", recipient_timestamp="2026-12-25 09:00:00", alert_status="mock_sent"))
    if TransactionLedger.query.count() == 0:
        db.session.add_all([
            TransactionLedger(tx_date="2026-12-25", tx_type="commission", money_pool="active", amount_ghs=180, counterparty="MTN MoMo", reference="TX-101", notes="Cash-out commission"),
            TransactionLedger(tx_date="2026-12-25", tx_type="fee", money_pool="reserve", amount_ghs=-60, counterparty="Bank Transfer", reference="TX-102", notes="Transfer fee"),
        ])
    db.session.commit()
    print("Seeded DB.")
""",
    "tests/test_flows.py": """import pytest
from werkzeug.security import generate_password_hash
from app import create_app
from models import Attendance, User, Wallet, db
from services.providers import get_integration_status


@pytest.fixture()
def client(monkeypatch):
    monkeypatch.delenv("RESEND_API_KEY", raising=False)
    monkeypatch.delenv("SMTP_HOST", raising=False)
    monkeypatch.delenv("HUBTEL_CLIENT_ID", raising=False)
    monkeypatch.delenv("HUBTEL_CLIENT_SECRET", raising=False)
    app = create_app({
        "TESTING": True,
        "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
        "SECRET_KEY": "test",
        "RESEND_API_KEY": "",
        "SMTP_HOST": "",
        "HUBTEL_CLIENT_ID": "",
        "HUBTEL_CLIENT_SECRET": "",
    })
    with app.app_context():
        staff = User(name="Staff", email="staff@test.com", role="employee", password_hash=generate_password_hash("pass123"))
        db.session.add_all([
            User(name="Owner", email="owner@test.com", role="owner", password_hash=generate_password_hash("pass123")),
            staff,
            Wallet(name="MTN MoMo", provider="MTN MoMo"),
        ])
        db.session.flush()
        db.session.add(Attendance(user_id=staff.id, notes="Shift"))
        db.session.commit()
        yield app.test_client()


def login(client, email, password="pass123"):
    return client.post("/login", data={"email": email, "password": password}, follow_redirects=False)


def test_rbac_redirects_employee_from_owner_pages(client):
    login(client, "staff@test.com")
    res = client.get("/", follow_redirects=False)
    assert res.status_code == 302
    assert "/attendance" in res.headers["Location"]


def test_delete_employee_with_attendance_succeeds(client):
    login(client, "owner@test.com")
    res = client.post("/employees", data={"action": "delete", "emp_id": "2"}, follow_redirects=True)
    assert res.status_code == 200
    assert b"Deleted staff@test.com" in res.data


def test_daily_close_individual_field_management(client):
    login(client, "owner@test.com")
    client.post("/daily-close", data={
        "action": "save_close",
        "close_date": "2026-12-26",
        "opening_equity": "1000",
        "physical_cash": "500",
        "bank_cash": "200",
        "receivables": "100",
        "payables": "50",
        "owner_contributions": "0",
        "owner_withdrawals": "0",
        "wallet_1": "300",
        "notes": "Initial",
    })
    res = client.post("/daily-close", data={
        "action": "set_field",
        "close_id": "1",
        "field_name": "physical_cash",
        "field_value": "900",
    }, follow_redirects=True)
    assert b"Updated Physical Cash to GHS 900.00" in res.data

    res2 = client.post("/daily-close", data={
        "action": "clear_field",
        "close_id": "1",
        "field_name": "notes",
    }, follow_redirects=True)
    assert b"Cleared Notes field." in res2.data

    res3 = client.post("/daily-close", data={
        "action": "upsert_wallet_field",
        "close_id": "1",
        "wallet_name": "Telecel Cash",
        "balance": "125",
    }, follow_redirects=True)
    assert b"Saved wallet field Telecel Cash" in res3.data


def test_debt_due_reminder_and_edit_delete(client):
    login(client, "owner@test.com")
    client.post("/debts", data={
        "action": "add", "counterparty": "Kofi", "contact_email": "kofi@test.com",
        "contact_phone": "+233240000999", "due_date": "2026-12-26",
        "direction": "receivable", "money_pool": "active", "principal_ghs": "400",
    })
    res = client.post("/debts", data={"action": "remind", "debt_id": "1", "channel": "email"}, follow_redirects=True)
    assert b"mock_sent" in res.data
    client.post("/debts", data={
        "action": "edit", "debt_id": "1", "counterparty": "Kofi Edited",
        "contact_email": "kofi@test.com", "contact_phone": "+233240000999",
        "due_date": "2026-12-28", "direction": "receivable", "money_pool": "active", "principal_ghs": "450",
    })
    res2 = client.get("/debts")
    assert b"Kofi Edited" in res2.data
    client.post("/debts", data={"action": "delete", "debt_id": "1"})
    assert b"Kofi Edited" not in client.get("/debts").data


def test_custody_balance_alert_and_recompute(client):
    login(client, "owner@test.com")
    client.post("/custody", data={"action": "add_account", "client_name": "Ama", "email": "ama@test.com", "opening_balance": "500"})
    res = client.post("/custody", data={
        "action": "tx", "account_id": "1", "tx_type": "deposit", "amount_ghs": "150",
        "reference": "DEP-1", "recipient_name": "Yaw", "recipient_phone": "+233240000888", "cash_taken": "1",
    }, follow_redirects=True)
    assert b"650.00" in res.data
    assert b"Yaw" in res.data
    client.post("/custody", data={"action": "delete_tx", "tx_id": "2"})
    assert b"500.00" in client.get("/custody").data


def test_resend_env_detected_live(monkeypatch):
    monkeypatch.setenv("RESEND_API_KEY", "re_test_key")
    monkeypatch.setenv("RESEND_FROM_EMAIL", "noreply@kventures.online")
    status = get_integration_status()
    assert status["email"]["mode"] == "resend"
""",
    "static/logo.svg": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 36 36" width="36" height="36" role="img" aria-label="K-Ventures logo">
  <defs>
    <linearGradient id="kvGold" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#fde047"/>
      <stop offset="100%" stop-color="#eab308"/>
    </linearGradient>
  </defs>
  <rect x="2" y="2" width="32" height="32" rx="9" fill="#18181b" stroke="#facc15" stroke-width="1.5"/>
  <path d="M10.5 10v16M10.5 18l8.5-8M14.5 17.2l5.2 8.8" fill="none" stroke="url(#kvGold)" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/>
  <circle cx="25.5" cy="11.5" r="2.6" fill="#10b981"/>
  <path d="M25.5 16.5V26" stroke="#facc15" stroke-width="2.4" stroke-linecap="round"/>
</svg>
""",
    "static/styles.css": """:root {
  --bg: #09090b; --surface: #141418; --surface-2: #1c1c22; --surface-hover: #27272f;
  --border: #27272f; --input-bg: #0e0e12; --input-border: #3f3f46; --text: #f4f4f5;
  --muted: #a1a1aa; --yellow: #facc15; --yellow-text: #09090b; --green: #10b981;
  --red: #ef4444; --btn-sec-bg: #27272f; --btn-sec-border: #3f3f46;
}
[data-theme="light"] {
  --bg: #f3f4f6; --surface: #ffffff; --surface-2: #f9fafb; --surface-hover: #e5e7eb;
  --border: #e5e7eb; --input-bg: #ffffff; --input-border: #d1d5db; --text: #111827;
  --muted: #4b5563; --yellow: #eab308; --yellow-text: #111827; --green: #059669;
  --red: #dc2626; --btn-sec-bg: #f3f4f6; --btn-sec-border: #d1d5db;
}
* { box-sizing: border-box; margin: 0; padding: 0; }
html { -webkit-text-size-adjust: 100%; }
body { font-family: system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; background: var(--bg); color: var(--text); line-height: 1.45; overflow-x: hidden; }
.shell { display: flex; min-height: 100dvh; width: 100%; }
.sidebar { width: 256px; flex-shrink: 0; background: var(--surface); border-right: 1px solid var(--border); padding: 16px 12px; display: flex; flex-direction: column; gap: 12px; position: sticky; top: 0; height: 100dvh; overflow-y: auto; transition: width 0.2s ease, left 0.2s ease; }
.sidebar-top { display: flex; align-items: center; justify-content: space-between; gap: 6px; padding: 2px 4px; }
.brand { text-decoration: none; color: var(--yellow); font-weight: 800; font-size: 1.06rem; display: inline-flex; align-items: center; gap: 9px; min-width: 0; }
.brand-logo { flex-shrink: 0; display: block; }
.rail-toggle { background: var(--btn-sec-bg); color: var(--text); border: 1px solid var(--btn-sec-border); border-radius: 8px; width: 32px; height: 32px; display: inline-flex; align-items: center; justify-content: center; cursor: pointer; flex-shrink: 0; font-size: 0.95rem; }
.rail-toggle:hover { background: var(--surface-hover); }
.sidebar.is-collapsed { width: 74px; padding: 16px 8px; }
.sidebar.is-collapsed .sidebar-top { flex-direction: column; gap: 8px; }
.sidebar.is-collapsed .brand-text,
.sidebar.is-collapsed .nav-text { display: none; }
.sidebar.is-collapsed .nav a { justify-content: center; padding: 10px 6px; position: relative; }
.sidebar.is-collapsed .nav a:hover::after {
  content: attr(data-label);
  position: fixed; left: 82px; background: var(--surface-2); color: var(--text);
  border: 1px solid var(--border); padding: 5px 9px; border-radius: 7px;
  font-size: 0.78rem; white-space: nowrap; z-index: 80; pointer-events: none;
}
.sidebar.is-collapsed .signout-btn { padding: 8px 6px; justify-content: center; }
.nav { display: flex; flex-direction: column; gap: 3px; flex: 1; }
.nav a { color: var(--muted); text-decoration: none; padding: 9px 11px; border-radius: 8px; font-size: 0.88rem; display: flex; align-items: center; gap: 9px; white-space: nowrap; }
.nav a:hover { background: var(--surface-hover); color: var(--text); }
.nav a.active { background: var(--yellow); color: var(--yellow-text); font-weight: 700; }
.signout-btn { width: 100%; justify-content: flex-start; gap: 8px; padding: 8px 10px; overflow: hidden; }
.signout-btn .nav-text { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; min-width: 0; }
.main { flex: 1; padding: 16px 20px; min-width: 0; max-width: 100%; }
.topbar { display: flex; justify-content: space-between; align-items: center; margin-bottom: 14px; gap: 10px; flex-wrap: wrap; }
.topbar-left { display: flex; align-items: center; gap: 10px; min-width: 0; }
.topbar-actions { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.topbar h1 { font-size: clamp(1.1rem, 2vw, 1.45rem); font-weight: 800; overflow-wrap: anywhere; }
.badge { background: rgba(234, 179, 8, 0.16); color: var(--yellow); border: 1px solid rgba(234, 179, 8, 0.35); padding: 3px 9px; border-radius: 999px; font-size: 0.72rem; font-weight: 700; display: inline-flex; align-items: center; gap: 4px; white-space: nowrap; }
.badge-ok { background: rgba(16,185,129,0.16); color: var(--green); border-color: rgba(16,185,129,0.35); }
.badge-err { background: rgba(239,68,68,0.16); color: var(--red); border-color: rgba(239,68,68,0.35); }
.badge-pool { background: rgba(59,130,246,0.16); color: #60a5fa; border-color: rgba(59,130,246,0.35); }
.grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 190px), 1fr)); gap: 12px; margin-bottom: 12px; }
.card { background: var(--surface); border: 1px solid var(--border); border-radius: 12px; padding: 14px; margin-bottom: 12px; min-width: 0; }
.grid .card { margin-bottom: 0; }
.card-accent { background: var(--yellow); color: var(--yellow-text); border-color: transparent; }
.label { font-size: 0.72rem; text-transform: uppercase; color: var(--muted); letter-spacing: 0.04em; display: flex; align-items: center; gap: 6px; }
.card-accent .label { color: #1f2937; }
.val { font-size: clamp(1.1rem, 2vw, 1.5rem); font-weight: 800; margin-top: 4px; font-variant-numeric: tabular-nums; overflow-wrap: anywhere; }
.btn { background: var(--yellow); color: var(--yellow-text); border: none; padding: 8px 13px; border-radius: 8px; font-weight: 700; cursor: pointer; font-size: 0.85rem; text-decoration: none; display: inline-flex; align-items: center; justify-content: center; gap: 6px; white-space: nowrap; min-height: 36px; }
.btn-sec { background: var(--btn-sec-bg); color: var(--text); border: 1px solid var(--btn-sec-border); }
.btn-danger { background: #b91c1c; color: #fff; }
.btn-sm { padding: 5px 9px; font-size: 0.78rem; min-height: 32px; }
.theme-toggle { background: var(--btn-sec-bg); color: var(--text); border: 1px solid var(--btn-sec-border); padding: 6px 11px; border-radius: 8px; cursor: pointer; font-size: 0.8rem; font-weight: 600; display: inline-flex; align-items: center; gap: 5px; min-height: 36px; }
input, select, textarea { width: 100%; max-width: 100%; background: var(--input-bg); color: var(--text); border: 1px solid var(--input-border); border-radius: 8px; padding: 8px 10px; font-size: 0.88rem; margin-top: 4px; margin-bottom: 8px; min-height: 38px; }
label { font-size: 0.76rem; color: var(--muted); display: block; }
.table-wrap { overflow-x: auto; width: 100%; -webkit-overflow-scrolling: touch; }
.table-scroll { max-height: min(60vh, 460px); overflow: auto; border-radius: 10px; }
.table-scroll thead th { position: sticky; top: 0; z-index: 2; }
table { width: 100%; border-collapse: collapse; min-width: 560px; }
th, td { padding: 9px 10px; text-align: left; border-bottom: 1px solid var(--border); font-size: 0.84rem; vertical-align: middle; }
th { color: var(--muted); font-size: 0.72rem; text-transform: uppercase; background: var(--surface-2); }
.row-actions { display: flex; gap: 6px; flex-wrap: wrap; align-items: center; }
.flash { padding: 10px 13px; border-radius: 8px; margin-bottom: 12px; font-size: 0.85rem; overflow-wrap: anywhere; }
.flash-error { background: rgba(239,68,68,0.15); border: 1px solid rgba(239,68,68,0.4); color: var(--red); }
.flash-success { background: rgba(16,185,129,0.15); border: 1px solid rgba(16,185,129,0.4); color: var(--green); }
.auth-wrap { min-height: 100dvh; display: flex; align-items: center; justify-content: center; padding: 16px; position: relative; }
.auth-card { width: 100%; max-width: 400px; }
.mobile-btn, .backdrop { display: none; }
.section-head { display: flex; justify-content: space-between; align-items: center; gap: 10px; width: 100%; background: transparent; border: none; color: inherit; padding: 0; cursor: pointer; text-align: left; user-select: none; }
.section-title { display: flex; align-items: center; gap: 8px; font-size: 0.94rem; font-weight: 700; flex-wrap: wrap; }
.section-meta { display: flex; align-items: center; gap: 8px; flex-shrink: 0; }
.collapse-chevron { transition: transform 0.2s ease; font-size: 0.85rem; color: var(--muted); display: inline-block; }
.section-card.is-collapsed .collapse-chevron { transform: rotate(-90deg); }
.section-card.is-collapsed .section-body { display: none; }
.section-body { margin-top: 12px; }
.collapse-card.collapsed { display: none; }
.collapse-card.collapsed .collapse-body { display: none; }
.sub-drawer { margin-top: 6px; padding: 12px; background: var(--surface-2); border: 1px solid var(--border); border-radius: 8px; font-size: 0.82rem; }
.field-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 220px), 1fr)); gap: 8px; margin: 10px 0; }
.field-chip { background: var(--surface); border: 1px solid var(--border); border-radius: 8px; padding: 8px 10px; display: flex; justify-content: space-between; align-items: center; gap: 8px; }
.avatar-img { width: 64px; height: 64px; border-radius: 50%; object-fit: cover; object-position: 50% 20%; border: 2px solid var(--yellow); flex-shrink: 0; }
.avatar-sm { width: 24px; height: 24px; border-radius: 50%; object-fit: cover; object-position: 50% 20%; flex-shrink: 0; display: block; }
.pos { color: var(--green); font-weight: 700; }
.neg { color: var(--red); font-weight: 700; }
.chart-box { position: relative; height: clamp(200px, 34vh, 300px); width: 100%; }
.form-inline-bar { display: flex; gap: 10px; flex-wrap: wrap; align-items: center; }
.form-inline-bar > input, .form-inline-bar > select { flex: 1 1 220px; margin: 0; }
@media (max-width: 900px) {
  .mobile-btn { display: inline-flex; }
  .rail-toggle { display: none; }
  .sidebar { position: fixed; left: -272px; top: 0; bottom: 0; z-index: 50; height: 100dvh; width: 264px; }
  .sidebar.open { left: 0; }
  .backdrop.open { display: block; position: fixed; inset: 0; background: rgba(0,0,0,0.58); z-index: 40; }
  .main { padding: 12px; }
  .card { padding: 12px; }
}
@media (max-width: 600px) {
  .grid { grid-template-columns: repeat(auto-fit, minmax(min(100%, 155px), 1fr)); gap: 10px; }
  .topbar-actions .btn, .topbar-actions .theme-toggle { padding: 6px 9px; font-size: 0.76rem; }
  table { min-width: 500px; }
  th, td { padding: 8px 7px; font-size: 0.79rem; }
}
""",
    "static/theme.js": """(function () {
  const THEME_KEY = "kv_theme";
  const SECTION_KEY = "kv_sections_v1";
  const RAIL_KEY = "kv_sidebar_collapsed";

  function readSections() {
    try {
      return JSON.parse(localStorage.getItem(SECTION_KEY) || "{}");
    } catch (_) {
      return {};
    }
  }

  function writeSections(map) {
    try {
      localStorage.setItem(SECTION_KEY, JSON.stringify(map));
    } catch (_) {}
  }

  const savedTheme = localStorage.getItem(THEME_KEY) || "dark";
  document.documentElement.setAttribute("data-theme", savedTheme);

  window.toggleTheme = function () {
    const cur = document.documentElement.getAttribute("data-theme") || "dark";
    const next = cur === "dark" ? "light" : "dark";
    document.documentElement.setAttribute("data-theme", next);
    localStorage.setItem(THEME_KEY, next);
    window.updateThemeButtons();
    window.dispatchEvent(new CustomEvent("kv-theme-change", { detail: { theme: next } }));
  };

  window.updateThemeButtons = function () {
    const cur = document.documentElement.getAttribute("data-theme") || "dark";
    document.querySelectorAll(".theme-toggle").forEach((btn) => {
      btn.textContent = cur === "dark" ? "☀️ Day" : "🌙 Night";
    });
  };

  window.toggleSidebarRail = function (forceCollapsed) {
    const sb = document.getElementById("sidebar");
    if (!sb) return;
    const next = typeof forceCollapsed === "boolean"
      ? forceCollapsed
      : !sb.classList.contains("is-collapsed");
    sb.classList.toggle("is-collapsed", next);
    try { localStorage.setItem(RAIL_KEY, next ? "1" : "0"); } catch (_) {}
  };

  window.toggleSection = function (sectionId, forceCollapsed) {
    const card = document.getElementById(sectionId);
    if (!card) return;
    const nextCollapsed = typeof forceCollapsed === "boolean"
      ? forceCollapsed
      : !card.classList.contains("is-collapsed");
    card.classList.toggle("is-collapsed", nextCollapsed);

    const btn = card.querySelector(".section-head");
    if (btn) btn.setAttribute("aria-expanded", String(!nextCollapsed));

    const map = readSections();
    map[sectionId] = nextCollapsed;
    writeSections(map);
  };

  window.setAllSections = function (collapsed) {
    const map = readSections();
    document.querySelectorAll(".section-card[id]").forEach((card) => {
      card.classList.toggle("is-collapsed", collapsed);
      const btn = card.querySelector(".section-head");
      if (btn) btn.setAttribute("aria-expanded", String(!collapsed));
      map[card.id] = collapsed;
    });
    writeSections(map);
  };

  window.toggleCollapse = function (id) {
    const el = document.getElementById(id);
    if (!el) return;
    if (el.classList.contains("section-body") && el.parentElement && el.parentElement.classList.contains("section-card")) {
      window.toggleSection(el.parentElement.id);
      return;
    }
    el.classList.toggle("collapsed");
  };

  window.toggleDrawer = function (drawerId, groupPrefix, rowId) {
    const target = document.getElementById(drawerId);
    if (!target) return;
    const willOpen = target.classList.contains("collapsed");
    if (groupPrefix && rowId !== undefined) {
      document.querySelectorAll(`[data-drawer-group="${groupPrefix}-${rowId}"]`).forEach((el) => {
        el.classList.add("collapsed");
      });
    }
    target.classList.toggle("collapsed", !willOpen);
  };

  window.toggleSidebar = function () {
    const sb = document.getElementById("sidebar");
    const bd = document.getElementById("backdrop");
    if (!sb) return;
    const open = sb.classList.toggle("open");
    if (bd) bd.classList.toggle("open", open);
  };

  document.addEventListener("DOMContentLoaded", () => {
    window.updateThemeButtons();
    try {
      if (localStorage.getItem(RAIL_KEY) === "1" && window.innerWidth > 900) {
        document.getElementById("sidebar")?.classList.add("is-collapsed");
      }
    } catch (_) {}
    const map = readSections();
    document.querySelectorAll(".section-card[id]").forEach((card) => {
      const saved = map[card.id];
      const defaultCollapsed = card.dataset.defaultCollapsed === "true";
      const collapsed = typeof saved === "boolean" ? saved : defaultCollapsed;
      card.classList.toggle("is-collapsed", collapsed);
      const btn = card.querySelector(".section-head");
      if (btn) btn.setAttribute("aria-expanded", String(!collapsed));
    });
  });
})();
""",
    "templates/base.html": """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{% block title %}K-Ventures{% endblock %}</title>
  <link rel="icon" type="image/svg+xml" href="{{ url_for('static', filename='logo.svg') }}">
  <link rel="stylesheet" href="{{ url_for('static', filename='styles.css') }}">
  <script src="{{ url_for('static', filename='theme.js') }}"></script>
  <script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.4/dist/chart.umd.min.js"></script>
</head>
<body>
<div class="backdrop" id="backdrop" onclick="toggleSidebar()"></div>
<div class="shell">
  <aside class="sidebar" id="sidebar">
    <div class="sidebar-top">
      <a class="brand" href="{{ url_for('overview') if current_user and current_user.role == 'owner' else url_for('attendance_page') }}">
        <svg class="brand-logo" viewBox="0 0 36 36" width="30" height="30" aria-hidden="true">
          <defs>
            <linearGradient id="kvGoldNav" x1="0%" y1="0%" x2="100%" y2="100%">
              <stop offset="0%" stop-color="#fde047"/>
              <stop offset="100%" stop-color="#eab308"/>
            </linearGradient>
          </defs>
          <rect x="2" y="2" width="32" height="32" rx="9" fill="#18181b" stroke="#facc15" stroke-width="1.5"/>
          <path d="M10.5 10v16M10.5 18l8.5-8M14.5 17.2l5.2 8.8" fill="none" stroke="url(#kvGoldNav)" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/>
          <circle cx="25.5" cy="11.5" r="2.6" fill="#10b981"/>
          <path d="M25.5 16.5V26" stroke="#facc15" stroke-width="2.4" stroke-linecap="round"/>
        </svg>
        <span class="brand-text">K-Ventures</span>
      </a>
      <button class="rail-toggle" type="button" onclick="toggleSidebarRail()" aria-label="Expand or collapse sidebar" title="Expand / collapse sidebar">◧</button>
    </div>
    <nav class="nav">
      {% if current_user and current_user.role == 'owner' %}
        <a href="{{ url_for('overview') }}" class="{{ 'active' if page == 'overview' }}" data-label="Overview">📊 <span class="nav-text">Overview</span></a>
        <a href="{{ url_for('daily_close_page') }}" class="{{ 'active' if page == 'daily_close' }}" data-label="Daily Close">🧾 <span class="nav-text">Daily Close</span></a>
        <a href="{{ url_for('transactions_page') }}" class="{{ 'active' if page == 'transactions' }}" data-label="Sub-Tx P&L">📈 <span class="nav-text">Sub-Tx P&amp;L</span></a>
      {% endif %}
      <a href="{{ url_for('attendance_page') }}" class="{{ 'active' if page == 'attendance' }}" data-label="Attendance">🕒 <span class="nav-text">Attendance</span></a>
      {% if current_user and current_user.role == 'owner' %}
        <a href="{{ url_for('employees_page') }}" class="{{ 'active' if page == 'employees' }}" data-label="Employees">👥 <span class="nav-text">Employees</span></a>
        <a href="{{ url_for('payroll_page') }}" class="{{ 'active' if page == 'payroll' }}" data-label="Payroll">💵 <span class="nav-text">Payroll</span></a>
        <a href="{{ url_for('debts_page') }}" class="{{ 'active' if page == 'debts' }}" data-label="Debts & Alerts">💳 <span class="nav-text">Debts &amp; Alerts</span></a>
        <a href="{{ url_for('custody_page') }}" class="{{ 'active' if page == 'custody' }}" data-label="Custody">🏦 <span class="nav-text">Custody</span></a>
        <a href="{{ url_for('settings_page') }}" class="{{ 'active' if page == 'settings' }}" data-label="Integrations">⚙️ <span class="nav-text">Integrations</span></a>
        <a href="{{ url_for('audit_page') }}" class="{{ 'active' if page == 'audit' }}" data-label="Audit Log">🛡️ <span class="nav-text">Audit Log</span></a>
      {% endif %}
      <a href="{{ url_for('profile_page') }}" class="{{ 'active' if page == 'profile' }}" data-label="Profile">👤 <span class="nav-text">Profile</span></a>
      <a href="{{ url_for('public_info') }}" data-label="Public Info">ℹ️ <span class="nav-text">Public Info</span></a>
    </nav>
    {% if current_user %}
    <form method="post" action="{{ url_for('logout') }}">
      <button class="btn btn-sec signout-btn" type="submit" title="Sign out ({{ current_user.name }})">
        {% if current_user.avatar_path %}<img class="avatar-sm" src="{{ url_for('static', filename=current_user.avatar_path) }}" alt="">{% else %}🚪{% endif %}
        <span class="nav-text">Sign out ({{ current_user.name }})</span>
      </button>
    </form>
    {% endif %}
  </aside>
  <main class="main">
    <header class="topbar">
      <div class="topbar-left">
        <button class="btn btn-sec mobile-btn" type="button" onclick="toggleSidebar()" aria-label="Toggle navigation">☰</button>
        <h1>{% block heading %}{% endblock %}</h1>
      </div>
      <div class="topbar-actions">
        <button class="btn btn-sec btn-sm" type="button" onclick="setAllSections(true)">▾ Collapse All</button>
        <button class="btn btn-sec btn-sm" type="button" onclick="setAllSections(false)">▴ Expand All</button>
        <button class="theme-toggle" type="button" onclick="toggleTheme()">☀️ Day</button>
        <span class="badge">🇬🇭 GHS</span>
      </div>
    </header>
    {% with msgs = get_flashed_messages(with_categories=true) %}
      {% for cat, msg in msgs %}
        <div class="flash flash-{{ cat }}">{{ msg }}</div>
      {% endfor %}
    {% endwith %}
    {% block content %}{% endblock %}
  </main>
</div>
</body>
</html>
""",
    "templates/login.html": """<!DOCTYPE html>
<html lang="en">
<head><meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0"><title>Sign In — K-Ventures</title><link rel="icon" type="image/svg+xml" href="{{ url_for('static', filename='logo.svg') }}"><link rel="stylesheet" href="{{ url_for('static', filename='styles.css') }}"><script src="{{ url_for('static', filename='theme.js') }}"></script></head>
<body><div class="auth-wrap"><div class="card auth-card"><h2>Sign in</h2>{% with msgs = get_flashed_messages(with_categories=true) %}{% for cat, msg in msgs %}<div class="flash flash-{{ cat }}">{{ msg }}</div>{% endfor %}{% endwith %}<form method="post"><label>Email</label><input type="email" name="email" required><label>Password</label><input type="password" name="password" required><button class="btn" style="width:100%" type="submit">Sign In</button></form></div></div></body></html>
""",
    "templates/setup.html": """<!DOCTYPE html>
<html lang="en">
<head><meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0"><title>Activate — K-Ventures</title><link rel="icon" type="image/svg+xml" href="{{ url_for('static', filename='logo.svg') }}"><link rel="stylesheet" href="{{ url_for('static', filename='styles.css') }}"><script src="{{ url_for('static', filename='theme.js') }}"></script></head>
<body><div class="auth-wrap"><div class="card auth-card"><h2>Activate {{ invited_user.name }}</h2><form method="post"><label>Password</label><input type="password" name="password" required minlength="6"><label>Confirm</label><input type="password" name="password_confirm" required minlength="6"><button class="btn" style="width:100%" type="submit">Activate</button></form></div></div></body></html>
""",
    "templates/reset.html": """<!DOCTYPE html>
<html lang="en">
<head><meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0"><title>Reset — K-Ventures</title><link rel="icon" type="image/svg+xml" href="{{ url_for('static', filename='logo.svg') }}"><link rel="stylesheet" href="{{ url_for('static', filename='styles.css') }}"><script src="{{ url_for('static', filename='theme.js') }}"></script></head>
<body><div class="auth-wrap"><div class="card auth-card"><h2>Reset Password</h2>{% if dev_token %}<div class="flash flash-success">{{ dev_token }}</div>{% endif %}<form method="post"><input type="hidden" name="action" value="request"><label>Email</label><input type="email" name="email" required><button class="btn btn-sec" style="width:100%" type="submit">Request Token</button></form><form method="post"><input type="hidden" name="action" value="complete"><label>Token</label><input type="text" name="token" required><label>New Password</label><input type="password" name="password" required minlength="6"><button class="btn" style="width:100%" type="submit">Update</button></form></div></div></body></html>
""",
    "templates/public_info.html": """<!DOCTYPE html>
<html lang="en">
<head><meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0"><title>K-Ventures</title><link rel="icon" type="image/svg+xml" href="{{ url_for('static', filename='logo.svg') }}"><link rel="stylesheet" href="{{ url_for('static', filename='styles.css') }}"><script src="{{ url_for('static', filename='theme.js') }}"></script></head>
<body><div class="auth-wrap"><div class="card" style="max-width:520px"><div style="display:flex;align-items:center;gap:10px;margin-bottom:8px"><img src="{{ url_for('static', filename='logo.svg') }}" width="36" height="36" alt="K-Ventures logo"><h1 style="margin:0">K-Ventures Mobile Money</h1></div><p style="color:var(--muted);margin:8px 0 14px">Jasikan-Buem, Ghana</p><a class="btn" href="{{ url_for('login') }}">Staff Sign In</a></div></div></body></html>
""",
    "templates/profile.html": """{% extends "base.html" %}
{% block title %}Profile — K-Ventures{% endblock %}
{% block heading %}👤 My Profile{% endblock %}
{% block content %}
<div class="grid">
  <section class="card section-card" id="sec-profile-info">
    <button type="button" class="section-head" onclick="toggleSection('sec-profile-info')">
      <span class="section-title">🪪 Profile Details</span>
      <span class="section-meta"><span class="badge">{{ current_user.role }}</span><span class="collapse-chevron">▾</span></span>
    </button>
    <div class="section-body">
      <form method="post" enctype="multipart/form-data">
        <input type="hidden" name="action" value="update_info">
        <div style="display:flex;align-items:center;gap:12px;margin-bottom:10px;flex-wrap:wrap">
          {% if current_user.avatar_path %}
            <img class="avatar-img" src="{{ url_for('static', filename=current_user.avatar_path) }}" alt="Avatar">
          {% else %}
            <span class="badge">No photo</span>
          {% endif %}
          <div><strong>{{ current_user.name }}</strong><br><span style="font-size:0.78rem;color:var(--muted)">{{ current_user.email }}</span></div>
        </div>
        <label>Full Name</label><input type="text" name="name" value="{{ current_user.name }}" required>
        <label>Email</label><input type="email" name="email" value="{{ current_user.email }}" required>
        <label>Phone</label><input type="text" name="phone" value="{{ current_user.phone or '' }}">
        <label>Profile Image</label><input type="file" name="avatar" accept="image/*">
        <button class="btn" type="submit">Save Profile</button>
      </form>
    </div>
  </section>
  <section class="card section-card" id="sec-profile-password">
    <button type="button" class="section-head" onclick="toggleSection('sec-profile-password')">
      <span class="section-title">🔒 Change Password</span>
      <span class="section-meta"><span class="collapse-chevron">▾</span></span>
    </button>
    <div class="section-body">
      <form method="post">
        <input type="hidden" name="action" value="change_password">
        <label>Current Password</label><input type="password" name="current_password" required>
        <label>New Password</label><input type="password" name="new_password" required minlength="6">
        <button class="btn btn-sec" type="submit">Change Password</button>
      </form>
    </div>
  </section>
</div>
{% endblock %}
""",
    "templates/overview.html": """{% extends "base.html" %}
{% block title %}Overview — K-Ventures{% endblock %}
{% block heading %}📊 Overview &amp; Analytics{% endblock %}
{% block content %}
<section class="card section-card" id="sec-overview-kpis">
  <button type="button" class="section-head" onclick="toggleSection('sec-overview-kpis')">
    <span class="section-title">📌 Key Balances &amp; P&amp;L</span>
    <span class="section-meta"><span class="badge">{{ latest.close_date if latest else 'No Close' }}</span><span class="collapse-chevron">▾</span></span>
  </button>
  <div class="section-body">
    <div class="grid">
      <div class="card"><div class="label">💵 Physical Cash</div><div class="val">GHS {{ "{:,.2f}".format(latest.physical_cash if latest else 0) }}</div></div>
      <div class="card"><div class="label">📱 Digital Wallets</div><div class="val">GHS {{ "{:,.2f}".format(latest.wallet_total if latest else 0) }}</div></div>
      <div class="card"><div class="label">🏦 Client Custody</div><div class="val">GHS {{ "{:,.2f}".format(custody_total) }}</div></div>
      <div class="card card-accent"><div class="label">⚡ Operating Result</div><div class="val">GHS {{ "{:+,.2f}".format(latest.operating_result if latest else 0) }}</div></div>
    </div>
    <div class="grid">
      <div class="card"><div class="label">📈 Subsequent Profit</div><div class="val pos">+GHS {{ "{:,.2f}".format(tx_stats.profit_ghs) }}</div></div>
      <div class="card"><div class="label">📉 Subsequent Loss</div><div class="val neg">-GHS {{ "{:,.2f}".format(tx_stats.loss_ghs) }}</div></div>
      <div class="card"><div class="label">⏰ Due/Overdue Debts</div><div class="val">{{ due_debts_count }}</div></div>
      <div class="card"><div class="label">🕒 Open Shifts</div><div class="val">{{ open_shifts }}</div></div>
    </div>
  </div>
</section>
<section class="card section-card" id="sec-overview-chart">
  <button type="button" class="section-head" onclick="toggleSection('sec-overview-chart')">
    <span class="section-title">📈 30-Day Equity &amp; Result Trend</span>
    <span class="section-meta"><span class="collapse-chevron">▾</span></span>
  </button>
  <div class="section-body"><div class="chart-box"><canvas id="trendChart"></canvas></div></div>
</section>
<section class="card section-card" id="sec-overview-snapshot">
  <button type="button" class="section-head" onclick="toggleSection('sec-overview-snapshot')">
    <span class="section-title">📋 Operations Snapshot</span>
    <span class="section-meta"><span class="badge">{{ summary_rows|length }} modules</span><span class="collapse-chevron">▾</span></span>
  </button>
  <div class="section-body">
    <div class="table-wrap table-scroll" style="max-height:260px">
      <table><thead><tr><th>Module</th><th>Item</th><th>Metric</th><th>Status</th></tr></thead><tbody>
        {% for r in summary_rows %}
        <tr><td><strong>{{ r.category }}</strong></td><td>{{ r.item }}</td><td>{{ r.metric }}</td><td><span class="badge">{{ r.status }}</span></td></tr>
        {% endfor %}
      </tbody></table>
    </div>
  </div>
</section>
<section class="card section-card" id="sec-overview-audit">
  <button type="button" class="section-head" onclick="toggleSection('sec-overview-audit')">
    <span class="section-title">🕒 Recent Audit Activity</span>
    <span class="section-meta"><span class="badge">{{ recent_logs|length }}</span><span class="collapse-chevron">▾</span></span>
  </button>
  <div class="section-body">
    <div class="table-wrap table-scroll" style="max-height:320px">
      <table><thead><tr><th>Time</th><th>User</th><th>Action</th><th>Details</th></tr></thead><tbody>
        {% for l in recent_logs %}<tr><td>{{ l.created_at | ghana }}</td><td>{{ l.user.name if l.user else 'System' }}</td><td><span class="badge">{{ l.action }}</span></td><td>{{ l.details }}</td></tr>{% endfor %}
      </tbody></table>
    </div>
  </div>
</section>
<script>
new Chart(document.getElementById("trendChart"), {
  type: "line",
  data: { labels: {{ trend.labels | tojson }}, datasets: [
    { label: "Equity", data: {{ trend.equity | tojson }}, borderColor: "#eab308" },
    { label: "Result", data: {{ trend.profit | tojson }}, borderColor: "#10b981" },
    { label: "Sub P&L", data: {{ trend.sub_pnl | tojson }}, borderColor: "#60a5fa" }
  ]},
  options: { responsive: true, maintainAspectRatio: false }
});
</script>
{% endblock %}
""",
    "templates/daily_close.html": """{% extends "base.html" %}
{% block title %}Daily Close — K-Ventures{% endblock %}
{% block heading %}🧾 Daily Close &amp; Wallets{% endblock %}
{% block content %}
<section class="card section-card" id="sec-new-close">
  <button type="button" class="section-head" onclick="toggleSection('sec-new-close')">
    <span class="section-title">➕ Record Daily Close</span>
    <span class="section-meta"><span class="badge">{{ today }}</span><span class="collapse-chevron">▾</span></span>
  </button>
  <div class="section-body">
    <form method="post"><input type="hidden" name="action" value="save_close">
      <div class="grid">
        <div><label>Date</label><input type="date" name="close_date" value="{{ today }}" required></div>
        <div><label>Opening Equity</label><input type="number" step="0.01" name="opening_equity" value="{{ default_opening }}" required></div>
        <div><label>Physical Cash</label><input type="number" step="0.01" name="physical_cash" value="0" required></div>
        <div><label>Bank Cash</label><input type="number" step="0.01" name="bank_cash" value="0" required></div>
        <div><label>Receivables</label><input type="number" step="0.01" name="receivables" value="0"></div>
        <div><label>Payables</label><input type="number" step="0.01" name="payables" value="0"></div>
        <div><label>Contributions</label><input type="number" step="0.01" name="owner_contributions" value="0"></div>
        <div><label>Withdrawals</label><input type="number" step="0.01" name="owner_withdrawals" value="0"></div>
      </div>
      {% if wallets %}<div class="grid">{% for w in wallets %}<div><label>{{ w.name }}</label><input type="number" step="0.01" name="wallet_{{ w.id }}" value="0"></div>{% endfor %}</div>{% endif %}
      <label>Notes</label><input type="text" name="notes">
      <button class="btn" type="submit">Save Close &amp; Email Team</button>
    </form>
  </div>
</section>

<section class="card section-card" id="sec-wallet-fields" data-default-collapsed="true">
  <button type="button" class="section-head" onclick="toggleSection('sec-wallet-fields')">
    <span class="section-title">💼 Wallet Fields Manager</span>
    <span class="section-meta"><span class="badge">{{ wallets|length }} active</span><span class="collapse-chevron">▾</span></span>
  </button>
  <div class="section-body">
    <form method="post" class="grid"><input type="hidden" name="action" value="add_wallet">
      <div><label>New Wallet Field Name</label><input type="text" name="name" placeholder="e.g. GCB MoMo" required></div>
      <div><label>Provider (optional)</label><input type="text" name="provider" placeholder="e.g. MTN MoMo"></div>
      <div><label>Phone (optional)</label><input type="text" name="phone_number" placeholder="e.g. 0240000000"></div>
      <div style="display:flex;align-items:flex-end;padding-bottom:8px"><button class="btn" style="width:100%" type="submit">Create Wallet Field</button></div>
    </form>
    {% if wallets %}
    <div class="table-wrap">
      <table><thead><tr><th>Field Name</th><th>Provider (optional)</th><th>Phone (optional)</th><th>Actions</th></tr></thead><tbody>
        {% for w in wallets %}
        <tr>
          <form method="post" id="wallet-edit-{{ w.id }}">
            <input type="hidden" name="action" value="edit_wallet">
            <input type="hidden" name="wallet_id" value="{{ w.id }}">
          </form>
          <td><input type="text" name="name" value="{{ w.name }}" form="wallet-edit-{{ w.id }}" style="margin:0;width:160px"></td>
          <td><input type="text" name="provider" value="{{ w.provider or '' }}" placeholder="e.g. MTN MoMo" form="wallet-edit-{{ w.id }}" style="margin:0;width:140px"></td>
          <td><input type="text" name="phone_number" value="{{ w.phone_number or '' }}" placeholder="e.g. 0240000000" form="wallet-edit-{{ w.id }}" style="margin:0;width:140px"></td>
          <td class="row-actions">
            <button class="btn btn-sec btn-sm" type="submit" form="wallet-edit-{{ w.id }}">Update</button>
            <form method="post" style="display:inline" onsubmit="return confirm('Archive wallet field {{ w.name }}?')">
              <input type="hidden" name="action" value="archive_wallet">
              <input type="hidden" name="wallet_id" value="{{ w.id }}">
              <button class="btn btn-danger btn-sm" type="submit">Delete</button>
            </form>
          </td>
        </tr>
        {% endfor %}
      </tbody></table>
    </div>
    {% endif %}
  </div>
</section>

<section class="card section-card" id="sec-close-history">
  <button type="button" class="section-head" onclick="toggleSection('sec-close-history')">
    <span class="section-title">📚 Daily Close History</span>
    <span class="section-meta"><span class="badge">{{ closings|length }}</span><span class="collapse-chevron">▾</span></span>
  </button>
  <div class="section-body table-wrap table-scroll">
    <table><thead><tr><th>Date</th><th>Equity</th><th>Sub P&amp;L</th><th>Result</th><th>Email</th><th>Actions</th></tr></thead><tbody>
      {% for c in closings %}
      <tr>
        <td><strong>{{ c.close_date }}</strong></td>
        <td>GHS {{ "{:,.2f}".format(c.closing_equity) }}</td>
        <td>GHS {{ "{:+,.2f}".format(c.subsequent_pnl) }}</td>
        <td>GHS {{ "{:+,.2f}".format(c.operating_result) }}</td>
        <td><span class="badge">{{ c.report_email_summary }}</span></td>
        <td class="row-actions">
          <button class="btn btn-sm" type="button" onclick="toggleDrawer('fields-dc-{{ c.id }}', 'dc', {{ c.id }})">Fields</button>
          <button class="btn btn-sec btn-sm" type="button" onclick="toggleDrawer('edit-dc-{{ c.id }}', 'dc', {{ c.id }})">Edit All</button>
          <form method="post" style="display:inline"><input type="hidden" name="action" value="resend_report"><input type="hidden" name="close_id" value="{{ c.id }}"><button class="btn btn-sec btn-sm" type="submit">✉️</button></form>
          <form method="post" style="display:inline" onsubmit="return confirm('Delete close {{ c.close_date }}?')"><input type="hidden" name="action" value="delete_close"><input type="hidden" name="close_id" value="{{ c.id }}"><button class="btn btn-danger btn-sm" type="submit">Del</button></form>
        </td>
      </tr>
      <tr id="fields-dc-{{ c.id }}" data-drawer-group="dc-{{ c.id }}" class="collapse-card collapsed"><td colspan="6">
        <div class="sub-drawer">
          <strong style="display:block;margin-bottom:6px">Individual Record Fields — {{ c.close_date }}</strong>
          <div class="field-grid">
            {% for fname, flabel in numeric_fields.items() %}
            <div class="field-chip">
              <form method="post" style="display:flex;gap:6px;align-items:center;flex:1;margin:0;flex-wrap:wrap">
                <input type="hidden" name="action" value="set_field">
                <input type="hidden" name="close_id" value="{{ c.id }}">
                <input type="hidden" name="field_name" value="{{ fname }}">
                <span style="min-width:110px;font-weight:600">{{ flabel }}</span>
                <input type="number" step="0.01" name="field_value" value="{{ c[fname] }}" style="margin:0;width:110px">
                <button class="btn btn-sec btn-sm" type="submit">Update</button>
              </form>
              <form method="post" style="margin:0">
                <input type="hidden" name="action" value="clear_field">
                <input type="hidden" name="close_id" value="{{ c.id }}">
                <input type="hidden" name="field_name" value="{{ fname }}">
                <button class="btn btn-danger btn-sm" type="submit" title="Reset to 0">Clear</button>
              </form>
            </div>
            {% endfor %}
            <div class="field-chip">
              <form method="post" style="display:flex;gap:6px;align-items:center;flex:1;margin:0;flex-wrap:wrap">
                <input type="hidden" name="action" value="set_field">
                <input type="hidden" name="close_id" value="{{ c.id }}">
                <input type="hidden" name="field_name" value="notes">
                <span style="min-width:110px;font-weight:600">Notes</span>
                <input type="text" name="field_value" value="{{ c.notes }}" style="margin:0;flex:1;min-width:130px">
                <button class="btn btn-sec btn-sm" type="submit">Update</button>
              </form>
              <form method="post" style="margin:0">
                <input type="hidden" name="action" value="clear_field">
                <input type="hidden" name="close_id" value="{{ c.id }}">
                <input type="hidden" name="field_name" value="notes">
                <button class="btn btn-danger btn-sm" type="submit">Clear</button>
              </form>
            </div>
          </div>

          <strong style="display:block;margin:10px 0 6px">Wallet Breakdown Fields (Create / Update / Delete)</strong>
          {% for wb in c.wallet_balances %}
          <div class="field-chip" style="margin-bottom:6px">
            <form method="post" style="display:flex;gap:6px;align-items:center;flex:1;margin:0;flex-wrap:wrap">
              <input type="hidden" name="action" value="upsert_wallet_field">
              <input type="hidden" name="close_id" value="{{ c.id }}">
              <input type="hidden" name="wallet_id" value="{{ wb.wallet_id or '' }}">
              <input type="text" name="wallet_name" value="{{ wb.wallet_name_snapshot }}" style="margin:0;width:160px">
              <input type="number" step="0.01" name="balance" value="{{ wb.balance }}" style="margin:0;width:120px">
              <button class="btn btn-sec btn-sm" type="submit">Update</button>
            </form>
            <form method="post" style="margin:0">
              <input type="hidden" name="action" value="delete_wallet_field">
              <input type="hidden" name="dc_wallet_id" value="{{ wb.id }}">
              <button class="btn btn-danger btn-sm" type="submit">Delete</button>
            </form>
          </div>
          {% endfor %}

          <form method="post" style="display:flex;gap:6px;align-items:center;flex-wrap:wrap;margin-top:8px">
            <input type="hidden" name="action" value="upsert_wallet_field">
            <input type="hidden" name="close_id" value="{{ c.id }}">
            <input type="text" name="wallet_name" placeholder="Add wallet field name" required style="margin:0;width:180px">
            <input type="number" step="0.01" name="balance" placeholder="Balance (GHS)" required style="margin:0;width:140px">
            <button class="btn btn-sm" type="submit">+ Add Wallet Field</button>
          </form>
        </div>
      </td></tr>
      <tr id="edit-dc-{{ c.id }}" data-drawer-group="dc-{{ c.id }}" class="collapse-card collapsed"><td colspan="6">
        <form method="post" class="sub-drawer"><input type="hidden" name="action" value="edit_close"><input type="hidden" name="close_id" value="{{ c.id }}">
          <div class="grid">
            <div><label>Opening</label><input type="number" step="0.01" name="opening_equity" value="{{ c.opening_equity }}"></div>
            <div><label>Physical</label><input type="number" step="0.01" name="physical_cash" value="{{ c.physical_cash }}"></div>
            <div><label>Bank</label><input type="number" step="0.01" name="bank_cash" value="{{ c.bank_cash }}"></div>
            <div><label>Receivables</label><input type="number" step="0.01" name="receivables" value="{{ c.receivables }}"></div>
            <div><label>Payables</label><input type="number" step="0.01" name="payables" value="{{ c.payables }}"></div>
            <div><label>Contrib</label><input type="number" step="0.01" name="owner_contributions" value="{{ c.owner_contributions }}"></div>
            <div><label>Withdraw</label><input type="number" step="0.01" name="owner_withdrawals" value="{{ c.owner_withdrawals }}"></div>
            <div><label>Notes</label><input type="text" name="notes" value="{{ c.notes }}"></div>
          </div>
          {% if c.wallet_balances %}
          <div class="grid">
            {% for wb in c.wallet_balances %}
            <div><label>{{ wb.wallet_name_snapshot }}</label><input type="number" step="0.01" name="dc_wallet_{{ wb.id }}" value="{{ wb.balance }}"></div>
            {% endfor %}
          </div>
          {% endif %}
          <button class="btn btn-sm" type="submit">Save Edit</button>
        </form>
      </td></tr>
      {% endfor %}
    </tbody></table>
  </div>
</section>
{% endblock %}
""",
    "templates/transactions.html": """{% extends "base.html" %}
{% block title %}Transactions — K-Ventures{% endblock %}
{% block heading %}📈 Subsequent Transactions &amp; P&amp;L{% endblock %}
{% block content %}
<section class="card section-card" id="sec-tx-kpis">
  <button type="button" class="section-head" onclick="toggleSection('sec-tx-kpis')">
    <span class="section-title">💹 P&amp;L Summary</span>
    <span class="section-meta"><span class="collapse-chevron">▾</span></span>
  </button>
  <div class="section-body">
    <div class="grid">
      <div class="card"><div class="label">Profit</div><div class="val pos">+GHS {{ "{:,.2f}".format(stats.profit_ghs) }}</div></div>
      <div class="card"><div class="label">Loss</div><div class="val neg">-GHS {{ "{:,.2f}".format(stats.loss_ghs) }}</div></div>
      <div class="card card-accent"><div class="label">Net P&amp;L</div><div class="val">GHS {{ "{:+,.2f}".format(stats.net_pnl_ghs) }}</div></div>
    </div>
  </div>
</section>
<section class="card section-card" id="sec-tx-form">
  <button type="button" class="section-head" onclick="toggleSection('sec-tx-form')">
    <span class="section-title">➕ Log Transaction</span>
    <span class="section-meta"><span class="collapse-chevron">▾</span></span>
  </button>
  <div class="section-body">
    <form method="post" class="grid"><input type="hidden" name="action" value="add">
      <div><label>Date</label><input type="date" name="tx_date" value="{{ today }}" required></div>
      <div><label>Type</label><select name="tx_type"><option value="commission">commission</option><option value="fee">fee</option><option value="expense">expense</option><option value="adjustment">adjustment</option><option value="transfer">transfer</option></select></div>
      <div><label>Pool</label><select name="money_pool"><option value="active">active</option><option value="reserve">reserve</option></select></div>
      <div><label>Amount (GHS)</label><input type="number" step="0.01" name="amount_ghs" required></div>
      <div><label>Counterparty</label><input type="text" name="counterparty"></div>
      <div><label>Ref</label><input type="text" name="reference"></div>
      <div><label>Notes</label><input type="text" name="notes"></div>
      <div style="display:flex;align-items:flex-end;padding-bottom:8px"><button class="btn" style="width:100%" type="submit">Log Tx</button></div>
    </form>
  </div>
</section>
<section class="card section-card" id="sec-tx-ledger">
  <button type="button" class="section-head" onclick="toggleSection('sec-tx-ledger')">
    <span class="section-title">📒 Ledger</span>
    <span class="section-meta"><span class="badge">{{ txs|length }}</span><span class="collapse-chevron">▾</span></span>
  </button>
  <div class="section-body table-wrap table-scroll">
    <table><thead><tr><th>Date</th><th>Type</th><th>Pool</th><th>Amount</th><th>Counterparty</th><th>Ref</th><th>Actions</th></tr></thead><tbody>
      {% for t in txs %}
      <tr>
        <td>{{ t.tx_date }}</td><td>{{ t.tx_type }}</td><td><span class="badge badge-pool">{{ t.money_pool }}</span></td>
        <td class="{{ 'pos' if t.amount_ghs > 0 else ('neg' if t.amount_ghs < 0 else '') }}">GHS {{ "{:+,.2f}".format(t.amount_ghs) }}</td>
        <td>{{ t.counterparty }}</td><td>{{ t.reference }}</td>
        <td class="row-actions">
          <button class="btn btn-sec btn-sm" type="button" onclick="toggleDrawer('edit-tx-{{ t.id }}', 'tx', {{ t.id }})">Edit</button>
          <form method="post" style="display:inline" onsubmit="return confirm('Delete tx?')"><input type="hidden" name="action" value="delete"><input type="hidden" name="tx_id" value="{{ t.id }}"><button class="btn btn-danger btn-sm" type="submit">Del</button></form>
        </td>
      </tr>
      <tr id="edit-tx-{{ t.id }}" data-drawer-group="tx-{{ t.id }}" class="collapse-card collapsed"><td colspan="7">
        <form method="post" class="sub-drawer"><input type="hidden" name="action" value="edit"><input type="hidden" name="tx_id" value="{{ t.id }}">
          <div class="grid">
            <div><label>Date</label><input type="date" name="tx_date" value="{{ t.tx_date }}"></div>
            <div><label>Type</label><input type="text" name="tx_type" value="{{ t.tx_type }}"></div>
            <div><label>Pool</label><select name="money_pool"><option value="active" {{ 'selected' if t.money_pool=='active' }}>active</option><option value="reserve" {{ 'selected' if t.money_pool=='reserve' }}>reserve</option></select></div>
            <div><label>Amount</label><input type="number" step="0.01" name="amount_ghs" value="{{ t.amount_ghs }}"></div>
            <div><label>Counterparty</label><input type="text" name="counterparty" value="{{ t.counterparty }}"></div>
            <div><label>Ref</label><input type="text" name="reference" value="{{ t.reference }}"></div>
            <div><label>Notes</label><input type="text" name="notes" value="{{ t.notes }}"></div>
          </div>
          <button class="btn btn-sm" type="submit">Save</button>
        </form>
      </td></tr>
      {% endfor %}
    </tbody></table>
  </div>
</section>
{% endblock %}
""",
    "templates/attendance.html": """{% extends "base.html" %}
{% block title %}Attendance — K-Ventures{% endblock %}
{% block heading %}🕒 Attendance{% endblock %}
{% block content %}
<section class="card section-card" id="sec-att-shift">
  <button type="button" class="section-head" onclick="toggleSection('sec-att-shift')">
    <span class="section-title">⏱️ Shift Controls</span>
    <span class="section-meta"><span class="badge {{ 'badge-ok' if has_open else '' }}">{{ 'Open Shift' if has_open else 'Off Duty' }}</span><span class="collapse-chevron">▾</span></span>
  </button>
  <div class="section-body" style="display:flex;gap:10px;align-items:center;flex-wrap:wrap">
    {% if not has_open %}
    <form method="post"><input type="hidden" name="action" value="clock_in"><button class="btn" type="submit">▶️ Clock In</button></form>
    {% else %}
    <form method="post"><input type="hidden" name="action" value="clock_out"><button class="btn btn-danger" type="submit">⏹️ Clock Out</button></form>
    {% endif %}
  </div>
</section>
<section class="card section-card" id="sec-att-logs">
  <button type="button" class="section-head" onclick="toggleSection('sec-att-logs')">
    <span class="section-title">📋 Attendance Logs</span>
    <span class="section-meta"><span class="badge">{{ records|length }}</span><span class="collapse-chevron">▾</span></span>
  </button>
  <div class="section-body table-wrap table-scroll">
    <table><thead><tr><th>Employee</th><th>Clock In</th><th>Clock Out</th><th>Notes</th><th>Actions</th></tr></thead><tbody>
      {% for r in records %}
      <tr>
        <td>{{ r.user.name if r.user else '' }}</td><td>{{ r.clock_in_at | ghana }}</td><td>{{ r.clock_out_at | ghana }}</td><td>{{ r.notes }}</td>
        {% if current_user.role == 'owner' %}
        <td class="row-actions">
          <button class="btn btn-sec btn-sm" type="button" onclick="toggleDrawer('edit-att-{{ r.id }}', 'att', {{ r.id }})">Edit</button>
          <form method="post" style="display:inline" onsubmit="return confirm('Delete shift?')"><input type="hidden" name="action" value="delete_record"><input type="hidden" name="att_id" value="{{ r.id }}"><button class="btn btn-danger btn-sm" type="submit">Del</button></form>
        </td>
        {% else %}<td>—</td>{% endif %}
      </tr>
      {% if current_user.role == 'owner' %}
      <tr id="edit-att-{{ r.id }}" data-drawer-group="att-{{ r.id }}" class="collapse-card collapsed"><td colspan="5">
        <form method="post" class="sub-drawer"><input type="hidden" name="action" value="edit_record"><input type="hidden" name="att_id" value="{{ r.id }}">
          <label>Notes</label><input type="text" name="notes" value="{{ r.notes }}">
          {% if not r.clock_out_at %}<label><input type="checkbox" name="close_now" value="1" style="width:auto"> Close open shift now</label>{% endif %}
          <button class="btn btn-sm" type="submit">Save</button>
        </form>
      </td></tr>
      {% endif %}
      {% endfor %}
    </tbody></table>
  </div>
</section>
{% endblock %}
""",
    "templates/employees.html": """{% extends "base.html" %}
{% block title %}Employees — K-Ventures{% endblock %}
{% block heading %}👥 Employees &amp; Access{% endblock %}
{% block content %}
<section class="card section-card" id="sec-emp-invite">
  <button type="button" class="section-head" onclick="toggleSection('sec-emp-invite')">
    <span class="section-title">✉️ Invite Employee</span>
    <span class="section-meta"><span class="collapse-chevron">▾</span></span>
  </button>
  <div class="section-body">
    <form method="post" class="grid"><input type="hidden" name="action" value="invite">
      <div><label>Name</label><input type="text" name="name" required></div>
      <div><label>Email</label><input type="email" name="email" required></div>
      <div><label>Phone</label><input type="text" name="phone"></div>
      <div style="display:flex;align-items:flex-end;padding-bottom:8px"><button class="btn" style="width:100%" type="submit">Send Invite</button></div>
    </form>
  </div>
</section>
<section class="card section-card" id="sec-emp-list">
  <button type="button" class="section-head" onclick="toggleSection('sec-emp-list')">
    <span class="section-title">👥 Team Directory</span>
    <span class="section-meta"><span class="badge">{{ employees|length }}</span><span class="collapse-chevron">▾</span></span>
  </button>
  <div class="section-body table-wrap table-scroll">
    <table><thead><tr><th>Name</th><th>Email</th><th>Phone</th><th>Role</th><th>Status</th><th>Actions</th></tr></thead><tbody>
      {% for e in employees %}
      <tr>
        <td>{{ e.name }}</td><td>{{ e.email }}</td><td>{{ e.phone }}</td><td>{{ e.role }}</td>
        <td><span class="badge {{ 'badge-ok' if e.is_active else 'badge-err' }}">{{ 'Active' if e.is_active else 'Disabled' }}</span></td>
        <td class="row-actions">
          <button class="btn btn-sec btn-sm" type="button" onclick="toggleDrawer('edit-emp-{{ e.id }}', 'emp', {{ e.id }})">Edit</button>
          {% if e.id != current_user.id %}
          <form method="post" style="display:inline"><input type="hidden" name="action" value="toggle"><input type="hidden" name="emp_id" value="{{ e.id }}"><button class="btn btn-sec btn-sm" type="submit">{{ 'Disable' if e.is_active else 'Enable' }}</button></form>
          <form method="post" style="display:inline" onsubmit="return confirm('Delete {{ e.email }}?')"><input type="hidden" name="action" value="delete"><input type="hidden" name="emp_id" value="{{ e.id }}"><button class="btn btn-danger btn-sm" type="submit">Del</button></form>
          {% endif %}
        </td>
      </tr>
      <tr id="edit-emp-{{ e.id }}" data-drawer-group="emp-{{ e.id }}" class="collapse-card collapsed"><td colspan="6">
        <form method="post" class="sub-drawer"><input type="hidden" name="action" value="edit"><input type="hidden" name="emp_id" value="{{ e.id }}">
          <div class="grid">
            <div><label>Name</label><input type="text" name="name" value="{{ e.name }}"></div>
            <div><label>Phone</label><input type="text" name="phone" value="{{ e.phone }}"></div>
            <div><label>Role</label><select name="role"><option value="employee" {{ 'selected' if e.role=='employee' }}>employee</option><option value="owner" {{ 'selected' if e.role=='owner' }}>owner</option></select></div>
          </div>
          <button class="btn btn-sm" type="submit">Save</button>
        </form>
      </td></tr>
      {% endfor %}
    </tbody></table>
  </div>
</section>
{% endblock %}
""",
    "templates/payroll.html": """{% extends "base.html" %}
{% block title %}Payroll — K-Ventures{% endblock %}
{% block heading %}💵 Payroll{% endblock %}
{% block content %}
<section class="card section-card" id="sec-pay-form">
  <button type="button" class="section-head" onclick="toggleSection('sec-pay-form')">
    <span class="section-title">➕ Record Salary Payment</span>
    <span class="section-meta"><span class="collapse-chevron">▾</span></span>
  </button>
  <div class="section-body">
    <form method="post" class="grid"><input type="hidden" name="action" value="create">
      <div><label>Employee</label><select name="user_id">{% for e in employees %}<option value="{{ e.id }}">{{ e.name }}</option>{% endfor %}</select></div>
      <div><label>Month</label><input type="month" name="month" required></div>
      <div><label>Amount</label><input type="number" step="0.01" name="amount_ghs" required></div>
      <div><label>Status</label><select name="status"><option value="paid">paid</option><option value="unpaid">unpaid</option></select></div>
      <div><label>Ref</label><input type="text" name="payment_reference"></div>
      <div style="display:flex;align-items:flex-end;padding-bottom:8px"><button class="btn" style="width:100%" type="submit">Record</button></div>
    </form>
  </div>
</section>
<section class="card section-card" id="sec-pay-records">
  <button type="button" class="section-head" onclick="toggleSection('sec-pay-records')">
    <span class="section-title">📄 Payroll Records</span>
    <span class="section-meta"><span class="badge">{{ records|length }}</span><span class="collapse-chevron">▾</span></span>
  </button>
  <div class="section-body table-wrap table-scroll">
    <table><thead><tr><th>Employee</th><th>Month</th><th>Amount</th><th>Status</th><th>Ref</th><th>Actions</th></tr></thead><tbody>
      {% for r in records %}
      <tr>
        <td>{{ r.user.name if r.user else '' }}</td><td>{{ r.month }}</td><td>GHS {{ "{:,.2f}".format(r.amount_ghs) }}</td><td>{{ r.status }}</td><td>{{ r.payment_reference }}</td>
        <td class="row-actions">
          <button class="btn btn-sec btn-sm" type="button" onclick="toggleDrawer('edit-pay-{{ r.id }}', 'pay', {{ r.id }})">Edit</button>
          <form method="post" style="display:inline" onsubmit="return confirm('Delete payroll?')"><input type="hidden" name="action" value="delete"><input type="hidden" name="pay_id" value="{{ r.id }}"><button class="btn btn-danger btn-sm" type="submit">Del</button></form>
        </td>
      </tr>
      <tr id="edit-pay-{{ r.id }}" data-drawer-group="pay-{{ r.id }}" class="collapse-card collapsed"><td colspan="6">
        <form method="post" class="sub-drawer"><input type="hidden" name="action" value="edit"><input type="hidden" name="pay_id" value="{{ r.id }}">
          <div class="grid">
            <div><label>Month</label><input type="month" name="month" value="{{ r.month }}"></div>
            <div><label>Amount</label><input type="number" step="0.01" name="amount_ghs" value="{{ r.amount_ghs }}"></div>
            <div><label>Status</label><select name="status"><option value="paid" {{ 'selected' if r.status=='paid' }}>paid</option><option value="unpaid" {{ 'selected' if r.status=='unpaid' }}>unpaid</option></select></div>
            <div><label>Ref</label><input type="text" name="payment_reference" value="{{ r.payment_reference }}"></div>
          </div>
          <button class="btn btn-sm" type="submit">Save</button>
        </form>
      </td></tr>
      {% endfor %}
    </tbody></table>
  </div>
</section>
{% endblock %}
""",
    "templates/debts.html": """{% extends "base.html" %}
{% block title %}Debts &amp; Reminders — K-Ventures{% endblock %}
{% block heading %}💳 Debts, Contacts &amp; Due Reminders{% endblock %}
{% block content %}
<section class="card section-card" id="sec-debts-kpis">
  <button type="button" class="section-head" onclick="toggleSection('sec-debts-kpis')">
    <span class="section-title">💰 Debt Totals</span>
    <span class="section-meta"><span class="collapse-chevron">▾</span></span>
  </button>
  <div class="section-body">
    <div class="grid">
      <div class="card"><div class="label">Active Debt</div><div class="val">GHS {{ "{:,.2f}".format(active_total) }}</div></div>
      <div class="card"><div class="label">Reserve Debt</div><div class="val">GHS {{ "{:,.2f}".format(reserve_total) }}</div></div>
      <div class="card card-accent"><div class="label">Due / Overdue Today</div><div class="val">{{ due_count }}</div></div>
    </div>
  </div>
</section>
<section class="card section-card" id="sec-debts-reminders">
  <button type="button" class="section-head" onclick="toggleSection('sec-debts-reminders')">
    <span class="section-title">⏰ Batch Due Reminders</span>
    <span class="section-meta"><span class="badge">{{ today }}</span><span class="collapse-chevron">▾</span></span>
  </button>
  <div class="section-body" style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px">
    <span style="font-size:0.88rem;color:var(--muted)">Today: <strong>{{ today }}</strong></span>
    <form method="post"><input type="hidden" name="action" value="remind_due"><button class="btn" type="submit">⏰ Send Due/Overdue Reminders ({{ due_count }})</button></form>
  </div>
</section>
<section class="card section-card" id="sec-debts-form">
  <button type="button" class="section-head" onclick="toggleSection('sec-debts-form')">
    <span class="section-title">➕ Add Debt Record</span>
    <span class="section-meta"><span class="collapse-chevron">▾</span></span>
  </button>
  <div class="section-body">
    <form method="post" class="grid"><input type="hidden" name="action" value="add">
      <div><label>Counterparty</label><input type="text" name="counterparty" required></div>
      <div><label>Contact Email</label><input type="email" name="contact_email" placeholder="debtor@example.com"></div>
      <div><label>Contact Phone</label><input type="text" name="contact_phone" placeholder="+233..."></div>
      <div><label>Payment Due Date</label><input type="date" name="due_date" value="{{ today }}"></div>
      <div><label>Direction</label><select name="direction"><option value="receivable">receivable</option><option value="payable">payable</option></select></div>
      <div><label>Pool</label><select name="money_pool"><option value="active">active</option><option value="reserve">reserve</option></select></div>
      <div><label>Principal (GHS)</label><input type="number" step="0.01" name="principal_ghs" required></div>
      <div><label>Notes</label><input type="text" name="notes"></div>
      <div style="display:flex;align-items:flex-end;padding-bottom:8px"><button class="btn" style="width:100%" type="submit">Save Debt</button></div>
    </form>
  </div>
</section>
<section class="card section-card" id="sec-debts-table">
  <button type="button" class="section-head" onclick="toggleSection('sec-debts-table')">
    <span class="section-title">📋 Active &amp; Historical Debts</span>
    <span class="section-meta"><span class="badge">{{ debts|length }}</span><span class="collapse-chevron">▾</span></span>
  </button>
  <div class="section-body table-wrap table-scroll">
    <table><thead><tr><th>Debtor</th><th>Contact</th><th>Due Date</th><th>Balance</th><th>Reminder Status</th><th>Actions</th></tr></thead><tbody>
      {% for d in debts %}
      <tr>
        <td><strong>{{ d.counterparty }}</strong><br><span class="badge badge-pool">{{ d.money_pool }}</span> {{ d.direction }}</td>
        <td style="font-size:0.78rem">{{ d.contact_email or '—' }}<br>{{ d.contact_phone or '—' }}</td>
        <td><span class="badge {{ 'badge-err' if d.due_date and d.due_date <= today and d.outstanding_ghs > 0 }}">{{ d.due_date or '—' }}</span></td>
        <td><strong>GHS {{ "{:,.2f}".format(d.outstanding_ghs) }}</strong></td>
        <td style="font-size:0.76rem">{{ d.last_reminder_status }}</td>
        <td class="row-actions">
          <form method="post" style="display:inline"><input type="hidden" name="action" value="remind"><input type="hidden" name="debt_id" value="{{ d.id }}"><input type="hidden" name="channel" value="both"><button class="btn btn-sec btn-sm" type="submit">🔔 Remind</button></form>
          <button class="btn btn-sec btn-sm" type="button" onclick="toggleDrawer('edit-d-{{ d.id }}', 'debt', {{ d.id }})">Edit</button>
          <button class="btn btn-sec btn-sm" type="button" onclick="toggleDrawer('rep-d-{{ d.id }}', 'debt', {{ d.id }})">Log ({{ d.repayments|length }})</button>
          <form method="post" style="display:inline" onsubmit="return confirm('Delete debt?')"><input type="hidden" name="action" value="delete"><input type="hidden" name="debt_id" value="{{ d.id }}"><button class="btn btn-danger btn-sm" type="submit">Del</button></form>
        </td>
      </tr>
      <tr id="edit-d-{{ d.id }}" data-drawer-group="debt-{{ d.id }}" class="collapse-card collapsed"><td colspan="6">
        <form method="post" class="sub-drawer"><input type="hidden" name="action" value="edit"><input type="hidden" name="debt_id" value="{{ d.id }}">
          <div class="grid">
            <div><label>Counterparty</label><input type="text" name="counterparty" value="{{ d.counterparty }}"></div>
            <div><label>Email</label><input type="email" name="contact_email" value="{{ d.contact_email }}"></div>
            <div><label>Phone</label><input type="text" name="contact_phone" value="{{ d.contact_phone }}"></div>
            <div><label>Due Date</label><input type="date" name="due_date" value="{{ d.due_date }}"></div>
            <div><label>Direction</label><select name="direction"><option value="receivable" {{ 'selected' if d.direction=='receivable' }}>receivable</option><option value="payable" {{ 'selected' if d.direction=='payable' }}>payable</option></select></div>
            <div><label>Pool</label><select name="money_pool"><option value="active" {{ 'selected' if d.money_pool=='active' }}>active</option><option value="reserve" {{ 'selected' if d.money_pool=='reserve' }}>reserve</option></select></div>
            <div><label>Principal</label><input type="number" step="0.01" name="principal_ghs" value="{{ d.principal_ghs }}"></div>
            <div><label>Notes</label><input type="text" name="notes" value="{{ d.notes }}"></div>
          </div>
          <button class="btn btn-sm" type="submit">Save Edit</button>
        </form>
      </td></tr>
      <tr id="rep-d-{{ d.id }}" data-drawer-group="debt-{{ d.id }}" class="collapse-card collapsed"><td colspan="6">
        <div class="sub-drawer">
          {% if d.outstanding_ghs > 0 %}
          <form method="post" style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:8px"><input type="hidden" name="action" value="repay"><input type="hidden" name="debt_id" value="{{ d.id }}"><input type="number" step="0.01" name="amount_ghs" placeholder="Pay GHS" required style="width:120px;margin:0"><input type="text" name="reference" placeholder="Ref" style="width:120px;margin:0"><button class="btn btn-sm" type="submit">Record Repayment</button></form>
          {% endif %}
          {% for rp in d.repayments %}
            <div style="display:flex;justify-content:space-between;align-items:center;padding:4px 0;border-bottom:1px solid var(--border);gap:8px;flex-wrap:wrap">
              <span>GHS {{ "{:,.2f}".format(rp.amount_ghs) }} → Bal GHS {{ "{:,.2f}".format(rp.balance_after_ghs) }} ({{ rp.reference }})</span>
              <form method="post" style="display:inline"><input type="hidden" name="action" value="delete_repayment"><input type="hidden" name="repayment_id" value="{{ rp.id }}"><button class="btn btn-danger btn-sm" type="submit">Del</button></form>
            </div>
          {% endfor %}
        </div>
      </td></tr>
      {% endfor %}
    </tbody></table>
  </div>
</section>
{% endblock %}
""",
    "templates/custody.html": """{% extends "base.html" %}
{% block title %}Client Custody — K-Ventures{% endblock %}
{% block heading %}🏦 Client Custody &amp; Automatic Balance Alerts{% endblock %}
{% block content %}
<section class="card section-card" id="sec-custody-kpis">
  <button type="button" class="section-head" onclick="toggleSection('sec-custody-kpis')">
    <span class="section-title">🏦 Custody Totals</span>
    <span class="section-meta"><span class="collapse-chevron">▾</span></span>
  </button>
  <div class="section-body">
    <div class="grid">
      <div class="card card-accent"><div class="label">Total Client Funds Held</div><div class="val">GHS {{ "{:,.2f}".format(total_custody) }}</div></div>
      <div class="card"><div class="label">Clients</div><div class="val">{{ accounts|length }}</div></div>
    </div>
  </div>
</section>
<section class="card section-card" id="sec-custody-add">
  <button type="button" class="section-head" onclick="toggleSection('sec-custody-add')">
    <span class="section-title">➕ Add Custody Client</span>
    <span class="section-meta"><span class="collapse-chevron">▾</span></span>
  </button>
  <div class="section-body">
    <form method="post" class="grid"><input type="hidden" name="action" value="add_account">
      <div><label>Client Name</label><input type="text" name="client_name" required></div>
      <div><label>Email (for alerts)</label><input type="email" name="email"></div>
      <div><label>Phone (for SMS alerts)</label><input type="text" name="phone"></div>
      <div><label>Opening Deposit (GHS)</label><input type="number" step="0.01" name="opening_balance" value="0"></div>
      <div><label>Notes</label><input type="text" name="notes"></div>
      <div style="display:flex;align-items:flex-end;padding-bottom:8px"><button class="btn" style="width:100%" type="submit">Add Client</button></div>
    </form>
  </div>
</section>
<section class="card section-card" id="sec-custody-accounts">
  <button type="button" class="section-head" onclick="toggleSection('sec-custody-accounts')">
    <span class="section-title">👥 Client Accounts</span>
    <span class="section-meta"><span class="badge">{{ accounts|length }}</span><span class="collapse-chevron">▾</span></span>
  </button>
  <div class="section-body table-wrap table-scroll">
    <table><thead><tr><th>Client</th><th>Contact</th><th>Balance</th><th>Actions</th></tr></thead><tbody>
      {% for a in accounts %}
      <tr>
        <td><strong>{{ a.client_name }}</strong></td>
        <td style="font-size:0.78rem">{{ a.email or '—' }}<br>{{ a.phone or '—' }}</td>
        <td><strong>GHS {{ "{:,.2f}".format(a.balance_ghs) }}</strong></td>
        <td class="row-actions">
          <button class="btn btn-sm" type="button" onclick="toggleDrawer('tx-c-{{ a.id }}', 'custody', {{ a.id }})">+ Tx / Alert</button>
          <button class="btn btn-sec btn-sm" type="button" onclick="toggleDrawer('edit-c-{{ a.id }}', 'custody', {{ a.id }})">Edit</button>
          <button class="btn btn-sec btn-sm" type="button" onclick="toggleDrawer('hist-c-{{ a.id }}', 'custody', {{ a.id }})">History ({{ a.transactions|length }})</button>
          <form method="post" style="display:inline" onsubmit="return confirm('Delete custody client?')"><input type="hidden" name="action" value="delete_account"><input type="hidden" name="account_id" value="{{ a.id }}"><button class="btn btn-danger btn-sm" type="submit">Del</button></form>
        </td>
      </tr>
      <tr id="tx-c-{{ a.id }}" data-drawer-group="custody-{{ a.id }}" class="collapse-card collapsed"><td colspan="4">
        <form method="post" class="sub-drawer"><input type="hidden" name="action" value="tx"><input type="hidden" name="account_id" value="{{ a.id }}">
          <div class="grid">
            <div><label>Type</label><select name="tx_type"><option value="deposit">deposit (+)</option><option value="withdrawal">withdrawal (-)</option><option value="fee">fee (-)</option><option value="adjustment">adjustment (+/-)</option></select></div>
            <div><label>Amount (GHS)</label><input type="number" step="0.01" name="amount_ghs" required></div>
            <div><label>Date</label><input type="date" name="tx_date" value="{{ today }}"></div>
            <div><label>Ref</label><input type="text" name="reference"></div>
            <div><label>Deposit-To / Recipient Name</label><input type="text" name="recipient_name" placeholder="Person to deposit to"></div>
            <div><label>Recipient Contact (Email)</label><input type="email" name="recipient_contact" placeholder="recipient@example.com"></div>
            <div><label>Recipient Phone</label><input type="text" name="recipient_phone" placeholder="+233..."></div>
            <div><label>Datestamp</label><input type="text" name="recipient_timestamp" value="{{ now_stamp }}"></div>
            <div><label>Notes</label><input type="text" name="notes"></div>
          </div>
          <label style="display:inline-flex;align-items:center;gap:6px;margin-bottom:8px">
            <input type="checkbox" name="cash_taken" value="1" style="width:auto;margin:0"> Cash taken / picked up by client or recipient
          </label><br>
          <button class="btn btn-sm" type="submit">Record &amp; Send Balance Alert</button>
        </form>
      </td></tr>
      <tr id="edit-c-{{ a.id }}" data-drawer-group="custody-{{ a.id }}" class="collapse-card collapsed"><td colspan="4">
        <form method="post" class="sub-drawer"><input type="hidden" name="action" value="edit_account"><input type="hidden" name="account_id" value="{{ a.id }}">
          <div class="grid">
            <div><label>Name</label><input type="text" name="client_name" value="{{ a.client_name }}"></div>
            <div><label>Email</label><input type="email" name="email" value="{{ a.email }}"></div>
            <div><label>Phone</label><input type="text" name="phone" value="{{ a.phone }}"></div>
            <div><label>Notes</label><input type="text" name="notes" value="{{ a.notes }}"></div>
          </div>
          <button class="btn btn-sm" type="submit">Save Client</button>
        </form>
      </td></tr>
      <tr id="hist-c-{{ a.id }}" data-drawer-group="custody-{{ a.id }}" class="collapse-card collapsed"><td colspan="4">
        <div class="sub-drawer">
          {% for t in a.transactions %}
            <div style="display:flex;justify-content:space-between;align-items:center;padding:6px 0;border-bottom:1px solid var(--border);gap:8px;flex-wrap:wrap">
              <div>
                <span>{{ t.tx_date }} | <strong>{{ t.tx_type }}</strong> {{ "%+.2f"|format(t.delta_ghs) }} | Bal: GHS {{ "{:,.2f}".format(t.balance_after_ghs) }} | Alert: <span class="badge">{{ t.alert_status }}</span></span>
                {% if t.recipient_name or t.recipient_phone or t.cash_taken %}
                  <div style="font-size:0.75rem;color:var(--muted);margin-top:2px">
                    To: {{ t.recipient_name or '—' }} ({{ t.recipient_phone or t.recipient_contact or '—' }}) @ {{ t.recipient_timestamp or '—' }}
                    {% if t.cash_taken %}<span class="badge badge-err">Cash Taken ({{ t.cash_taken_at }})</span>{% endif %}
                  </div>
                {% endif %}
              </div>
              <form method="post" style="display:inline"><input type="hidden" name="action" value="delete_tx"><input type="hidden" name="tx_id" value="{{ t.id }}"><button class="btn btn-danger btn-sm" type="submit">Del</button></form>
            </div>
          {% endfor %}
        </div>
      </td></tr>
      {% endfor %}
    </tbody></table>
  </div>
</section>
{% endblock %}
""",
    "templates/settings.html": """{% extends "base.html" %}
{% block title %}Integrations — K-Ventures{% endblock %}
{% block heading %}⚙️ Integrations &amp; Testing{% endblock %}
{% block content %}
<section class="card section-card" id="sec-int-status">
  <button type="button" class="section-head" onclick="toggleSection('sec-int-status')">
    <span class="section-title">🔌 Provider Status</span>
    <span class="section-meta"><span class="collapse-chevron">▾</span></span>
  </button>
  <div class="section-body">
    <div class="grid">
      <div class="card"><div class="label">✉️ Email Provider</div><div class="val" style="font-size:1.1rem">{{ status.email.mode | upper }}</div><p style="font-size:0.78rem;color:var(--muted)">From: {{ status.email.from_address }}</p></div>
      <div class="card"><div class="label">💬 Hubtel SMS</div><div class="val" style="font-size:1.1rem">{{ status.sms.mode | upper }}</div><p style="font-size:0.78rem;color:var(--muted)">Sender ID: {{ status.sms.sender_id }}</p></div>
    </div>
  </div>
</section>
<section class="card section-card" id="sec-int-email">
  <button type="button" class="section-head" onclick="toggleSection('sec-int-email')">
    <span class="section-title">✉️ Test Email Delivery</span>
    <span class="section-meta"><span class="collapse-chevron">▾</span></span>
  </button>
  <div class="section-body">
    <form method="post" class="form-inline-bar"><input type="hidden" name="action" value="test_email"><input type="email" name="test_email" value="{{ current_user.email }}" required><button class="btn" type="submit">Send Test Email</button></form>
  </div>
</section>
<section class="card section-card" id="sec-int-sms">
  <button type="button" class="section-head" onclick="toggleSection('sec-int-sms')">
    <span class="section-title">💬 Test SMS Delivery</span>
    <span class="section-meta"><span class="collapse-chevron">▾</span></span>
  </button>
  <div class="section-body">
    <form method="post" class="form-inline-bar"><input type="hidden" name="action" value="test_sms"><input type="text" name="test_phone" value="{{ current_user.phone }}" required><button class="btn btn-sec" type="submit">Send Test SMS</button></form>
  </div>
</section>
{% endblock %}
""",
    "templates/audit.html": """{% extends "base.html" %}
{% block title %}Audit Log — K-Ventures{% endblock %}
{% block heading %}🛡️ Audit Log{% endblock %}
{% block content %}
<section class="card section-card" id="sec-audit-table">
  <button type="button" class="section-head" onclick="toggleSection('sec-audit-table')">
    <span class="section-title">🛡️ System Audit Entries</span>
    <span class="section-meta"><span class="badge">{{ logs|length }}</span><span class="collapse-chevron">▾</span></span>
  </button>
  <div class="section-body table-wrap table-scroll" style="max-height:520px">
    <table><thead><tr><th>Time</th><th>User</th><th>Action</th><th>Details</th><th>Delete</th></tr></thead><tbody>
      {% for l in logs %}
      <tr>
        <td>{{ l.created_at | ghana }}</td><td>{{ l.user.name if l.user else 'System' }}</td><td><span class="badge">{{ l.action }}</span></td><td>{{ l.details }}</td>
        <td><form method="post" onsubmit="return confirm('Delete log?')"><input type="hidden" name="action" value="delete_log"><input type="hidden" name="log_id" value="{{ l.id }}"><button class="btn btn-danger btn-sm" type="submit">Del</button></form></td>
      </tr>
      {% endfor %}
    </tbody></table>
  </div>
</section>
{% endblock %}
""",
}


def generate_files():
    for rel, content in FILES.items():
        target = ROOT / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
    print(f"[OK] Generated {len(FILES)} pure-Python files in {ROOT.resolve()}")


def run_step(cmd, cwd, env=None):
    print(f"\n>>> {' '.join(cmd)}")
    subprocess.run(cmd, cwd=cwd, env=env, check=True)


def create_zip():
    zip_path = Path("kventures_py.zip")
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in ROOT.rglob("*"):
            if p.is_file() and "__pycache__" not in p.parts and p.suffix not in {".db", ".pyc"} and p.name != ".env":
                zf.write(p, p.relative_to(ROOT.parent))
    print(f"[OK] Created {zip_path.resolve()}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--zip", action="store_true")
    parser.add_argument("--no-run", action="store_true")
    args = parser.parse_args()

    generate_files()
    if not args.no_run:
        test_env = os.environ.copy()
        for k in ("RESEND_API_KEY", "SMTP_HOST", "SMTP_USER", "SMTP_PASSWORD", "HUBTEL_CLIENT_ID", "HUBTEL_CLIENT_SECRET", "HUBTEL_SENDER_ID"):
            test_env.pop(k, None)
        run_step([sys.executable, "-m", "pip", "install", "-r", "requirements.txt"], ROOT)
        run_step([sys.executable, "seed.py"], ROOT)
        run_step([sys.executable, "-m", "pytest", "-v"], ROOT, env=test_env)
    if args.zip:
        create_zip()
    print("\n[DONE] Run app with: cd kventures_py && python app.py")


if __name__ == "__main__":
    main()