# K‑Ventures

K‑Ventures is an internal operations app for a mobile money business in Jasikan‑Buem, Ghana. It records attendance, daily cash and wallet balances, payroll, debts, and money held for customers. Monetary entries use Ghana cedis (GHS), and the business timezone is Africa/Accra.

## Deployment at a glance

| Item | Configuration |
|---|---|
| Python deployment | [kamal362.pythonanywhere.com](https://kamal362.pythonanywhere.com/) |
| Business domain | [www.kventures.online](https://www.kventures.online/) serves the earlier Sites app. A domain cutover to PythonAnywhere has not been confirmed. |
| Source | [Kamal362/kventure.online](https://github.com/Kamal362/kventure.online), branch `main`. This README was checked against commit `0e4680b`. |
| Runtime | Python 3.13, Flask, Jinja templates, CSS and JavaScript. SQLAlchemy reads and writes SQLite. |
| Web server | PythonAnywhere’s hosted WSGI server imports `wsgi:app`. The separate Render configuration uses Gunicorn. |
| Database and profile images | `/home/kamal362/kventures-data/kventures.db` and `/home/kamal362/kventures-data/avatars/` |
| Email | Resend HTTP API, with an optional SMTP alternative in the code |
| SMS | Hubtel HTTP API when configured |
| Health check | [Check PythonAnywhere health](https://kamal362.pythonanywhere.com/health). Expected response is `{"status":"ok"}`. |

### Why PythonAnywhere

The Python rewrite needs a host that runs Flask and keeps SQLite and uploaded profile images on disk. PythonAnywhere’s free account supports one web app and 512 MiB of disk space. Its native WSGI hosting runs the Flask app directly. The free app uses a PythonAnywhere subdomain and has a one-month expiry period, so check the renewal date in the Web tab. Outbound connections are restricted to approved destinations. Custom domains require a paid PythonAnywhere plan. [Free account features](https://help.pythonanywhere.com/pages/FreeAccountsFeatures/) · [Custom domains](https://help.pythonanywhere.com/pages/CustomDomains/) · [Outbound allowlist](https://www.pythonanywhere.com/whitelist/)

Render was the first deployment target. The included Blueprint uses a paid Starter service and persistent disk. The plan stopped at billing setup. Render Free can run Flask, but its local filesystem is temporary, which puts this app’s SQLite records and profile images at risk. [Render free-tier limits](https://render.com/docs/free)

## Features and access

| Area | What it does |
|---|---|
| Overview | Summarizes closes, operating results, open shifts, due debts, custody balances, and transaction P&L. Charts up to 30 closes. |
| Daily close and wallets | Records physical cash, bank cash, wallet balances, receivables, payables, owner contributions and withdrawals. Manages wallet fields and close history. A saved close can trigger a team email report. |
| Transactions | Records business transactions and tracks their profit or loss. |
| Attendance | Users clock themselves in and out. The browser can supply location at clock-in. Employees see their own shifts. The owner sees team records and can edit, close or delete attendance records. |
| Employees and accounts | Owner invites staff, updates employee profiles and manages access. Users activate their accounts, sign in, edit profiles and request password resets. |
| Payroll | Records salary payments and notification results. Make the actual payment separately before recording it. |
| Debts | Tracks debts owed in either direction, repayments, due dates and reminders. |
| Custody | Tracks money held for customers, deposits, withdrawals and balances. Supports balance alerts. |
| Settings and audit | Shows provider configuration, sends test messages and displays logged account and business actions. |
| CSV exports | Exports closes, attendance, payroll, debts, transactions and custody for authorized users. |
| Public information | The `/info` page describes the business. |

The server enforces sign-in and owner access. Use a separate employee account for each staff member. The repository contains a documents template, but this revision has no active Flask route for Google Drive uploads.

### Daily close calculations

- **Closing equity** = physical cash + bank cash + wallet balances + receivables − payables.
- **Operating result** = closing equity − opening equity − owner contributions + owner withdrawals + subsequent transaction P&L.
- **Subsequent transaction P&L** = positive transaction amounts minus the absolute value of negative transaction amounts.

The calculation is implemented in `services/accounting.py`. Record internal transfers consistently on both sides to avoid counting the same funds twice.

## Local development

Use test data and an isolated database. From the repository root on Linux or macOS:

```bash
python3.13 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pytest -q
flask --app app:create_app run --debug
```

On Windows, create the virtual environment with `py -3.13 -m venv .venv` and activate it with `.venv\Scripts\activate` in Command Prompt. The local server opens at `http://127.0.0.1:5000`. Use the hosted WSGI entry point for deployment.

## PythonAnywhere setup

For an existing deployment, use the [PythonAnywhere Web dashboard](https://www.pythonanywhere.com/web_app_setup/) to review the virtual environment, WSGI configuration and error logs. For a fresh deployment, run these commands in a PythonAnywhere Bash console:

```bash
cd ~
git clone https://github.com/Kamal362/kventure.online.git kventures
python3.13 -m venv ~/.virtualenvs/kventures
source ~/.virtualenvs/kventures/bin/activate
cd ~/kventures
python -m pip install -r requirements.txt
mkdir -p ~/kventures-data/avatars
umask 077
test -s ~/.kventures-secret || python -c "import secrets; print(secrets.token_urlsafe(48))" > ~/.kventures-secret
```

In **Web → Add a new web app**, choose **Manual configuration** and **Python 3.13** for a new app. Set the virtual environment to `/home/kamal362/.virtualenvs/kventures`. Use the following WSGI configuration. [PythonAnywhere Flask setup](https://help.pythonanywhere.com/pages/Flask/)

```python
import os
import sys
from pathlib import Path

home = Path("/home/kamal362")
sys.path.insert(0, str(home / "kventures"))

os.environ["SECRET_KEY"] = (home / ".kventures-secret").read_text().strip()
os.environ["DATABASE_URL"] = "sqlite:////home/kamal362/kventures-data/kventures.db"
os.environ["AVATAR_DIR"] = "/home/kamal362/kventures-data/avatars"
os.environ["BASE_URL"] = "https://kamal362.pythonanywhere.com"

from wsgi import app as application
```

Click **Web → Reload**, then check `/health` and `/login`. A new database needs an owner account before anyone can sign in. Create the first owner through a private Bash console using the Flask application context and `werkzeug.security.generate_password_hash`. Enter the password interactively and use the same database path as WSGI. Then invite staff from **Employees**. Reuse the existing owner account on a database that already has one.

## Environment and notifications

Use a private `~/kventures/.env` for optional integration settings. Restrict it with `chmod 600 ~/kventures/.env`. The app loads it through python-dotenv. Values already set by WSGI take precedence. Keep actual credentials and SQLite files out of Git and chat.

| Variable | Purpose |
|---|---|
| `SECRET_KEY` | Production session and CSRF secret. WSGI requires at least 32 characters. Keep it stable across reloads. |
| `DATABASE_URL` | SQLAlchemy database URI. Use four slashes for an absolute SQLite path. |
| `AVATAR_DIR` | Writable directory for profile images. |
| `BASE_URL` | Public app origin used in invitation and recovery links. |
| `APP_TIMEZONE` | Business timezone. Defaults to `Africa/Accra`. |
| `RESEND_API_KEY`, `RESEND_FROM_EMAIL` | Resend sending key and From address. |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_USE_TLS`, `SMTP_FROM_EMAIL` | Optional SMTP configuration when Resend is absent. Check hosting rules before using SMTP. |
| `HUBTEL_CLIENT_ID`, `HUBTEL_CLIENT_SECRET`, `HUBTEL_SENDER_ID` | Optional SMS credentials and sender ID. Confirm the outbound endpoint is allowed and test before relying on it. |

### Resend email

1. Add `kventures.online` in Resend and add its supplied DNS records in Namecheap. Keep the website DNS records in place.
2. Create a **Sending access** key restricted to the verified sending domain.
3. Save the key as `RESEND_API_KEY` and use `RESEND_FROM_EMAIL="K-Ventures <notifications@kventures.online>"` if that address belongs to your verified domain.
4. Reload PythonAnywhere and use **Settings → Send Test Email** with an address you control. Check the provider result and inbox.

Resend handles email such as account invitations, password recovery, payroll notices, daily close reports and applicable reminders. PythonAnywhere’s allowlist includes `api.resend.com`. A `mock_sent` result indicates a simulation. [Resend domains](https://resend.com/domains) · [API key permissions](https://resend.com/docs/dashboard/api-keys/permissions) · [PythonAnywhere allowlist](https://www.pythonanywhere.com/whitelist/)

## Maintenance and troubleshooting

| Symptom | Check |
|---|---|
| `/health` fails or the page returns 500 | Open the PythonAnywhere **Web → Error log**. Check the Python version, virtualenv, WSGI import, session secret and data-directory permissions. |
| Owner sign-in fails | Confirm the account was created in the same SQLite file the web app uses. Check whether the account is active. |
| Email shows `mock_sent` or fails | Confirm that the web process loaded the Resend settings after Reload, the sender domain is verified, and the sending key can send from it. Check provider logs for the test attempt. |
| Invite link opens another host | Set `BASE_URL` to the actual HTTPS address and reload before issuing another link. |
| Mobile layout changes are missing | Check the deployed `static/styles.css` and refresh in a private tab. Direct server edits need to be committed separately if you want them in Git. |

For updates, back up the SQLite database and profile images first. Check `git status --short` on PythonAnywhere for local changes, including mobile CSS edits, before pulling. Run the tests against sample data, update dependencies when needed, click **Reload**, and verify health, owner and employee sign-in, attendance, daily close and email. Use SQLite’s online backup mechanism or stop writes before copying the database. Store backups privately and test a restore separately. CSV exports help with review and do not replace database backups.

Before switching the business domain, export the Cloudflare D1 records from the earlier app, map them to the Flask schema and validate record counts, balances and account access on a test copy. Confirm the destination host supports your custom domain and HTTPS before changing Namecheap DNS. The Flask database and the earlier Sites database are independent.

## Repository map

| Path | Responsibility |
|---|---|
| `app.py` | Routes, access checks and operational workflows |
| `config.py`, `wsgi.py` | Settings and production WSGI entry point |
| `models.py` | SQLAlchemy database schema |
| `services/accounting.py`, `services/providers.py` | Calculation logic and email/SMS delivery |
| `templates/`, `static/` | Page templates, responsive styling, theme and assets |
| `tests/test_flows.py` | Application tests using an isolated database |
| `render.yaml`, `DEPLOY.md` | Alternate Render deployment configuration and notes |
