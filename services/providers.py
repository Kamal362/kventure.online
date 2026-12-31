import os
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

    akoma_key = _cfg("AKOMASMS_API_KEY")
    akoma_sender = _cfg("AKOMASMS_SENDER_ID")
    sms = {
        "provider": "hubtel",
        "label": "Hubtel",
        "configured": has_hubtel,
        "mode": "live" if has_hubtel else "mock",
        "sender_id": _cfg("HUBTEL_SENDER_ID", "KVentures"),
    }
    if akoma_key or akoma_sender:
        configured = bool(akoma_key and akoma_sender)
        sms = {
            "provider": "akomasms",
            "label": "AkomaSMS",
            "configured": configured,
            "mode": "live" if configured else "setup required",
            "sender_id": akoma_sender,
        }

    return {
        "email": {
            "configured": has_resend or has_smtp,
            "mode": email_mode,
            "from_address": _cfg("RESEND_FROM_EMAIL", "onboarding@resend.dev") if has_resend else (smtp_user or "mock"),
        },
        "sms": sms,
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


def _send_akomasms(api_key: str, sender: str, phone: str, body: str) -> str:
    if not api_key or not sender:
        return "failed_akomasms_setup"
    recipient = _normalize_gh_phone(phone)
    if not recipient.isascii() or not recipient.isdigit() or not 8 <= len(recipient) <= 15:
        return "failed_akomasms_invalid_phone"

    try:
        response = requests.post(
            "https://akomasms.com/api/v1/sms/send",
            headers={"x-api-key": api_key},
            json={"sender": sender, "message": body, "recipients": [recipient]},
            timeout=12,
            allow_redirects=False,
        )
    except requests.exceptions.ProxyError:
        return "failed_akomasms_proxy_check_allowlist"
    except requests.exceptions.Timeout:
        return "failed_akomasms_timeout_check_dashboard"
    except requests.exceptions.RequestException:
        return "failed_akomasms_connection"

    if not 200 <= response.status_code < 300:
        return f"failed_akomasms_http_{response.status_code}"
    try:
        result = response.json()
    except ValueError:
        return "failed_akomasms_unexpected_response"
    if not isinstance(result, dict):
        return "failed_akomasms_unexpected_response"
    if result.get("success") is False or result.get("error") or result.get("errors"):
        return "failed_akomasms_rejected"
    return "sent_akomasms"


def send_sms_notice(to_phone: str, body: str) -> str:
    if not to_phone:
        return "skipped_no_phone"

    akoma_key = _cfg("AKOMASMS_API_KEY")
    akoma_sender = _cfg("AKOMASMS_SENDER_ID")
    if akoma_key or akoma_sender:
        return _send_akomasms(akoma_key, akoma_sender, to_phone, body)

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


def _send_debt_notice(debt, subject, message, channel="both"):
    parts = []
    if channel in {"email", "both"} and debt.contact_email:
        parts.append("email:" + send_email_notice(debt.contact_email, subject, message))
    if channel in {"sms", "both"} and debt.contact_phone:
        parts.append("sms:" + send_sms_notice(debt.contact_phone, message))
    return " | ".join(parts) if parts else "skipped_no_contact"


def send_debt_reminder(debt, channel: str = "both") -> str:
    due = f" is due on {debt.due_date}" if debt.due_date else " has no scheduled due date"
    message = (
        f"Hi {debt.counterparty},\n\n"
        f"This is a reminder that the outstanding balance of GHS {debt.outstanding_ghs:,.2f} for K-Ventures{due}. "
        "Please let me know once the payment has been processed.\nThank you"
    )
    return _send_debt_notice(debt, "K-Ventures Payment Reminder", message, channel)


def send_debt_activity_notice(debt, activity, amount):
    message = (
        f"Hi {debt.counterparty},\n\n"
        f"Your K-Ventures account activity was updated: {activity}, GHS {amount:,.2f}. "
        f"Your outstanding balance is GHS {debt.outstanding_ghs:,.2f}.\nThank you"
    )
    return _send_debt_notice(debt, "K-Ventures Account Activity", message)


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
    extra = f"\nRecipient/Deposit To: {recipient_info}" if recipient_info else ""
    cash_line = "\nCash pickup: YES (cash taken by client/recipient)" if cash_taken else ""
    msg = (
        f"K-Ventures Custody Alert\n"
        f"Hello {account.client_name}, a {tx_type} ({delta_ghs:+,.2f} GHS) was recorded.\n"
        f"Previous balance: GHS {balance_before:,.2f}\n"
        f"New balance:      GHS {balance_after:,.2f}\n"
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
        f"K-Ventures Daily Close Report ({daily_close.close_date})\n"
        f"----------------------------------------\n"
        f"Physical Cash:     GHS {daily_close.physical_cash:,.2f}\n"
        f"Bank Cash:         GHS {daily_close.bank_cash:,.2f}\n"
        f"Digital Wallets:   GHS {daily_close.wallet_total:,.2f}\n"
        f"Receivables:       GHS {daily_close.receivables:,.2f}\n"
        f"Payables:          GHS {daily_close.payables:,.2f}\n"
        f"Closing Equity:    GHS {daily_close.closing_equity:,.2f}\n"
        f"Subsequent P&L:    GHS {daily_close.subsequent_pnl:+,.2f}\n"
        f"Operating Result:  GHS {daily_close.operating_result:+,.2f}\n"
        f"Notes: {daily_close.notes or 'None'}\n"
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
