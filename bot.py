"""Kora Escrow Telegram bot — Render webhook entry point.

Provides Telegram deal coordination backed by PostgreSQL with
TRC-20 USDT blockchain operations on mainnet.
All transactions are signed by user wallets (non-custodial).
"""

from __future__ import annotations

import logging
import os
import re
from contextlib import suppress

from aiohttp import web
from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import Command
from aiogram.types import BotCommand
from aiogram.webhook.aiohttp_server import SimpleRequestHandler, setup_application

from db import Database
from handlers import router
from handlers.transfer import transfer_tx, release_tx, refund_tx, BlockchainDisabledError

# --- Logging first so every later log is formatted -------------------------
logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO"),
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger("kora")

# --- Optional local .env (never overrides real Render env vars) ------------
# load_dotenv(override=False) is the default, but be explicit: a committed
# .env with BLOCKCHAIN_ENABLED=false will NOT beat Render's value now.
try:
    from dotenv import load_dotenv
    load_dotenv(override=False)
except ImportError:  # dotenv optional in production
    pass


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


# --- Required config --------------------------------------------------------
BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
DATABASE_URL = os.getenv("DATABASE_URL", "").strip()
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = "postgresql://" + DATABASE_URL[len("postgres://"):]
WEBHOOK_PATH = os.getenv("WEBHOOK_PATH", "/telegram/webhook").strip()
WEBHOOK_SECRET = os.getenv("WEBHOOK_SECRET", "").strip()
WEBHOOK_URL = (os.getenv("WEBHOOK_URL") or os.getenv("RENDER_EXTERNAL_URL") or "").rstrip("/")

# --- Blockchain config (authoritative) -------------------------------------
BLOCKCHAIN_ENABLED = _env_bool("BLOCKCHAIN_ENABLED", default=True)
BLOCKCHAIN_MODE = os.getenv("BLOCKCHAIN_MODE", "disabled" if not BLOCKCHAIN_ENABLED else "mainnet").strip().lower()
APP_ENV = os.getenv("APP_ENV", "development").strip()

# Normalise the mode so the flag and mode can never contradict each other.
if BLOCKCHAIN_ENABLED and BLOCKCHAIN_MODE == "disabled":
    BLOCKCHAIN_MODE = "mainnet"  # sensible default when enabled but mode omitted
if not BLOCKCHAIN_ENABLED and BLOCKCHAIN_MODE != "disabled":
    logger.warning(
        "BLOCKCHAIN_ENABLED=false but BLOCKCHAIN_MODE=%s; forcing mode to 'disabled'",
        BLOCKCHAIN_MODE,
    )
    BLOCKCHAIN_MODE = "disabled"

# Loud, unambiguous startup diagnostics.
logger.info(
    "Config: BLOCKCHAIN_ENABLED raw=%r parsed=%r | BLOCKCHAIN_MODE=%r | APP_ENV=%r",
    os.getenv("BLOCKCHAIN_ENABLED"),
    BLOCKCHAIN_ENABLED,
    BLOCKCHAIN_MODE,
    APP_ENV,
)

# --- Config validation ------------------------------------------------------
if not BOT_TOKEN:
    raise RuntimeError("BOT_TOKEN is required")
if not DATABASE_URL:
    raise RuntimeError("DATABASE_URL is required (configure Render PostgreSQL)")
if not WEBHOOK_URL:
    raise RuntimeError("RENDER_EXTERNAL_URL or WEBHOOK_URL is required for webhook deployment")
if not WEBHOOK_PATH.startswith("/"):
    raise RuntimeError("WEBHOOK_PATH must begin with '/'")
if not WEBHOOK_SECRET or not re.fullmatch(r"[A-Za-z0-9_-]{1,256}", WEBHOOK_SECRET):
    raise RuntimeError("WEBHOOK_SECRET is required and must contain only A-Z, a-z, 0-9, _ or -")
if BLOCKCHAIN_ENABLED and BLOCKCHAIN_MODE not in ("simulator", "mainnet", "testnet"):
    raise RuntimeError(
        f"BLOCKCHAIN_MODE must be simulator, mainnet, or testnet when "
        f"BLOCKCHAIN_ENABLED=true; got '{BLOCKCHAIN_MODE}'"
    )

# --- Bot / dispatcher -------------------------------------------------------
bot = Bot(
    token=BOT_TOKEN,
    default=DefaultBotProperties(parse_mode=ParseMode.HTML),
)
dp = Dispatcher()
dp.include_router(router)
database: Database | None = None

# Track pending USDT releases that need user signature
pending_releases: dict[int, dict] = {}  # release_id -> deal info


async def on_startup(bot: Bot) -> None:
    global database
    database = await Database.connect(DATABASE_URL)
    dp["db"] = database
    await bot.set_my_commands(
        [
            BotCommand(command="start", description="Start Kora Escrow"),
            BotCommand(command="help", description="Show help and safety information"),
            BotCommand(command="escrow", description="Create a deal invitation"),
            BotCommand(command="my_deals", description="View your deal records"),
            BotCommand(command="dispute", description="Flag a deal for review"),
            BotCommand(command="admin_orders", description="Admin: view active deals"),
            BotCommand(command="cancel_deal", description="Cancel an unjoined deal"),
            BotCommand(command="cancel", description="Cancel the current action"),
            BotCommand(command="status", description="Check deal status"),
            BotCommand(command="support", description="Contact support"),
        ]
    )
    await bot.set_webhook(
        url=f"{WEBHOOK_URL}{WEBHOOK_PATH}",
        secret_token=WEBHOOK_SECRET,
        drop_pending_updates=True,  # Clear pending updates on startup for faster command response
        allowed_updates=dp.resolve_used_update_types(),
    )
    logger.info(
        "Kora bot started; webhook=%s%s | blockchain_enabled=%s mode=%s",
        WEBHOOK_URL, WEBHOOK_PATH, BLOCKCHAIN_ENABLED, BLOCKCHAIN_MODE,
    )


async def on_shutdown(bot: Bot) -> None:
    global database
    with suppress(Exception):
        await bot.delete_webhook(drop_pending_updates=False)
    if database is not None:
        await database.close()
        database = None
    await bot.session.close()
    logger.info("Kora bot stopped")


async def health(_request: web.Request) -> web.Response:
    db_status = "connected" if database is not None else "disconnected"
    return web.json_response({
        "status": "ok",
        "service": "kora-escrow-bot",
        "blockchain_enabled": BLOCKCHAIN_ENABLED,   # real value, not hardcoded
        "blockchain_mode": BLOCKCHAIN_MODE,
        "database_status": db_status,
    })


def create_app() -> web.Application:
    app = web.Application()
    app.router.add_get("/", health)
    app.router.add_get("/health", health)
    webhook_handler = SimpleRequestHandler(
        dispatcher=dp,
        bot=bot,
        secret_token=WEBHOOK_SECRET,
    )
    webhook_handler.register(app, path=WEBHOOK_PATH)
    dp.startup.register(on_startup)
    dp.shutdown.register(on_shutdown)
    setup_application(app, dp, bot=bot)
    return app


if __name__ == "__main__":
    web.run_app(create_app(), host="0.0.0.0", port=int(os.getenv("PORT", "10000")))