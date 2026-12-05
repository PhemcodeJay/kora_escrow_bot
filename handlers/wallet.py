"""Wallet integration for Kora Escrow bot.

Provides TronLink wallet connection via QR code.
Users scan the QR code with their TronLink browser extension
to link their wallet to the Telegram bot.
"""

from __future__ import annotations

from typing import Dict, Optional


# USDT TRC-20 Contract Address - imported from handlers.transfer for consistency
# Mainnet: TAUcf5194etRMLMumVJboVXky4jf9Kw4sA
from handlers.transfer import USDT_CONTRACT
USDT_CONTRACT_ADDRESS = USDT_CONTRACT["mainnet"]

# Network configuration
NETWORK_MAINNET = "mainnet"


class TronLinkWallet:
    """Manages TronLink wallet connection via QR code."""

    def __init__(self, network: str = "mainnet"):
        if network != NETWORK_MAINNET:
            raise ValueError("Only TRON mainnet is supported.")
        self.network = network
        self.connected_wallets: Dict[str, str] = {}  # tg_id -> tron_address

    def connect_wallet(self, tg_id: int, tron_address: str) -> None:
        """Mark a wallet as connected for a Telegram user."""
        self.connected_wallets[str(tg_id)] = tron_address

    def is_wallet_connected(self, tg_id: int) -> bool:
        """Check if a wallet is connected for a Telegram user."""
        return str(tg_id) in self.connected_wallets

    def get_connected_wallet(self, tg_id: int) -> Optional[str]:
        """Get the connected wallet address for a Telegram user."""
        return self.connected_wallets.get(str(tg_id))

    def generate_qr_code(self, wallet_address: str) -> bytes:
        """Generate a QR code for the given Tron address.

        The user scans this QR code with their TronLink browser extension.
        """
        import qrcode
        from io import BytesIO

        qr_data = f"TRON:{wallet_address}"
        qr = qrcode.QRCode(
            version=1,
            error_correction=qrcode.constants.ERROR_CORRECT_M,
            box_size=10,
            border=4,
        )
        qr.add_data(qr_data)
        qr.make(fit=True)

        img = qr.make_image(fill_color="black", back_color="white")
        buffer = BytesIO()
        img.save(buffer, format="PNG")
        buffer.seek(0)
        return buffer.read()

    def get_welcome_message(self, wallet_address: str | None = None) -> str:
        """Get welcome message for wallet connection."""
        if wallet_address:
            return (
                f"✅ Wallet connected!\n"
                f"Address: {wallet_address}\n"
                f"Network: {self.network}\n"
                f"Use /escrow to create a deal."
            )
        return (
            "👋 Welcome to Kora USDT Escrow Bot!\n\n"
            "To get started, please connect your TronLink wallet.\n"
            "Click the QR code below to scan with your TronLink extension."
        )

    def get_connection_instructions(self) -> str:
        """Get instructions for wallet connection."""
        return (
            "📱 How to connect your TronLink wallet:\n\n"
            "1. Install TronLink browser extension: https://tronlink.wallet/\n"
            "2. Create or import your Tron wallet\n"
            "3. Switch to the network: " + self.network + "\n"
            "4. Click the QR code below in Telegram\n"
            "5. Scan with your TronLink extension\n"
            "6. Your wallet is now linked to this bot\n\n"
            "⚠️ Never share your seed phrase or private key with anyon"
        )


def create_welcome_message(wallet_address: str | None = None) -> str:
    """Create welcome message for wallet connection."""
    tl = TronLinkWallet()
    return tl.get_welcome_message(wallet_address)


def get_connection_instructions() -> str:
    """Get connection instructions."""
    tl = TronLinkWallet()
    return tl.get_connection_instructions()
