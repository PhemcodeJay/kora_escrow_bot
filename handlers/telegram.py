"""Telegram UX for Kora Escrow. This module records deal intent only.

Wallet connection, token approval, deposit, release, refund, or other
blockchain operation is NOT performed in this deployment.
"""
from __future__ import annotations

import logging
import os
import re
from decimal import Decimal, InvalidOperation
from html import escape

from aiogram import Bot, Router, F
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message

from db import Database

logger = logging.getLogger(__name__)

# FIX: split into two routers so that command handlers are ALWAYS evaluated
# before FSM state handlers. In bot.py include `cmd_router` BEFORE `flow_router`:
#     dp.include_router(cmd_router)
#     dp.include_router(flow_router)
# This is the idiomatic aiogram 3 fix for "commands swallowed by active state".
cmd_router = Router(name="kora-commands")
flow_router = Router(name="kora-flows")

# Backwards-compatible alias in case bot.py imports `router` from this module.
router = cmd_router


class CreateDeal(StatesGroup):
    buyer_username = State()
    amount = State()
    description = State()


def _amount_text(value: Decimal) -> str:
    return f"{value:.6f}".rstrip("0").rstrip(".")


def _deal_summary(deal: dict) -> str:
    return (
        f"<b>Deal #{deal['id']}</b>\n"
        f"Amount: <b>{_amount_text(Decimal(deal['amount_usdt']))} USDT</b>\n"
        f"Buyer: @{escape(deal['buyer_username'])}\n"
        f"Status: <b>{escape(deal['status'])}</b>\n"
        f"Description: {escape(deal['description'])}\n\n"
        "<i>This deployment records proposed deal terms only; no funds are held or transferred.</i>"
    )


def _admin_id() -> int | None:
    raw = os.getenv("ADMIN_TG_ID", "").strip()
    return int(raw) if raw.isdigit() else None


# ---------------------------------------------------------------------------
# COMMAND HANDLERS  (registered on cmd_router — must be included first)
# ---------------------------------------------------------------------------

@cmd_router.message(Command("start"))
async def start_handler(message: Message, db: Database, bot: Bot, state: FSMContext):
    # FIX: always clear any in-progress guided flow before handling /start.
    await state.clear()
    user = message.from_user
    if not user:
        return
    await db.upsert_user(user.id, user.username, user.first_name)

    parts = (message.text or "").split(maxsplit=1)
    payload = parts[1].strip() if len(parts) > 1 else ""
    if payload.startswith("deal_") and payload[5:].isdigit():
        deal_id = int(payload[5:])
        result = await db.join_deal(deal_id, user.id, user.username)
        responses = {
            "not_found": "That escrow invitation was not found.",
            "seller_cannot_join": "You created this deal; the invited buyer must join it.",
            "not_open": "This invitation is no longer open.",
            "wrong_user": "This invitation was created for a different Telegram username.",
        }
        if result == "joined":
            deal = await db.get_deal(deal_id)
            if deal is None:
                await message.answer("You joined the deal, but its details are temporarily unavailable.")
                return
            await message.answer(
                f"You joined deal #{deal_id}.\n\n{_deal_summary(deal)}",
                disable_web_page_preview=True,
            )
            try:
                await bot.send_message(
                    deal["seller_tg_id"],
                    f"The buyer joined deal #{deal_id}. Status: JOINED.\n"
                    "No funds have been deposited or moved.",
                )
            except Exception:
                logger.exception("Could not notify seller after buyer joined deal %s", deal_id)
        else:
            await message.answer(responses.get(result, "Unable to join this invitation."))
        return

    await message.answer(
        "<b>Welcome to Kora Escrow</b>\n\n"
        "Create and track escrow deal records with your counterparty.\n\n"
        "<b>Available commands</b>\n"
        "/escrow — create a deal invitation\n"
        "/my_deals — view your deals\n"
        "/dispute ID reason — flag a deal for review\n"
        "/cancel_deal ID — cancel an unjoined deal\n"
        "/help — show help\n\n"
        "<b>Safety:</b> This deployment records proposed deal terms only; no wallets are connected, no deposits are accepted, and no funds are held or transferred."
    )


@cmd_router.message(Command("wallet", "deposit", "release", "refund"))
async def blockchain_command_handler(message: Message):
    """Explain that blockchain settlement is not integrated."""
    await message.answer(
        "Wallet connection, deposits, releases, and refunds are not available. "
        "This bot records deal terms only; do not send USDT based on a bot message."
    )

@cmd_router.message(Command("help"))
async def help_handler(message: Message):
    await message.answer(
        "Use /escrow to create a deal invitation, /my_deals to see your deals, "
        "and /dispute ID reason to flag a deal for manual review.\n\n"
        "Available commands: /status, /support\n"
        "Blockchain settlement is disabled. This bot never verifies deposits or moves funds."
    )


@cmd_router.message(Command("status"))
async def status_handler(message: Message, db: Database):
    user = message.from_user
    if not user:
        return
    await db.upsert_user(user.id, user.username, user.first_name)
    deals = await db.list_user_deals(user.id)
    if not deals:
        await message.answer("You don't have any deals yet. Use /escrow to create one.")
        return
    lines = ["<b>Your deal status</b>"]
    for deal in deals:
        lines.append(
            f"\n<b>#{deal['id']}</b> — {deal['status']} — {_amount_text(Decimal(deal['amount_usdt']))} USDT"
            f"\nBuyer: @{escape(deal['buyer_username'])}"
            f"\nDescription: {escape(deal['description'][:100])}"
        )
    await message.answer("\n".join(lines))


@cmd_router.message(Command("support"))
async def support_handler(message: Message):
    await message.answer(
        "For support, contact the bot administrator. To flag a deal for review, "
        "use /dispute DEAL_ID reason."
    )


@cmd_router.message(Command("cancel"))
async def cancel_handler(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("The current action has been cancelled.")


@cmd_router.message(Command("escrow"))
async def escrow_handler(message: Message, state: FSMContext, db: Database):
    user = message.from_user
    if user:
        await db.upsert_user(user.id, user.username, user.first_name)
    await state.clear()
    await state.set_state(CreateDeal.buyer_username)
    await message.answer(
        "Let's create an off-chain deal invitation.\n"
        "Enter the buyer's Telegram username (for example, @buyername).\n\n"
        "The buyer must have started this bot before they can receive bot messages."
    )


@cmd_router.message(Command("my_deals"))
async def my_deals_handler(message: Message, db: Database):
    user = message.from_user
    if not user:
        return
    await db.upsert_user(user.id, user.username, user.first_name)
    deals = await db.list_user_deals(user.id)
    if not deals:
        await message.answer("You don't have any deals yet. Use /escrow to create one.")
        return
    lines = ["<b>Your latest deals</b>"]
    for deal in deals:
        lines.append(
            f"\n<b>#{deal['id']}</b> — {_amount_text(Decimal(deal['amount_usdt']))} USDT"
            f"\nStatus: {escape(deal['status'])} | Buyer: @{escape(deal['buyer_username'])}"
            f"\n{escape(deal['description'][:120])}"
        )
    await message.answer("\n".join(lines))


@cmd_router.message(Command("dispute"))
async def dispute_handler(message: Message, db: Database, bot: Bot):
    user = message.from_user
    parts = (message.text or "").split(maxsplit=2)
    if not user:
        return
    if len(parts) < 2 or not parts[1].isdigit():
        await message.answer("Usage: /dispute DEAL_ID reason for the dispute")
        return
    reason = parts[2].strip() if len(parts) > 2 else "Participant requested a review."
    result = await db.open_dispute(int(parts[1]), user.id, reason)
    messages = {
        "not_found": "Deal not found.",
        "forbidden": "Only the deal's seller or joined buyer can flag it.",
        "not_disputable": "This deal cannot be disputed in its current status.",
        "disputed": "The deal has been flagged for manual review. No funds have been moved.",
    }
    await message.answer(messages.get(result, "Unable to flag this deal."))
    if result == "disputed":
        admin_id = _admin_id()
        if admin_id:
            try:
                # FIX: use HTML parse mode so escape() renders correctly instead
                # of showing literal entities like &lt; &gt; &amp;.
                await bot.send_message(
                    admin_id,
                    f"Deal #{parts[1]} was flagged for review. "
                    f"Reason: {escape(reason[:500])}",
                    parse_mode="HTML",
                )
            except Exception:
                logger.exception("Could not notify the administrator about disputed deal %s", parts[1])


@cmd_router.message(Command("cancel_deal"))
async def cancel_deal_handler(message: Message, db: Database):
    parts = (message.text or "").split(maxsplit=1)
    if len(parts) != 2 or not parts[1].isdigit() or not message.from_user:
        await message.answer("Usage: /cancel_deal DEAL_ID")
        return
    result = await db.cancel_deal(int(parts[1]), message.from_user.id)
    await message.answer(
        "Deal cancelled. No funds were moved." if result == "cancelled"
        else "This deal cannot be cancelled by you (it may already be joined or closed)."
    )


@cmd_router.message(Command("hold"))
async def hold_handler(message: Message):
    """Reject fund-hold requests; no deposits are monitored."""
    await message.answer(
        "Fund holding and deposit verification are not implemented. "
        "No funds were held and the deal status was not changed."
    )


@cmd_router.message(Command("admin_hold"))
async def admin_hold_handler(message: Message):
    """Reject administrative requests to assert funds are held."""
    await message.answer(
        "Fund holding and deposit verification are not implemented. "
        "No deal status was changed."
    )


@cmd_router.message(Command("release"))
async def release_handler(message: Message):
    """Reject release requests; this bot cannot move funds."""
    await message.answer(
        "On-chain releases are not implemented. No funds were transferred "
        "and the deal status was not changed."
    )


@cmd_router.message(Command("admin_release"))
async def admin_release_handler(message: Message):
    """Reject administrative release requests; this bot cannot move funds."""
    await message.answer(
        "On-chain releases are not implemented. No funds were transferred "
        "and the deal status was not changed."
    )


@cmd_router.message(Command("admin_orders"))
async def admin_orders_handler(message: Message, db: Database):
    user = message.from_user
    if not user or _admin_id() != user.id:
        await message.answer("You are not authorized to use this command.")
        return
    deals = await db.list_active_deals()
    if not deals:
        await message.answer("There are no active deal records.")
        return
    lines = ["<b>Active deal records (latest 20)</b>"]
    for deal in deals:
        lines.append(
            f"\n#{deal['id']} — {_amount_text(Decimal(deal['amount_usdt']))} USDT"
            f" | {escape(deal['status'])}\nBuyer: @{escape(deal['buyer_username'])}"
        )
    await message.answer("\n".join(lines))


# ---------------------------------------------------------------------------
# FSM FLOW HANDLERS  (registered on flow_router — must be included AFTER cmd_router)
# ---------------------------------------------------------------------------

@flow_router.message(CreateDeal.buyer_username, F.text, ~F.text.startswith("/"))
async def receive_buyer(message: Message, state: FSMContext):
    raw = (message.text or "").strip()
    username = raw.lstrip("@")

    # FIX: detect a pasted TRON wallet address (or any long base58 string)
    # and give a helpful reply instead of silently falling through the flow.
    if len(username) >= 30 and re.fullmatch(r"[A-Za-z0-9]+", username or ""):
        await message.answer(
            "That looks like a wallet address, not a Telegram username. "
            "Please send the buyer's @username (e.g. @buyername), or /cancel to exit."
        )
        return

    if not re.fullmatch(r"[A-Za-z0-9_]{5,32}", username):
        await message.answer(
            "Please enter a valid Telegram username, e.g. @buyername. Or use /cancel."
        )
        return

    if (
        message.from_user
        and message.from_user.username
        and username.lower() == message.from_user.username.lower()
    ):
        await message.answer(
            "The buyer must be a different Telegram user. Enter another username."
        )
        return

    await state.update_data(buyer_username=username.lower())
    await state.set_state(CreateDeal.amount)
    await message.answer(
        "Enter the amount in USDT (up to 6 decimal places). "
        "This is only a deal record; no transfer will occur."
    )


@flow_router.message(CreateDeal.amount, F.text, ~F.text.startswith("/"))
async def receive_amount(message: Message, state: FSMContext):
    try:
        amount = Decimal((message.text or "").strip())
        if not amount.is_finite() or amount <= 0 or amount > Decimal("1000000000"):
            raise InvalidOperation
        if amount.as_tuple().exponent < -6:
            raise InvalidOperation
    except (InvalidOperation, ValueError):
        await message.answer(
            "Enter a positive amount with no more than 6 decimal places. Or use /cancel."
        )
        return
    await state.update_data(amount=str(amount))
    await state.set_state(CreateDeal.description)
    await message.answer("Enter a short description of the goods or service (up to 500 characters).")


@flow_router.message(CreateDeal.description, F.text, ~F.text.startswith("/"))
async def receive_description(
    message: Message, state: FSMContext, db: Database, bot: Bot
):
    description = (message.text or "").strip()
    if not description or len(description) > 500:
        await message.answer(
            "Description must contain 1–500 characters. Or use /cancel."
        )
        return
    user = message.from_user
    if not user:
        await state.clear()
        return
    data = await state.get_data()
    deal_id = await db.create_deal(
        seller_tg_id=user.id,
        buyer_username=data["buyer_username"],
        amount_usdt=Decimal(data["amount"]),
        description=description,
    )
    await state.clear()
    me = await bot.get_me()
    deep_link = f"https://t.me/{me.username}?start=deal_{deal_id}"
    await message.answer(
        f"<b>Deal invitation created: #{deal_id}</b>\n\n"
        f"Buyer: @{escape(data['buyer_username'])}\n"
        f"Amount: <b>{_amount_text(Decimal(data['amount']))} USDT</b>\n"
        f"Description: {escape(description)}\n"
        "Status: CREATED\n\n"
        f"Send this invitation link to the buyer:\n{deep_link}\n\n"
        "<b>Important:</b> This only records the proposed terms. "
        "No wallet is connected. Blockchain deposits, releases, and refunds are not implemented.",
        disable_web_page_preview=True,
    )
