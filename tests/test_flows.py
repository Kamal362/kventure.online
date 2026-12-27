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
