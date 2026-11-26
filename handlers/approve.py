"""Disabled legacy placeholder: USDT approvals are not implemented.

Do not add signing or broadcast code here until the contract, wallet flow,
network, token address, and transaction verification have been independently
reviewed on a testnet.
"""

class BlockchainDisabledError(RuntimeError):
    pass


class USDTApproveHandler:
    def __init__(self, *args, **kwargs):
        raise BlockchainDisabledError(
            "USDT approval is disabled in this release; no transaction is built or signed."
        )


def check_usdt_allowance(*args, **kwargs):
    raise BlockchainDisabledError("Blockchain reads are disabled in this release.")
