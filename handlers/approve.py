"""USDT TRC-20 Approval handler for Kora Escrow bot.

Enables USDT approval transactions where the buyer approves the escrow
contract to spend their USDT. All transactions are signed by the user's
TronLink wallet, not by the bot.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Optional

from tonic import Tonic
from tonic.client import HTTP

# USDT TRC-20 Contract Address
USDT_CONTRACT_ADDRESS = "0xdAC17F958D2ee523a2206206994597C13D4d1338"

# Network configuration
NETWORK_MAINNET = "mainnet"
NETWORK_NILE = "nile"
NETWORK_SHASTA = "shasta"

# Default fee limit in SUN
DEFAULT_FEE_LIMIT = 10_000_000


class BlockchainDisabledError(RuntimeError):
    """Raised when blockchain operations are disabled."""


def _get_tron_client(api_key: str, network: str) -> HTTP:
    """Initialize TronGrid RPC client for the specified network."""
    if network == NETWORK_MAINNET:
        return HTTP("https://api.trongrid.io")
    elif network == NETWORK_NILE:
        return HTTP("https://nile.trongrid.io")
    elif network == NETWORK_SHASTA:
        return HTTP("https://api.shasta.trongrid.io")
    else:
        raise ValueError(f"Unknown network: {network}")


def check_usdt_allowance(
    owner_address: str,
    spender_address: str,
    api_key: str,
    network: str = NETWORK_MAINNET,
) -> Optional[Decimal]:
    """Check USDT TRC-20 allowance.

    Returns the allowance amount in USDT (6 decimals), or None if disabled.
    """
    try:
        client = _get_tron_client(api_key, network)
        contract = client.contract(USDT_CONTRACT_ADDRESS)
        raw_allowance = contract.allowance(owner_address, spender_address)
        # Convert from SUN to USDT (6 decimals)
        usdt_allowance = Decimal(raw_allowance) / Decimal(10 ** 6)
        return usdt_allowance if usdt_allowance >= 0 else None
    except BlockchainDisabledError:
        raise
    except Exception as e:
        print(f"Error checking USDT allowance: {e}")
        return None


def build_approve_transaction(
    from_private_key: str,
    from_address: str,
    spender_address: str,
    amount_usdt: Decimal,
    api_key: str,
    network: str = NETWORK_MAINNET,
    fee_limit: int = DEFAULT_FEE_LIMIT,
) -> Optional[Dict[str, Any]]:
    """Build a USDT Approve transaction.

    Approves the spender (escrow address) to transfer USDT from owner.

    Args:
        from_private_key: Owner's private key (signed by user's wallet)
        from_address: Owner's Tron address
        spender_address: Address allowed to spend (escrow contract address)
        amount_usdt: Amount to approve in USDT (6 decimal places)
        api_key: TronGrid API key
        network: Network name (mainnet, nile, shasta)
        fee_limit: Transaction fee limit in SUN

    Returns:
        Transaction dict ready for signing, or None if error.
    """
    try:
        client = _get_tron_client(api_key, network)
        contract = client.contract(USDT_CONTRACT_ADDRESS)

        # Convert USDT amount to raw (6 decimals)
        amount_raw = int(amount_usdt * 10**6)

        # Build approve transaction
        txn = contract.approve(spender_address, amount_raw)

        # Sign with private key (user's wallet signs, not bot)
        signed_txn = txn.sign(from_private_key)

        # Get raw transaction hex
        raw_txn = signed_txn.raw_hex()

        return {
            "from": from_address,
            "to": spender_address,
            "fee_limit": fee_limit,
            "energy_fee_limit": fee_limit,
            "net_fee": 0,
            "call_data": signed_txn.data(),
            "visible": False,
            "raw_hex": raw_txn,
            "amount_usdt": str(amount_usdt),
            "api_key": api_key,
            "network": network,
        }
    except BlockchainDisabledError:
        raise
    except Exception as e:
        print(f"Error building approve transaction: {e}")
        return None