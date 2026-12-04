# Kora Escrow

Kora is a PostgreSQL-backed deal coordination app with a Flask customer dashboard and a Telegram bot. It supports deal invitations, sequential milestones, participant disputes, and administrator review.

## Important: settlement is not implemented

This release is **not a funded escrow service**. The web dashboard and Telegram bot do not accept deposits, hold funds, verify blockchain transactions, or execute releases/refunds. Milestone completion and dispute resolution update workflow records only. Do not send USDT based on a Kora status or message.

TRON, Ethereum, and BNB Smart Chain settlement, production escrow contracts, on-chain transaction monitoring, email verification, and financial accounting are not implemented. `solidity/USDT_escrow.sol` is an incomplete, unaudited draft; do not compile, deploy, or fund it. Blockchain operations are hard-disabled in application configuration.

## Features in this release

- Flask customer dashboard with password-based accounts.
- PostgreSQL deal records, USDT-denominated terms, and milestones (up to 20).
- One-time, high-entropy invitation links for counterparties.
- Sequential seller submissions and buyer milestone acknowledgements.
- Participant dispute records and an administrator review panel.
- CSRF protection, secure password hashing, signed `HttpOnly` sessions, and basic security headers.
- Telegram deal creation and dispute coordination via webhook.

Milestone acknowledgement and admin dispute resolution do **not** release or refund funds. Invitation links are bearer secrets: share them privately and treat them like passwords. The optional contact email is only a note; the app does not verify it or send email.

## Local setup

Requires Python 3.11+ and PostgreSQL.

1. Create a Telegram bot with `@BotFather` if you want the Telegram integration.
2. Create a PostgreSQL database.
3. Copy `.env.example` to `.env`. Configure `DATABASE_URL`, `BOT_TOKEN`, `WEBHOOK_SECRET`, a public HTTPS `WEBHOOK_URL`, and a random `SESSION_SECRET` of at least 32 characters. Never commit `.env`.
4. Install and start:

   ```powershell
   python -m venv .venv
   .venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   python bot.py
   ```

The app applies its PostgreSQL schema at startup. `GET /` serves the dashboard and `GET /health` reports service status. The Telegram bot uses `/telegram/webhook`; local webhook development needs a trusted HTTPS tunnel.

### Provision an administrator

Public registration always creates a customer account. Create administrator accounts directly from a trusted operator environment:

```powershell
python manage_web_admin.py
```

The command prompts for the account email and password and writes a password hash to PostgreSQL. Do not expose this command as a public endpoint.

## Render deployment

The included `render.yaml` provisions a Render web service and PostgreSQL database. Deploy the Blueprint and configure the prompted Telegram secrets. Render generates `SESSION_SECRET`; set `WEBHOOK_SECRET` to a random value allowed by Telegram. The service defaults to blockchain-disabled mode.

## Tests

Run the focused web security tests and project tests with:

```powershell
pytest
```

## Project layout

- `bot.py` — aiohttp Telegram webhook and Flask WSGI bridge.
- `web.py` — customer dashboard, authentication, deal workflow, and admin routes.
- `db.py` — PostgreSQL schema and data access.
- `templates/`, `static/` — Bootstrap dashboard templates and browser behavior.
- `handlers/telegram.py` — Telegram deal coordination.
- `manage_web_admin.py` — local, interactive administrator provisioning.
- `solidity/USDT_escrow.sol` — unsafe legacy draft, not for deployment.
