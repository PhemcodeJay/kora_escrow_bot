"""Telegram keyboards. Blockchain actions are intentionally not exposed."""
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton


def deal_invite_keyboard(deep_link: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="Open escrow invitation", url=deep_link)
    ]])
