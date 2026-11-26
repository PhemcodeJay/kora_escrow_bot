"""Wallet integration is intentionally unavailable in this release."""

WALLET_CONNECTION_ENABLED = False


def get_connection_instructions() -> str:
    return (
        "Wallet connection is not implemented yet. This bot does not connect to "
        "TronLink, collect wallet addresses, request signatures, or handle private keys."
    )


def create_welcome_message(wallet_address: str | None = None) -> str:
    return "Wallet connection is disabled. Do not send seed phrases or private keys to this bot."
