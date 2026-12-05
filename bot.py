"""Kora Escrow Telegram bot — Render webhook entry point.

Provides a Telegram webhook and a Flask deal dashboard backed by PostgreSQL.
Blockchain settlement is disabled; the application records coordination data only.
"""

from __future__ import annotations

import logging
import os
import re
import asyncio
from typing import Any
from urllib.parse import urlsplit

from aiohttp import web
from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.types import BotCommand
from aiogram.webhook.aiohttp_server import SimpleRequestHandler, setup_application
from werkzeug.test import EnvironBuilder
from werkzeug.wrappers import Response as WsgiResponse

from db import Database
from web import create_web_app
# FIX: import BOTH routers so command handlers are evaluated before FSM flows.
from handlers.telegram import cmd_router, flow_router

# Optional low-level transaction builders are not exposed as settlement actions.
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
BLOCKCHAIN_ENABLED = False
BLOCKCHAIN_MODE = "disabled"
APP_ENV = os.getenv("APP_ENV", "development").strip()

if _env_bool("BLOCKCHAIN_ENABLED", default=False):
    logger.warning(
        "BLOCKCHAIN_ENABLED was requested, but settlement is not integrated; keeping it disabled."
    )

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
parsed_webhook_url = urlsplit(WEBHOOK_URL)
if (
    parsed_webhook_url.scheme != "https"
    or not parsed_webhook_url.netloc
    or parsed_webhook_url.path not in ("", "/")
    or parsed_webhook_url.query
    or parsed_webhook_url.fragment
    or parsed_webhook_url.username
    or parsed_webhook_url.password
):
    raise RuntimeError("WEBHOOK_URL must be an HTTPS origin without credentials, path, query, or fragment")
if (
    not WEBHOOK_PATH.startswith("/")
    or WEBHOOK_PATH.startswith("//")
    or not re.fullmatch(r"/[A-Za-z0-9/_-]*", WEBHOOK_PATH)
):
    raise RuntimeError("WEBHOOK_PATH must be a simple absolute URL path")
if not WEBHOOK_SECRET or not re.fullmatch(r"[A-Za-z0-9_-]{1,256}", WEBHOOK_SECRET):
    raise RuntimeError("WEBHOOK_SECRET is required and must contain only A-Z, a-z, 0-9, _ or -")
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
web_loop: asyncio.AbstractEventLoop | None = None

# Track pending USDT releases that need user signature
pending_releases: dict[int, dict] = {}


async def on_startup(bot: Bot) -> None:
    global database, web_loop
    web_loop = asyncio.get_running_loop()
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
            BotCommand(command="hold", description="Fund holding is unavailable"),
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
            "handlers.transfer could not be imported (%s). Settlement remains disabled.",
            _TRANSFER_IMPORT_ERROR,
        )


async def on_shutdown(bot: Bot) -> None:
    global database, web_loop
    # Keep the webhook registered across graceful restarts so Telegram can
    # retain and retry updates while the service is restarting.
    if database is not None:
        await database.close()
        database = None
    web_loop = None
    await bot.session.close()
    logger.info("Kora bot stopped")


async def health(_request: web.Request) -> web.Response:
    if database is None:
        return web.json_response(
            {"status": "unhealthy", "service": "kora-escrow", "database_status": "disconnected"},
            status=503,
        )
    try:
        await asyncio.wait_for(database.pool.fetchval("SELECT 1"), timeout=3)
    except Exception:
        logger.exception("Health check database query failed")
        return web.json_response(
            {"status": "unhealthy", "service": "kora-escrow", "database_status": "unavailable"},
            status=503,
        )
    return web.json_response({
        "status": "ok",
        "service": "kora-escrow",
        "database_status": "connected",
        "settlement": "disabled",
    })


def create_app() -> web.Application:
    app = web.Application()
    dashboard = create_web_app(lambda: database, lambda: web_loop)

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

    app.router.add_get("/health", health)

    async def dashboard_route(request: web.Request) -> web.Response:
        body = await request.read()
        headers = {
            key: value
            for key, value in request.headers.items()
            if key.lower() not in ("host", "content-length", "transfer-encoding", "connection")
        }
        return await asyncio.to_thread(
            _dispatch_dashboard_request,
            dashboard,
            request.path,
            request.query_string,
            request.method,
            f"{request.scheme}://{request.host}",
            headers,
            body,
        )

    app.router.add_route("*", "/", dashboard_route)
    app.router.add_route("*", "/{path:.*}", dashboard_route)
    dp.startup.register(on_startup)
    dp.shutdown.register(on_shutdown)
    return app


def _dispatch_dashboard_request(
    dashboard: Any,
    path: str,
    query_string: str,
    method: str,
    base_url: str,
    headers: dict[str, str],
    body: bytes,
) -> web.Response:
    builder = EnvironBuilder(
        path=path,
        query_string=query_string,
        method=method,
        base_url=base_url,
        headers=headers,
        data=body,
    )
    try:
        response = WsgiResponse.from_app(dashboard, builder.get_environ())
        return web.Response(
            body=response.get_data(),
            status=response.status_code,
            headers=response.headers,
        )
    finally:
        builder.close()


if __name__ == "__main__":
    web.run_app(create_app(), host="0.0.0.0", port=int(os.getenv("PORT", "10000")))
