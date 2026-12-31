import pytest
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


def test_employee_permissions_apply_to_sidebar_routes_and_daily_close(client, monkeypatch):
    reports = []

    def record_report(close, employees):
        reports.append((close.created_by_id, [employee.email for employee in employees]))
        return {"summary": "test report"}

    monkeypatch.setattr("app.broadcast_daily_close_report", record_report)
    login(client, "staff@test.com")
    assert b'data-label="Daily Close"' not in client.get("/attendance").data
    assert client.post("/daily-close", data={"action": "save_close"}).status_code == 403
    assert client.post("/employees", data={"action": "permissions", "emp_id": "2"}).status_code == 403

    owner = client.application.test_client()
    login(owner, "owner@test.com")
    assert b"Save permissions" in owner.get("/employees").data
    assert owner.post("/employees", data={
        "action": "permissions", "emp_id": "2",
        "sections": ["overview", "daily_close", "employees", "audit", "settings",
                     "payroll", "transactions", "debts", "custody"],
    }).status_code == 302

    page = client.get("/")
    assert page.status_code == 200
    assert b'data-label="Daily Close"' in page.data
    assert b"Recent Audit Activity" not in page.data
    for route in ("/employees", "/audit", "/settings", "/payroll", "/transactions", "/debts", "/custody"):
        assert client.get(route).status_code == 200
    assert b"Save permissions" not in client.get("/employees").data
    assert client.post("/employees", data={"action": "permissions", "emp_id": "2"}).status_code == 403
    assert client.post("/daily-close", data={"action": "delete_close"}).status_code == 403
    assert client.get("/daily-close").status_code == 200
    assert client.post("/daily-close", data={
        "action": "save_close", "close_date": "2026-12-26",
    }).status_code == 302
    assert reports == [(2, ["staff@test.com"])]
    assert b"2026-12-26" in client.get("/daily-close").data

    assert owner.post("/employees", data={"action": "permissions", "emp_id": "2"}).status_code == 302
    assert client.get("/daily-close").headers["Location"] == "/info"
    assert client.post("/daily-close", data={"action": "save_close"}).status_code == 403
    assert owner.post("/employees", data={"action": "delete", "emp_id": "2"}).status_code == 302
    assert not db.session.get(User, 2)


def test_account_activity_adds_and_reverses_payments(client, monkeypatch):
    from models import CustodyAccount, CustodyTransaction, DebtRecord, DebtRepayment

    monkeypatch.setattr("app.send_custody_balance_alert", lambda *args, **kwargs: "mock_sent")
    login(client, "owner@test.com")

    def post(route, action, **fields):
        response = client.post(route, data={"action": action, **fields})
        assert response.status_code == 302

    post("/debts", "add", counterparty="Client", principal_ghs="300")
    post("/debts", "repay", debt_id=1, amount_ghs="80")
    post("/debts", "advance", debt_id=1, amount_ghs="100")
    post("/debts", "repay", debt_id=1, amount_ghs="20")
    debt = db.session.get(DebtRecord, 1)
    assert (debt.principal_ghs, debt.repaid_ghs, debt.outstanding_ghs) == (400, 100, 300)
    assert b"Additional funds" in client.get("/debts").data

    post("/debts", "delete_repayment", repayment_id=1)
    assert db.session.get(DebtRepayment, 3).balance_after_ghs == 380
    post("/debts", "delete_repayment", repayment_id=2)
    assert (debt.principal_ghs, debt.repaid_ghs, debt.outstanding_ghs) == (300, 20, 280)
    post("/debts", "delete_repayment", repayment_id=2)
    assert debt.principal_ghs == 300

    post("/custody", "add_account", client_name="Client", opening_balance="345")
    post("/custody", "tx", account_id=1, tx_type="deposit", amount_ghs="50", reference="PART-1")
    post("/custody", "tx", account_id=1, tx_type="withdrawal", amount_ghs="100")
    account = db.session.get(CustodyAccount, 1)
    assert account.balance_ghs == 295
    assert b"PART-1" in client.get("/custody").data
    post("/custody", "delete_tx", tx_id=2)
    assert account.balance_ghs == 245
    assert db.session.get(CustodyTransaction, 3).balance_after_ghs == 245
    post("/custody", "delete_tx", tx_id=3)
    assert account.balance_ghs == 345


def test_deleting_debt_preserves_ledger_with_foreign_keys_enabled(client):
    from models import DebtRecord, DebtRepayment, TransactionLedger

    db.session.execute(db.text("PRAGMA foreign_keys=ON"))
    debt = DebtRecord(counterparty="Test", direction="receivable", principal_ghs=100)
    db.session.add(debt)
    db.session.flush()
    db.session.add(DebtRepayment(debt_id=debt.id, amount_ghs=20))
    ledger = TransactionLedger(debt_id=debt.id, tx_date="2026-12-31", tx_type="debt_repayment")
    db.session.add(ledger)
    db.session.commit()
    debt_id, ledger_id = debt.id, ledger.id
    login(client, "owner@test.com")
    assert client.post("/debts", data={"action": "delete", "debt_id": debt_id}).status_code == 302
    assert db.session.get(DebtRecord, debt_id) is None
    assert DebtRepayment.query.filter_by(debt_id=debt_id).count() == 0
    assert db.session.get(TransactionLedger, ledger_id).debt_id is None


def test_delegated_debt_activity_sends_notice(client, monkeypatch):
    from models import DebtRecord

    notices = []
    monkeypatch.setattr("app.send_debt_activity_notice",
                        lambda debt, label, amount: notices.append((debt.outstanding_ghs, label, amount)) or "mock_sent")
    debt = DebtRecord(counterparty="Test", direction="receivable", principal_ghs=100)
    db.session.add(debt)
    db.session.commit()
    debt_id = debt.id
    owner = client.application.test_client()
    login(owner, "owner@test.com")
    login(client, "staff@test.com")
    assert owner.post("/employees", data={"action": "permissions", "emp_id": 2,
                      "sections": ["debts", "debts_activity"]}).status_code == 302
    assert b"Record Payment" in client.get("/debts").data
    assert client.post("/debts", data={"action": "repay", "debt_id": debt_id,
                       "amount_ghs": 25}).status_code == 302
    assert notices == [(75, "Part payment", 25)]
    assert client.post("/debts", data={"action": "delete", "debt_id": debt_id}).status_code == 403


def test_first_visit_redirects_without_expired_session_notice(client):
    response = client.get("/", follow_redirects=True)
    assert response.status_code == 200
    assert b"Please sign in again" not in response.data
    assert b"Session expired" not in response.data
