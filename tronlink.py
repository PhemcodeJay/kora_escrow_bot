"""TronLink wallet integration for TRC-20 USDT escrow bot.

Handles TronLink QR code generation, session management,
and wallet address detection for the Telegram bot.
"""

import qrcode
import io
import base64
from typing import Optional, Tuple
from datetime import datetime, timedelta


# TronLink network mappings
TRON_NETWORKS = {
    "shasta": "shasta",  # Testnet
    "nile": "nile",  # Testnet
    "mainnet": "mainnet",  # Mainnet
}

# TronLink core URL
TRONLINK_CORE_URL = "https://api.trongrid.io"


class TronLinkWallet:
    """TronLink wallet handler for TRC-20 USDT escrow operations."""

    def __init__(self, network: str = "shasta"):
        """Initialize TronLink wallet handler.

        Args:
            network: Tron network - "shasta", "nile", or "mainnet"
        """
        self.network = network
        self.core_url = TRON_NETWORKS.get(network, "shasta")

    def generate_qr_code(self, url: str) -> Optional[str]:
        """Generate a QR code for TronLink connection.

        Args:
            url: URL to encode in QR code

        Returns:
            Base64-encoded QR code image, or None if error
        """
        try:
            qr = qrcode.QRCode(
                version=1,
                error_correction=qrcode.constants.ERROR_CORRECT_Q,
                box_size=10,
                border=4,
            )
            qr.add_data(url)
            qr.make(fit=True)

            img = qr.make_image(fill_color="black", back_color="white")
            buffer = io.BytesIO()
            img.save(buffer, format="PNG")
            buffer.seek(0)

            return base64.b64encode(buffer.read()).decode()
        except Exception as e:
            print(f"Error generating QR code: {e}")
            return None

    def get_welcome_message(self, wallet_address: str = None) -> str:
        """Get welcome message for TronLink connection.

        Args:
            wallet_address: Optional detected wallet address

        Returns:
            Welcome message string
        """
        if wallet_address:
            return (
                f"🎉 Welcome to TRC-20 USDT Escrow Bot!\n\n"
                f"Your TronLink wallet address: `{wallet_address}`\n\n"
                "Please scan the QR code below to connect your wallet:\n"
            )
        else:
            return (
                f"🎉 Welcome to TRC-20 USDT Escrow Bot!\n\n"
                "Please connect your TronLink wallet using the QR code below:\n"
            )

    def get_connection_instructions(self) -> str:
        """Get TronLink connection instructions.

        Returns:
        Connection instructions string
        """
        return (
            "📱 How to connect TronLink:\n\n"
            "1. Install TronLink browser extension (https://tronlink.wallet/)\n"
            "2. Create or import your wallet\n"
            "3. Switch to the correct network (Shasta testnet / Nile testnet / Mainnet)\n"
            "4. Click the QR code button in the extension\n"
            "5. Scan the QR code displayed by the bot\n"
            "6. Approve the connection\n\n"
            "⚠️ Important: Always verify the network matches the bot's network setting."
        )


# Convenience functions
def create_welcome_message(wallet_address: str = None) -> str:
    """Create a welcome message for TronLink connection."""
    handler = TronLinkWallet()
    return handler.get_welcome_message(wallet_address)


def get_connection_instructions() -> str:
    """Get TronLink connection instructions."""
    handler = TronLinkWallet()
    return handler.get_connection_instructions()


# Example usage
if __name__ == "__main__":
    # Example: Generate QR code for wallet connection
    import asyncio

    async def example():
        handler = TronLinkWallet(network="shasta")
        qr_code = handler.generate_qr_code("https://example.com/connect")
        if qr_code:
            print("QR code generated successfully (base64)")
            print(f"Size: {len(qr_code)} characters")
        else:
            print("Failed to generate QR code")

    asyncio.run(example())