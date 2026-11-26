"""Deprecated TON prototype retained for repository history only.

Kora is being configured as a TRON/TRC-20 project. This TON prototype uses
placeholder opcodes and is not imported by the Telegram bot. All operations
are deliberately disabled; do not use it to construct or submit transactions.
"""

BLOCKCHAIN_ENABLED = False


class BlockchainDisabledError(RuntimeError):
    pass


def __getattr__(name):
    raise BlockchainDisabledError(
        "The legacy TON prototype is disabled and is not part of the Kora deployment."
    )
