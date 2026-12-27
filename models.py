from datetime import datetime, timezone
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


class EmployeeAccess(db.Model):
    __tablename__ = "employee_access"
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), primary_key=True)
    sections = db.Column(db.JSON, nullable=False)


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
