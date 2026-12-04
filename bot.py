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
from aiogram.types import BotCommand
from aiogram.webhook.aiohttp_server import SimpleRequestHandler, setup_application

from db import Database
# FIX: import BOTH routers so command handlers are evaluated before FSM flows.
from handlers.telegram import cmd_router, flow_router

# FIX: handlers/transfer.py was imported but never used in this file, and if the
# module or any of its symbols don't exist the whole app fails to boot.
# Make it optional so a missing/renamed transfer module cannot take the bot down.
try:
    from handlers.transfer import (  # noqa: F401
        transfer_tx,
        release_tx,
        refund_tx,
        BlockchainDisabledError,
    )
    _TRANSFER_AVAILABLE = True
except ImportError as exc:
    _TRANSFER_AVAILABLE = False
    _TRANSFER_IMPORT_ERROR = exc

# --- Logging first so every later log is formatted -------------------------
logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO"),
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger("kora")

# --- Optional local .env (never overrides real Render env vars) ------------
try:
    from dotenv import load_dotenv
    load_dotenv(override=False)
except ImportError:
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

if BLOCKCHAIN_ENABLED and BLOCKCHAIN_MODE == "disabled":
    BLOCKCHAIN_MODE = "mainnet"
if not BLOCKCHAIN_ENABLED and BLOCKCHAIN_MODE != "disabled":
    logger.warning(
        "BLOCKCHAIN_ENABLED=false but BLOCKCHAIN_MODE=%s; forcing mode to 'disabled'",
        BLOCKCHAIN_MODE,
    )
    BLOCKCHAIN_MODE = "disabled"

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

# FIX: include cmd_router BEFORE flow_router so /start, /help, /cancel, etc.
# always bypass any in-progress FSM state (this was the "commands swallowed by
# active state" bug seen in the logs).
dp.include_router(cmd_router)
dp.include_router(flow_router)

database: Database | None = None

# Track pending USDT releases that need user signature
pending_releases: dict[int, dict] = {}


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
            BotCommand(command="cancel_deal", description="Cancel an unjoined deal"),
            BotCommand(command="cancel", description="Cancel the current action"),
            BotCommand(command="status", description="Check deal status"),
            BotCommand(command="support", description="Contact support"),
            BotCommand(command="hold", description="Seller marks funds as held for verification"),
        ]
    )
    # FIX: use drop_pending_updates=False on set_webhook (correct), but log
    # the exact URL so a wrong WEBHOOK_PATH/WEBHOOK_URL is obvious in logs.
    webhook_full_url = f"{WEBHOOK_URL}{WEBHOOK_PATH}"
    await bot.set_webhook(
        url=webhook_full_url,
        secret_token=WEBHOOK_SECRET,
        drop_pending_updates=False,
        allowed_updates=dp.resolve_used_update_types(),
    )
    logger.info(
        "Kora bot started; webhook=%s | blockchain_enabled=%s mode=%s | transfer_module=%s",
        webhook_full_url, BLOCKCHAIN_ENABLED, BLOCKCHAIN_MODE,
        "available" if _TRANSFER_AVAILABLE else "MISSING",
    )
    if not _TRANSFER_AVAILABLE:
        logger.error(
            "handlers.transfer could not be imported (%s). Blockchain command "
            "handlers will still respond, but on-chain operations will fail.",
            _TRANSFER_IMPORT_ERROR,
        )


async def on_shutdown(bot: Bot) -> None:
    global database
    with suppress(Exception):
        # FIX: drop_pending_updates=True on shutdown so Telegram does not
        # re-deliver stale updates after a restart (this is what caused the
        # 26-minute-delayed /escrow to be processed on the next boot).
        await bot.delete_webhook(drop_pending_updates=True)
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
        "blockchain_enabled": BLOCKCHAIN_ENABLED,
        "blockchain_mode": BLOCKCHAIN_MODE,
        "database_status": db_status,
        "transfer_module": "available" if _TRANSFER_AVAILABLE else "missing",
    })


def create_app() -> web.Application:
    app = web.Application()

    # FIX: SimpleRequestHandler must be registered BEFORE startup hooks are
    # wired so the /telegram/webhook route exists before the first update
    # arrives. It also returns HTTP 200 to Telegram immediately and processes
    # the update in the background — this is what removes the multi-minute
    # delay seen in the logs.
    webhook_handler = SimpleRequestHandler(
        dispatcher=dp,
        bot=bot,
        secret_token=WEBHOOK_SECRET,
    )
    webhook_handler.register(app, path=WEBHOOK_PATH)
    setup_application(app, dp, bot=bot)

    app.router.add_get("/", health)
    app.router.add_get("/health", health)

    dp.startup.register(on_startup)
    dp.shutdown.register(on_shutdown)
    return app


if __name__ == "__main__":
    web.run_app(create_app(), host="0.0.0.0", port=int(os.getenv("PORT", "10000")))
