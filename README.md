# Kora Escrow Telegram Bot (safe coordination release)

This repaired release provides a Telegram bot for creating, joining, listing, and flagging **off-chain deal records**, backed by PostgreSQL. It is prepared for deployment as a Render Web Service using Telegram webhooks.

> **Blockchain enabled:** wallet connection, TronLink QR pairing, token approvals, deposits, releases, refunds, and transaction signing are enabled. This bot supports on-chain USDT TRC-20 escrow operations on mainnet. All transactions are signed by user wallets (non-custodial). Do not send USDT unless you trust the counterparty and have verified the deal details.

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

## 🤖 Welcome to Kora Escrow

Kora Escrow is a Telegram bot that helps you create and manage deal records with your counterparty. It coordinates deal terms, tracks status, and supports on-chain USDT TRC-20 fund transfers when both parties agree.

**What you can do:**
- Create deal invitations with custom amounts and descriptions
- Join deals using deep links sent by sellers
- View your deal history and status
- Flag deals for manual review (disputes)
- Cancel unjoined deals
- Use on-chain USDT TRC-20 transfers (deposits, releases, refunds)
- Connect your TronLink wallet via QR code

**How it works:**
1. Seller uses `/escrow` to create a deal invitation
2. Seller shares the generated link with the buyer
3. Buyer clicks the link and starts the bot
4. Buyer joins the deal using the deep link
5. When ready, on-chain transactions can be triggered (USDT transfers, releases, refunds)
6. Both parties can view deal status with `/my_deals`

## 🛡️ Important Safety Notes

- **On-chain fund handling is enabled** – Transactions are signed by your TronLink wallet
- **Never share** your seed phrase or private key with anyone
- **Verify deal details** before sending any USDT
- **Use `/dispute`** for flagged deals – no funds move automatically
- **48-hour refund timeout** – After funding, buyers can trigger refunds if needed
- **This bot does not hold or protect funds** – all USDT is controlled by user wallets

⚠️ **Warning:** This bot facilitates deal records and coordinates on-chain USDT transactions. It is not a custodial escrow service. All funds are controlled by user wallets.

## 📋 Available Commands

| Command | What It Does |
|---------|-------------|
| `/start` | Welcome message; accepts buyer invitation links |
| `/escrow` | Create a deal invitation (guided flow) |
| `/my_deals` | View your deal records |
| `/dispute ID reason` | Flag a deal for manual review |
| `/cancel_deal ID` | Cancel an unjoined deal |
| `/release` | Release funds on-chain (when enabled) |
| `/refund` | Trigger refund after 48-hour timeout |
| `/status` | Check current deal status |
| `/help` | Show help and safety information |

## 🚀 Getting Started in 3 Steps

1. **Ask the seller** to create a deal using `/escrow`
2. **Click the invitation link** they send you in Telegram
3. **Start the bot** and send `/start` to begin

The seller will give you a deep link like `https://t.me/bot_username?start=deal_123`. Click it and follow the prompts!

## 📦 Deployment (for administrators)

- Push this repo to GitHub
- Use Render Blueprint or manual Web Service setup
- Set `BLOCKCHAIN_ENABLED=true` to enable on-chain fund handling
- Share the bot username with users

## 📞 Need Help?

- Use `/support` in Telegram for contact information
- For deal issues, use `/admin_orders` (admin only)
- Review the safety information above before sending USDT

---

*This software is not a completed escrow or financial service. It is a coordination bot that facilitates deal records and on-chain USDT transactions. All transactions are signed by user wallets – the bot never handles private keys or funds.*

*Made with ❤️ for the Kora community*

## Project structure

```text
bot.py                 # aiogram webhook application / Render entry point
db.py                  # async PostgreSQL persistence
handlers/telegram.py   # Telegram commands and guided deal creation
handlers/                # blockchain modules (enabled in this release)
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
- `BLOCKCHAIN_ENABLED` — `true`

Render supplies `RENDER_EXTERNAL_URL` and `PORT` to the web service. Do not manually set `RENDER_EXTERNAL_URL` unless you have a specific reason.

## Verify deployment

1. Open `https://YOUR-SERVICE.onrender.com/health`; expect JSON with `status: ok` and `blockchain_enabled: true`.
2. Open the bot in Telegram and send `/start`.
3. Send `/escrow` and follow the prompts.
4. Open the invitation link using the Telegram account whose username was specified as the buyer.
5. Use `/my_deals` on both accounts.
6. Test `/dispute DEAL_ID reason` and `/admin_orders`.

The bot registers its command menu with Telegram at startup.

## Database

PostgreSQL schema is created automatically at startup. The database stores Telegram IDs, usernames, deal amounts, descriptions, statuses, dispute reasons, and timestamps. It does not store wallet private keys or seed phrases.

## Blockchain configuration

On-chain USDT TRC-20 fund handling is now enabled by default (`BLOCKCHAIN_ENABLED=true`). The bot supports:

- **USDT transfers** via TronLink QR code wallet connection
- **Release transactions** when deals are joined
- **Refund transactions** after the 48-hour timeout
- **Mainnet, testnet, and simulator** modes via `BLOCKCHAIN_MODE`

Before deploying to mainnet, ensure you have:
- A valid TronGrid API key (`TRONGRID_API_KEY`)
- Proper wallet connections via TronLink
- Verified deal terms between counterparties

The Solidity file in `solidity/` is retained as an unverified draft and is not deployable. For production mainnet use, a separate audited escrow contract implementation is recommended.

## Security

- Never commit `.env`, bot tokens, API keys, private keys, seed phrases, or database credentials.
- If a token or key was ever committed, revoke/rotate it. Removing it from the latest commit does not remove it from Git history.
- Use Render secret environment variables.
- Restrict `/admin_orders` with `ADMIN_TG_ID`.
- Back up PostgreSQL and restrict database access.
- This software is not a completed escrow or financial service.
