# Kora Escrow Telegram Bot (safe coordination release)

This repaired release provides a Telegram bot for creating, joining, listing, and flagging **off-chain deal records**, backed by PostgreSQL. It is prepared for deployment as a Render Web Service using Telegram webhooks.

> **Blockchain safety switch:** wallet connection, TronLink QR pairing, token approvals, deposits, releases, refunds, contract calls, and transaction signing are deliberately disabled. A deal record is not an escrow contract and does not hold or protect funds. Do not send USDT based on a bot message.

## Implemented Telegram commands

- `/start` — welcome message; accepts a buyer invitation deep link.
- `/help` — commands and safety information.
- `/escrow` — guided creation of a deal record and buyer invitation.
- `/my_deals` — list the user's latest deal records.
- `/dispute DEAL_ID reason` — flag a deal for manual review (seller or joined buyer only).
- `/cancel_deal DEAL_ID` — cancel a deal that has not yet been joined (seller only).
- `/admin_orders` — list active deal records (configured admin only).
- `/cancel` — cancel the current guided action.

A buyer must have started the bot and must match the Telegram username entered by the seller to join an invitation. The bot records the seller, buyer, amount, description, and status only.

## Project structure

```text
bot.py                 # aiogram webhook application / Render entry point
db.py                  # async PostgreSQL persistence
handlers/telegram.py   # Telegram commands and guided deal creation
handlers/               # legacy wallet/chain modules are disabled
render.yaml            # Render Blueprint for web service + PostgreSQL
.env.example            # local environment template
```

## Local development

Requires Python 3.11+ and a PostgreSQL database.

1. Create a Telegram bot with `@BotFather` and copy its token.
2. Create a PostgreSQL database.
3. Copy `.env.example` to `.env` and set `BOT_TOKEN`, `DATABASE_URL`, `WEBHOOK_SECRET`, and optionally `ADMIN_TG_ID`.
4. Install dependencies:

   ```bash
   python -m venv .venv
   # Windows: .venv\Scripts\activate
   # macOS/Linux: source .venv/bin/activate
   pip install -r requirements.txt
   ```

5. For local webhook development, expose the local port through a trusted HTTPS tunnel and set `WEBHOOK_URL` to its HTTPS base URL. Then run:

   ```bash
   python bot.py
   ```

The bot requires a webhook URL; it does not use polling in this deployment configuration. For the safety regression tests, also install `requirements-dev.txt` and run `pytest`.

## Render deployment

### Option A: Blueprint

1. Push this repository to GitHub (without `.env`, `.git`, or credentials).
2. In Render, choose **New → Blueprint** and select the repository.
3. Review `render.yaml`. It provisions a web service and a PostgreSQL database. Render may prompt for `BOT_TOKEN` and `ADMIN_TG_ID`.
4. Set `BOT_TOKEN` to the current BotFather token. Set `ADMIN_TG_ID` to your numeric Telegram ID.
5. Deploy and inspect the service logs.

### Option B: Manual setup

Create a Render **Web Service** with:

- Runtime: Python 3
- Build command: `pip install -r requirements.txt`
- Start command: `python bot.py`
- Health check path: `/health`

Create a Render PostgreSQL database and set the web service's `DATABASE_URL` to its **Internal Database URL**. Also set:

- `BOT_TOKEN` — Telegram bot token (secret)
- `WEBHOOK_SECRET` — manually enter a random 32+ character value containing only letters, digits, `_` or `-` (Telegram requires this character set)
- `ADMIN_TG_ID` — numeric Telegram user ID (optional but required for `/admin_orders`)
- `WEBHOOK_PATH` — `/telegram/webhook` (optional)
- `BLOCKCHAIN_ENABLED` — `false`

Render supplies `RENDER_EXTERNAL_URL` and `PORT` to the web service. Do not manually set `RENDER_EXTERNAL_URL` unless you have a specific reason.

## Verify deployment

1. Open `https://YOUR-SERVICE.onrender.com/health`; expect JSON with `status: ok` and `blockchain_enabled: false`.
2. Open the bot in Telegram and send `/start`.
3. Send `/escrow` and follow the prompts.
4. Open the invitation link using the Telegram account whose username was specified as the buyer.
5. Use `/my_deals` on both accounts.
6. Test `/dispute DEAL_ID reason` and `/admin_orders`.

The bot registers its command menu with Telegram at startup.

## Database

PostgreSQL schema is created automatically at startup. The database stores Telegram IDs, usernames, deal amounts, descriptions, statuses, dispute reasons, and timestamps. It does not store wallet private keys or seed phrases.

## Blockchain roadmap — not implemented

The repository's previous TRON and TON code contained incomplete or inconsistent transaction logic, including code paths that accepted private keys. Those transaction paths have been replaced with fail-closed stubs. The Solidity file is retained as an unverified draft and is **not deployable**.

Before any testnet integration, a separate implementation and review must establish: the exact TRON testnet, verified TRC-20 token contract, audited escrow contract, wallet-connect authentication, transaction construction/signing in the user's wallet, on-chain event verification, replay protection, dispute/refund rules, and independent contract testing. Do not turn on mainnet or custodial signing.

## Security

- Never commit `.env`, bot tokens, API keys, private keys, seed phrases, or database credentials.
- If a token or key was ever committed, revoke/rotate it. Removing it from the latest commit does not remove it from Git history.
- Use Render secret environment variables.
- Restrict `/admin_orders` with `ADMIN_TG_ID`.
- Back up PostgreSQL and restrict database access.
- This software is not a completed escrow or financial service.
