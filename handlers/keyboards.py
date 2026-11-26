"""Inline keyboards for the TON escrow bot."""

import types

from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton


def get_wallet_connected_keyboard() -> InlineKeyboardMarkup:
    """Keyboard shown after wallet is connected."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="🛒 Create Escrow Deal", callback_data="create_escrow"
                )
            ]
        ]
    )


def get_deal_keyboard(deal_id: int, state: str) -> InlineKeyboardMarkup:
    """Inline keyboard based on deal state."""
    kb = InlineKeyboardMarkup()

    if state == "CREATED":
        kb.inline_keyboard.append(
            [
                InlineKeyboardButton(
                    text="💰 Deposit", callback_data=f"deposit_{deal_id}"
                )
            ]
        )
    elif state == "FUNDED":
        kb.inline_keyboard.append(
            [
                InlineKeyboardButton(
                    text="✅ I received it", callback_data=f"release_{deal_id}"
                )
            ]
        )
        kb.inline_keyboard.append(
            [
                InlineKeyboardButton(
                    text="❌ Cancel / Refund", callback_data=f"refund_{deal_id}"
                )
            ]
        )
    elif state in ("RELEASED", "REFUNDED"):
        kb.inline_keyboard.append(
            [
                InlineKeyboardButton(
                    text="📄 Deal finished", callback_data=f"finished_{deal_id}"
                )
            ]
        )

    return kb


def get_admin_keyboard() -> InlineKeyboardMarkup:
    """Keyboard for admin commands."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="/admin_orders", callback_data="admin_orders"
                )
            ]
        ]
    )