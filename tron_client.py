"""Blockchain integration intentionally disabled.

The previous client contained invalid transaction-building code and private-key
signing methods. This safe replacement fails closed until a separately reviewed
TRON testnet integration is implemented.
"""

BLOCKCHAIN_ENABLED = False


class BlockchainDisabledError(RuntimeError):
    pass


class TronClient:
    def __init__(self, *args, **kwargs):
        raise BlockchainDisabledError(
            "TRON integration is disabled. Do not configure mainnet or send funds."
        )


def quick_usdt_balance(*args, **kwargs):
    raise BlockchainDisabledError("TRON integration is disabled.")


def quick_usdt_allowance(*args, **kwargs):
    raise BlockchainDisabledError("TRON integration is disabled.")
