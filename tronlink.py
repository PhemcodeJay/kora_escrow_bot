"""TronLink connection placeholder.

A QR image alone is not a wallet connection or an authenticated wallet session.
No QR connection flow is advertised or accepted in this build.
"""

class TronLinkWallet:
    def __init__(self, *args, **kwargs):
        self.network = kwargs.get("network", "shasta")

    def generate_qr_code(self, *args, **kwargs):
        raise RuntimeError("TronLink wallet connection is disabled and not implemented.")

    def get_welcome_message(self, wallet_address=None):
        return "Wallet connection is disabled in this release."

    def get_connection_instructions(self):
        return "Wallet connection is not implemented. Never share a seed phrase or private key."


def create_welcome_message(wallet_address=None):
    return TronLinkWallet().get_welcome_message(wallet_address)


def get_connection_instructions():
    return TronLinkWallet().get_connection_instructions()
