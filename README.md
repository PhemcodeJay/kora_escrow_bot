# Kora Escrow

Kora is a PostgreSQL-backed deal coordination app with a Flask customer dashboard and a Telegram bot. It supports deal invitations, sequential milestones, participant disputes, and administrator review.

## Important: settlement is not implemented

This release is **not a production or funded escrow service**. The web dashboard and Telegram bot do not accept deposits, verify blockchain transactions, broadcast chain operations, or report a proposal as settled. Milestone completion and dispute resolution update workflow records only. Do not send mainnet USDT based on a Kora status or message.

Mainnet is the only intended production network; the application itself does not connect to public testnets. The manual testnet walkthrough below is for isolated contract practice only, not app integration. Email verification is required for web accounts and is delivered over configured SMTP. A balanced, append-only ledger journal API is present, but no chain monitor or verified-event-to-ledger integration exists. `solidity/USDT_escrow.sol` remains an incomplete, unaudited legacy draft; do not deploy or fund it. Blockchain operations are hard-disabled in application configuration.

## Features in this release

- Flask customer dashboard with password-based accounts.
- User-initiated MetaMask and TronLink connection controls. The app reads only the selected public address; wallet signing and transaction submission are not yet enabled.
- PostgreSQL deal records, USDT-denominated terms, and milestones (up to 20).
- One-time, high-entropy invitation links for counterparties.
- Sequential seller submissions and buyer milestone acknowledgements.
- Participant dispute records and an administrator review panel.
- Admin PIN re-authentication with a five-failure, 15-minute lockout and audit entries.
- CSRF protection, secure password hashing, signed `HttpOnly` sessions, and basic security headers.
- Telegram deal creation and dispute coordination via webhook.

Milestone acknowledgement and admin dispute resolution do **not** release or refund funds. Invitation links are bearer secrets: share them privately and treat them like passwords. The optional buyer contact email on a deal is only a note and is not separately verified.

Admin PIN storage and lockout are provisioned, but PIN verification does not create or authorize a chain operation. There is no signing or broadcasting flow.

The ledger API stores integer atomic units, enforces balanced entries and asset/network consistency, and rejects journal mutation. It is not yet wired to observed chain activity, and there is no reconciliation workflow or live PostgreSQL integration test.

`solidity/KoraEscrow.sol` is a local-test-only contract implementation. It holds a single configured ERC-20-compatible token, requires the immutable arbitrator address to HOLD before RELEASE or REFUND, pays only the beneficiary fixed at deposit, and refunds only to the original buyer. It is **not audited** and is not approved for mainnet. Local EVM tests do not constitute a public-chain deployment or audit.

## Local setup

Requires Python 3.11+ and PostgreSQL.

1. Create a Telegram bot with `@BotFather` if you want the Telegram integration.
2. Create a PostgreSQL database.
3. Copy `.env.example` to `.env`. Configure `DATABASE_URL`, `BOT_TOKEN`, `WEBHOOK_SECRET`, a public HTTPS `WEBHOOK_URL`, `WEB_BASE_URL`, a random `SESSION_SECRET` of at least 32 characters, and the SMTP settings. Never commit `.env`.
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

The command prompts for the account email, password, and 8-12 digit admin PIN, then sends an email-verification link. Passwords and PINs are stored as scrypt hashes. To rotate the PIN for an existing administrator, run `python manage_web_admin.py --reset-pin ADMIN_EMAIL`. Do not expose these commands as public endpoints.

## Render deployment

The included `render.yaml` provisions a Render web service and PostgreSQL database. Deploy the Blueprint and configure the prompted Telegram and SMTP secrets. Render generates `SESSION_SECRET`; set `WEBHOOK_SECRET` to a random value allowed by Telegram. The service defaults to blockchain-disabled mode.

## Tests

Install the test dependencies and run the project tests with:

```powershell
pip install -r requirements-dev.txt
python -m pytest -q test_web.py test_admin_pin.py test_fix.py test_import.py
```

Compile and exercise the escrow state machine against a local in-memory EVM:

```powershell
npm install
npm test
```

For wallet-based contract deployment practice on Sepolia, BNB Chain Testnet,
and TRON Nile, follow [the testnet deployment walkthrough](./solidity/TESTNET_DEPLOYMENT.md).
It uses a freely mintable mock token only; it does not deploy to mainnet or
enable settlement in the app.

Do not configure chain addresses or enable blockchain operations. Production mainnet settlement requires audited production contracts, chain-specific signer and confirmation-monitor integrations, verified-event ledger posting and reconciliation, operational procedures, and end-to-end testing before any funds are accepted.

## Project layout

- `bot.py` — aiohttp Telegram webhook and Flask WSGI bridge.
- `web.py` — customer dashboard, authentication, deal workflow, and admin routes.
- `db.py` — PostgreSQL schema and data access.
- `templates/`, `static/` — Bootstrap dashboard templates and browser behavior.
- `handlers/telegram.py` — Telegram deal coordination.
- `manage_web_admin.py` — local, interactive administrator provisioning.
- `solidity/KoraEscrow.sol` — unaudited, test-only ERC-20 escrow state machine.
- `solidity/USDT_escrow.sol` — unsafe legacy draft, not for deployment.
