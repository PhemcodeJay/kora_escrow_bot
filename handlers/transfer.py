"""Disabled legacy placeholder: no USDT transfer/release/refund operations."""

class BlockchainDisabledError(RuntimeError):
    pass


class USDTTransferHandler:
    def __init__(self, *args, **kwargs):
        raise BlockchainDisabledError(
            "Transfers are disabled in this release; no transaction is built, signed, or broadcast."
        )


def quick_usdt_balance(*args, **kwargs):
    raise BlockchainDisabledError("Blockchain reads are disabled in this release.")


def quick_usdt_allowance(*args, **kwargs):
    raise BlockchainDisabledError("Blockchain reads are disabled in this release.")
