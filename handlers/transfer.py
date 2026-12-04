"""USDT TRC-20 Transfer handler for Kora Escrow bot.

Builds UNSIGNED USDT transfer / release / refund payloads for TronLink.
The bot NEVER sees or stores private keys — the user's wallet signs.

Gating: every public function calls _require_enabled() first, which raises
BlockchainDisabledError when BLOCKCHAIN_ENABLED is false.
"""

from __future__ import annotations

import logging
from decimal import Decimal, InvalidOperation
from typing import Any, Optional

from tronpy import Tron
from tronpy.providers import HTTPProvider

from config import BLOCKCHAIN_ENABLED, BLOCKCHAIN_MODE

logger = logging.getLogger("kora.transfer")

# TRC-20 USDT contract addresses per network.
# Official Tron USDT contract (Tether Ltd.): TR7NHqjeKQxGTCi8q8ZY4pL8otSzgjLj6t
USDT_CONTRACT = {
    "mainnet": "TR7NHqjeKQxGTCi8q8ZY4pL8otSzgjLj6t",   # mainnet USDT
    "nile":    "TXLAQ63Xg1NAzckPwKHvzw7CSEmLMEqcdj",   # Nile testnet USDT
    "shasta":  "TG3XXyExBkPp9nzdajDZsozEu4BkaSJozs",   # Shasta testnet USDT
}

NETWORK_MAINNET = "mainnet"
NETWORK_NILE = "nile"
NETWORK_SHASTA = "shasta"
DEFAULT_FEE_LIMIT = 10_000_000   # 10 TRX
USDT_DECIMALS = 6
USDT_SCALE = 10 ** USDT_DECIMALS


class BlockchainDisabledError(RuntimeError):
    """Raised when a blockchain operation is attempted while disabled."""


class BlockchainConfigError(RuntimeError):
    """Raised for invalid network/amount configuration."""


# --- Gating -----------------------------------------------------------------
def _require_enabled() -> None:
    if not BLOCKCHAIN_ENABLED:
        raise BlockchainDisabledError(
            "Blockchain operations are disabled (BLOCKCHAIN_ENABLED=false)."
        )


def _resolve_network(network: str) -> str:
    """Map a network name to a supported network and validate the mode."""
    n = (network or "").strip().lower()
    if n not in USDT_CONTRACT:
        raise BlockchainConfigError(f"Unsupported network: {network!r}")
    # Never allow a testnet build to touch mainnet (and vice-versa).
    if BLOCKCHAIN_MODE in ("simulator", "testnet") and n == NETWORK_MAINNET:
        raise BlockchainConfigError(
            f"Refusing mainnet operation while BLOCKCHAIN_MODE={BLOCKCHAIN_MODE!r}"
        )
    if BLOCKCHAIN_MODE == "mainnet" and n != NETWORK_MAINNET:
        raise BlockchainConfigError(
            f"Refusing {n} operation while BLOCKCHAIN_MODE='mainnet'"
        )
    return n


def _get_tron(network: str) -> Tron:
    # tronpy expects "mainnet"/"nile"/"shasta"; HTTPProvider handles the URL.
    return Tron(HTTPProvider(network))


def _to_raw_amount(amount) -> int:
    try:
        d = Decimal(str(amount))
    except (InvalidOperation, ValueError) as e:
        raise BlockchainConfigError(f"Invalid amount: {amount!r}") from e
    if d <= 0:
        raise BlockchainConfigError("Amount must be positive")
    raw = int(d * USDT_SCALE)
    if raw <= 0:
        raise BlockchainConfigError("Amount rounds to zero USDT")
    return raw


# --- Read-only helpers ------------------------------------------------------
def check_balance(address: str, api_key: Optional[str] = None, network: str = NETWORK_MAINNET) -> Optional[Decimal]:
    _require_enabled()
    try:
        net = _resolve_network(network)
        con = _get_tron(net).contract(USDT_CONTRACT[net])
        return Decimal(con.balanceOf(address)) / USDT_SCALE
    except BlockchainDisabledError:
        raise
    except Exception:
        logger.exception("check_balance failed for %s on %s", address, network)
        return None


def check_allowance(owner: str, spender: str, api_key: Optional[str] = None,
                    network: str = NETWORK_MAINNET) -> Optional[Decimal]:
    _require_enabled()
    try:
        net = _resolve_network(network)
        con = _get_tron(net).contract(USDT_CONTRACT[net])
        return Decimal(con.allowance(owner, spender)) / USDT_SCALE
    except BlockchainDisabledError:
        raise
    except Exception:
        logger.exception("check_allowance failed for %s→%s", owner, spender)
        return None


# --- Unsigned transaction builders -----------------------------------------
def _build_unsigned(kind: str, from_addr: str, to_addr: str, amount,
                    api_key: Optional[str], network: str, fee: int) -> dict[str, Any]:
    _require_enabled()
    if not from_addr or not to_addr:
        raise BlockchainConfigError("from_addr and to_addr are required")
    net = _resolve_network(network)
    raw_amount = _to_raw_amount(amount)

    con = _get_tron(net).contract(USDT_CONTRACT[net])
    txn = con.transfer(to_addr, raw_amount)   # transfer() builds the unsigned tx

    return {
        "kind": kind,
        "from": from_addr,
        "to": to_addr,
        "contract": USDT_CONTRACT[net],
        "network": net,
        "amount": str(Decimal(str(amount))),
        "raw_amount": raw_amount,
        "fee_limit": fee,
        # NOTE: TronLink signs `raw_hex`; call_data is informational only.
        "raw_hex": txn._to_dict(),
        "call_data": txn.data(),
        "visible": False,
        "instructions": (
            f"Open TronLink, review the {kind} of {amount} USDT to {to_addr}, "
            "and sign the transaction."
        ),
    }


def transfer_tx(from_addr: str, to_addr: str, amount, api_key: Optional[str] = None,
                network: str = NETWORK_MAINNET, fee: int = DEFAULT_FEE_LIMIT) -> dict[str, Any]:
    """Build an UNSIGNED USDT transfer payload for TronLink to sign."""
    return _build_unsigned("transfer", from_addr, to_addr, amount, api_key, network, fee)


def release_tx(from_addr: str, to_addr: str, amount, api_key: Optional[str] = None,
               network: str = NETWORK_MAINNET, fee: int = DEFAULT_FEE_LIMIT) -> dict[str, Any]:
    """Build an UNSIGNED USDT release payload for TronLink to sign."""
    return _build_unsigned("release", from_addr, to_addr, amount, api_key, network, fee)


def refund_tx(from_addr: str, to_addr: str, amount, api_key: Optional[str] = None,
              network: str = NETWORK_MAINNET, fee: int = DEFAULT_FEE_LIMIT) -> dict[str, Any]:
    """Build an UNSIGNED USDT refund payload for TronLink to sign."""
    return _build_unsigned("refund", from_addr, to_addr, amount, api_key, network, fee)
