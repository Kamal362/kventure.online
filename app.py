import csv
import io
import math
import secrets
from datetime import datetime
from functools import wraps
from pathlib import Path

from flask import (
    Flask, Response, abort, flash, redirect, send_from_directory,
    render_template, request, session, url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename

from config import Config, load_dotenv
from models import (
    Attendance, AuditLog, CustodyAccount, CustodyTransaction,
    DailyClose, DailyCloseWallet, DebtRecord, DebtRepayment,
    EmployeeAccess, PayrollRecord, TransactionLedger, User, Wallet, db,
)
from services.accounting import compute_daily_close_metrics, compute_subsequent_pnl
from services.providers import (
    broadcast_daily_close_report, get_integration_status,
    send_custody_balance_alert, send_debt_reminder,
    send_debt_activity_notice, send_email_notice, send_sms_notice,
)

BASE_DIR = Path(__file__).resolve().parent
ALLOWED_AVATAR_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".gif"}

NAV_SECTIONS = (
    ("overview", "overview", "Overview", "📊"),
    ("daily_close", "daily_close_page", "Daily Close", "🧾"),
    ("transactions", "transactions_page", "Sub-Tx P&L", "📈"),
    ("attendance", "attendance_page", "Attendance", "🕒"),
    ("employees", "employees_page", "Employees", "👥"),
    ("payroll", "payroll_page", "Payroll", "💵"),
    ("debts", "debts_page", "Debts & Alerts", "💳"),
    ("custody", "custody_page", "Custody", "🏦"),
    ("settings", "settings_page", "Integrations", "⚙️"),
    ("audit", "audit_page", "Audit Log", "🛡️"),
    ("profile", "profile_page", "Profile", "👤"),
    ("public_info", "public_info", "Public Info", "ℹ️"),
)
DEFAULT_EMPLOYEE_SECTIONS = frozenset({"attendance", "profile", "public_info"})
SECTION_KEYS = frozenset(section[0] for section in NAV_SECTIONS)
ACCOUNT_ACTIVITY_PERMISSIONS = {
    "debts_activity": "Manage debtor activity",
    "custody_activity": "Manage custody activity",
}


def employee_sections(user_id):
    access = db.session.get(EmployeeAccess, user_id)
    return frozenset(access.sections) if access else DEFAULT_EMPLOYEE_SECTIONS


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


def _activity_amount():
    try:
        amount = float(request.form.get("amount_ghs", ""))
    except ValueError:
        return 0.0
    return round(amount, 2) if math.isfinite(amount) else 0.0


def _recompute_debt_activity(debt):
    entries = DebtRepayment.query.filter_by(debt_id=debt.id).order_by(DebtRepayment.id).all()
    running = round(debt.principal_ghs - debt.repaid_ghs + sum(entry.amount_ghs for entry in entries), 2)
    for entry in entries:
        running = round(running - entry.amount_ghs, 2)
        entry.balance_after_ghs = running


def _recompute_custody_account(account: CustodyAccount, opening_balance=0.0):
    txs = CustodyTransaction.query.filter_by(account_id=account.id).order_by(CustodyTransaction.id.asc()).all()
    running = opening_balance
    for tx in txs:
        tx.balance_before_ghs = round(running, 2)
        running = round(running + float(tx.delta_ghs or 0.0), 2)
        tx.balance_after_ghs = running
    account.balance_ghs = running


def create_app(test_config=None):
    load_dotenv(BASE_DIR / ".env", override=False)
    app = Flask(__name__)
    app.config.from_object(Config)
    if test_config:
        app.config.update(test_config)

    db.init_app(app)
    app.jinja_env.filters["ghana"] = fmt_ghana

    with app.app_context():
        Path(app.config["AVATAR_DIR"]).mkdir(parents=True, exist_ok=True)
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
        user = current_user()
        allowed = visible_sections(user)
        return {
            "current_user": user,
            "is_owner": bool(user and user.role == "owner"),
            "sidebar_sections": [section for section in NAV_SECTIONS if section[0] in allowed],
            "home_endpoint": home_endpoint(user),
            "can_manage_debt_activity": can_manage_activity(user, "debts"),
            "can_manage_custody_activity": can_manage_activity(user, "custody"),
        }

    def visible_sections(user):
        if user is None:
            return {"public_info"}
        return SECTION_KEYS if user.role == "owner" else employee_sections(user.id)

    def daily_report_recipients():
        employees = User.query.filter_by(role="employee", is_active=True, is_archived=False).all()
        return [employee for employee in employees if "daily_close" in employee_sections(employee.id)]

    def home_endpoint(user):
        allowed = visible_sections(user)
        return next((endpoint for key, endpoint, _, _ in NAV_SECTIONS if key in allowed), "public_info")

    def can_manage_activity(user, section):
        return bool(user and (user.role == "owner" or
            {section, f"{section}_activity"} <= employee_sections(user.id)))

    def section_required(section, *employee_actions, activity_actions=()):
        def decorate(fn):
            @login_required
            @wraps(fn)
            def wrapper(user, *args, **kwargs):
                if user.role != "owner":
                    if section not in employee_sections(user.id):
                        if request.method == "POST":
                            abort(403)
                        flash("You do not have access to this section.", "error")
                        return redirect(url_for(home_endpoint(user)))
                    if request.method == "POST":
                        action = request.form.get("action")
                        delegated = action in activity_actions and can_manage_activity(user, section)
                        if action not in employee_actions and not delegated:
                            abort(403)
                return fn(user, *args, **kwargs)
            return wrapper
        return decorate

    def login_required(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            user = current_user()
            if not user:
                if session.pop("user_id", None) is not None:
                    flash("Please sign in again to continue.", "error")
                return redirect(url_for("login"))
            return fn(user, *args, **kwargs)
        return wrapper

    @app.get("/health")
    def health():
        return {"status": "ok"}

    @app.get("/avatars/<name>")
    @login_required
    def avatar_file(user, name):
        return send_from_directory(app.config["AVATAR_DIR"], name)

    def owner_required(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            user = current_user()
            if not user:
                if session.pop("user_id", None) is not None:
                    flash("Please sign in again to continue.", "error")
                return redirect(url_for("login"))
            if user.role != "owner":
                flash("Owner permission required.", "error")
                return redirect(url_for(home_endpoint(user)))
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
                return redirect(url_for(home_endpoint(user)))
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
                        f"Hello {user.name},\n\nToken: {token}\nReset URL: {Config.BASE_URL}/reset",
                    )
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
        return render_template("reset.html")

    @app.route("/profile", methods=["GET", "POST"])
    @section_required("profile", "update_info", "change_password")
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
                        avatar.save(Path(app.config["AVATAR_DIR"]) / fname)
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
    @section_required("overview")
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
        recent_logs = AuditLog.query.order_by(AuditLog.created_at.desc()).limit(50).all() if user.role == "owner" else []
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
    @section_required("daily_close", "save_close")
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
                    res = broadcast_daily_close_report(dc, daily_report_recipients())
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

                    email_res = broadcast_daily_close_report(dc, daily_report_recipients())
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
    @section_required("transactions")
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
    @section_required("attendance", "clock_in", "clock_out")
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
    @section_required("employees")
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
                    em_status = send_email_notice(email, "You're invited to K-Ventures", f"Hello {name},\n\nActivate here:\n{setup_url}\n")
                    log_action(user.id, "employee_invited", f"{email} ({em_status})")
                    flash(f"Invited {name}. Email status: {em_status}. Setup URL: {setup_url}", "success")
            elif action == "permissions":
                employee = db.session.get(User, request.form.get("emp_id", type=int) or 0)
                sections = set(request.form.getlist("sections"))
                if not employee or employee.role != "employee" or not sections <= SECTION_KEYS.union(ACCOUNT_ACTIVITY_PERMISSIONS):
                    abort(400)
                access = db.session.get(EmployeeAccess, employee.id)
                if access is None:
                    access = EmployeeAccess(user_id=employee.id)
                    db.session.add(access)
                access.sections = sorted(sections)
                log_action(user.id, "employee_permissions_updated", f"{employee.email}: {', '.join(access.sections)}")
                flash(f"Updated permissions for {employee.name}.", "success")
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
                    access = db.session.get(EmployeeAccess, emp.id)
                    if access:
                        db.session.delete(access)
                        db.session.flush()
                    db.session.delete(emp)
                    db.session.commit()
                    log_action(user.id, "employee_deleted", email)
                    flash(f"Deleted {email}.", "success")
            return redirect(url_for("employees_page"))

        employees = User.query.order_by(User.id.asc()).all()
        permissions = {}
        if user.role == "owner":
            permissions = {access.user_id: access.sections for access in EmployeeAccess.query.all()}
        return render_template(
            "employees.html", page="employees", employees=employees,
            nav_sections=NAV_SECTIONS, permissions=permissions, default_sections=DEFAULT_EMPLOYEE_SECTIONS,
            activity_permissions=ACCOUNT_ACTIVITY_PERMISSIONS,
        )

    # --- Payroll ---
    @app.route("/payroll", methods=["GET", "POST"])
    @section_required("payroll")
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
                    em = send_email_notice(emp.email, f"K-Ventures Salary Notice — {month}", f"Hello {emp.name},\n\nSalary {month}: GHS {amount:,.2f} ({status}). Ref: {ref or 'N/A'}")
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
    @section_required("debts", activity_actions=("repay", "advance", "delete_repayment"))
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
                d = db.session.get(DebtRecord, int(request.form.get("debt_id", 0)), with_for_update=True)
                if d:
                    d.counterparty = (request.form.get("counterparty") or d.counterparty).strip()
                    d.contact_email = (request.form.get("contact_email") or "").strip().lower()
                    d.contact_phone = (request.form.get("contact_phone") or "").strip()
                    d.due_date = (request.form.get("due_date") or "").strip()
                    d.direction = request.form.get("direction", d.direction)
                    pool = request.form.get("money_pool", d.money_pool)
                    d.money_pool = pool if pool in {"reserve", "active"} else "active"
                    d.principal_ghs = float(request.form.get("principal_ghs") or d.principal_ghs)
                    _recompute_debt_activity(d)
                    d.notes = (request.form.get("notes") or "").strip()
                    db.session.commit()
                    log_action(user.id, "debt_edited", d.counterparty)
                    flash("Debt record updated.", "success")
            elif action == "delete":
                debt_id = request.form.get("debt_id", type=int)
                debt = db.session.get(DebtRecord, debt_id, with_for_update=True) if debt_id else None
                if debt:
                    # Keep ledger history while removing its link to the deleted account.
                    db.session.execute(db.update(TransactionLedger).where(
                        TransactionLedger.debt_id == debt.id
                    ).values(debt_id=None))
                    db.session.delete(debt)
                    log_action(user.id, "debt_deleted", debt.counterparty)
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
            elif action in {"repay", "advance"}:
                debt_id = request.form.get("debt_id", type=int)
                debt = db.session.get(DebtRecord, debt_id, with_for_update=True) if debt_id else None
                amount = _activity_amount()
                is_advance = action == "advance"
                if debt and amount > 0 and (is_advance or amount <= debt.outstanding_ghs):
                    if is_advance:
                        debt.principal_ghs = round(debt.principal_ghs + amount, 2)
                    else:
                        debt.repaid_ghs = round(debt.repaid_ghs + amount, 2)
                    reference = (request.form.get("reference") or "").strip()[:120]
                    pool = request.form.get("money_pool") or debt.money_pool
                    pool = pool if pool in {"reserve", "active"} else "active"
                    label = "Additional funds" if is_advance else "Part payment"
                    # A negative payment is an advance and increases the balance.
                    entry = DebtRepayment(
                        debt_id=debt.id, amount_ghs=-amount if is_advance else amount,
                        balance_after_ghs=debt.outstanding_ghs, money_pool=pool, reference=reference,
                    )
                    db.session.add(entry)
                    db.session.add(TransactionLedger(
                        tx_date=today, tx_type="debt_advance" if is_advance else "debt_repayment",
                        money_pool=pool, amount_ghs=0.0, counterparty=debt.counterparty,
                        reference=reference, notes=f"{label}: GHS {amount:,.2f} (Balance: GHS {debt.outstanding_ghs:,.2f})",
                        debt_id=debt.id, created_by_id=user.id,
                    ))
                    log_action(user.id, "debt_advanced" if is_advance else "debt_repaid", f"{debt.counterparty}: GHS {amount:,.2f}")
                    notice = send_debt_activity_notice(debt, label, amount)
                    log_action(user.id, "debt_activity_notice", notice)
                    flash(f"Recorded {label.lower()}. Outstanding: GHS {debt.outstanding_ghs:,.2f}. Notice: {notice}", "success")
                else:
                    flash("Enter a positive amount. A payment cannot exceed the outstanding balance.", "error")
            elif action == "delete_repayment":
                entry_id = request.form.get("repayment_id", type=int)
                debt_id = db.session.scalar(db.select(DebtRepayment.debt_id).filter_by(id=entry_id))
                debt = db.session.get(DebtRecord, debt_id, with_for_update=True) if debt_id else None
                entry = db.session.get(DebtRepayment, entry_id) if debt else None
                if entry:
                    if entry.amount_ghs < 0:
                        principal = round(debt.principal_ghs + entry.amount_ghs, 2)
                        if principal < debt.repaid_ghs:
                            flash("Remove the related payments before removing this advance.", "error")
                            return redirect(url_for("debts_page"))
                        debt.principal_ghs = principal
                    else:
                        debt.repaid_ghs = max(0.0, round(debt.repaid_ghs - entry.amount_ghs, 2))
                    db.session.delete(entry)
                    db.session.flush()
                    _recompute_debt_activity(debt)
                    log_action(user.id, "debt_activity_removed", f"{debt.counterparty}: #{entry_id}, GHS {abs(entry.amount_ghs):,.2f}")
                    label = "Additional funds removed" if entry.amount_ghs < 0 else "Part payment removed"
                    notice = send_debt_activity_notice(debt, label, abs(entry.amount_ghs))
                    log_action(user.id, "debt_activity_notice", notice)
                    flash(f"Activity removed and balance recalculated. Notice: {notice}", "success")
            return redirect(url_for("debts_page"))

        debts = DebtRecord.query.order_by(DebtRecord.created_at.desc()).all()
        active_total = sum(d.outstanding_ghs for d in debts if d.money_pool == "active")
        reserve_total = sum(d.outstanding_ghs for d in debts if d.money_pool == "reserve")
        due_count = sum(1 for d in debts if d.outstanding_ghs > 0 and d.due_date and d.due_date <= today)
        return render_template("debts.html", page="debts", debts=debts, active_total=active_total, reserve_total=reserve_total, due_count=due_count, today=today)

    # --- Client Custody & Automatic Balance Alerts ---
    @app.route("/custody", methods=["GET", "POST"])
    @section_required("custody", activity_actions=("tx", "delete_tx"))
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
                account_id = request.form.get("account_id", type=int)
                acc = db.session.get(CustodyAccount, account_id, with_for_update=True) if account_id else None
                tx_type = request.form.get("tx_type", "deposit")
                amount = _activity_amount()
                if not acc or not amount or tx_type not in {"deposit", "withdrawal", "fee", "adjustment"} or (amount < 0 and tx_type != "adjustment"):
                    flash("Choose a valid activity and enter a positive amount. Adjustments may be negative.", "error")
                    return redirect(url_for("custody_page"))
                delta = -amount if tx_type in {"withdrawal", "fee"} else amount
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
                tx_id = request.form.get("tx_id", type=int)
                account_id = db.session.scalar(db.select(CustodyTransaction.account_id).filter_by(id=tx_id))
                account = db.session.get(CustodyAccount, account_id, with_for_update=True) if account_id else None
                tx = db.session.get(CustodyTransaction, tx_id) if account else None
                if tx:
                    opening = round(account.balance_ghs - sum(item.delta_ghs for item in account.transactions), 2)
                    db.session.delete(tx)
                    db.session.flush()
                    _recompute_custody_account(account, opening)
                    log_action(user.id, "custody_tx_deleted", f"#{tx_id}")
                    flash("Activity removed and balance recalculated.", "success")
            return redirect(url_for("custody_page"))

        accounts = CustodyAccount.query.order_by(CustodyAccount.client_name.asc()).all()
        total_custody = sum(a.balance_ghs for a in accounts)
        return render_template("custody.html", page="custody", accounts=accounts, total_custody=total_custody, today=today, now_stamp=now_stamp)

    # --- Settings ---
    @app.route("/settings", methods=["GET", "POST"])
    @section_required("settings")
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
    @section_required("audit")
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
