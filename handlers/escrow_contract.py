"""USDT TRC-20 Escrow Contract handler for Kora Escrow bot.

Interacts with the USDT TRC-20 escrow smart contract to hold funds in escrow
and release/refund them based on conditions.
"""

from __future__ import annotations

import logging
from typing import Any, Optional, Tuple

from tronpy import Tron
from tronpy.providers import HTTPProvider

from config import BLOCKCHAIN_ENABLED, BLOCKCHAIN_MODE

logger = logging.getLogger("kora.escrow_contract")

# USDT TRC-20 contract address (mainnet)
USDT_CONTRACT_ADDRESS = "TAUcf5194etRMLMumVJboVXky4jf9Kw4sA"

# Escrow contract address - should be deployed separately
# This is the placeholder address; in production, deploy the USDT_escrow.sol contract
ESCROW_CONTRACT_ADDRESS = "TAUcf5194etRMLMumVJboVXky4jf9Kw4sA"

# Network configuration
NETWORK_MAINNET = "mainnet"
NETWORK_NILE = "nile"
NETWORK_SHASTA = "shasta"


def _require_enabled() -> None:
    if not BLOCKCHAIN_ENABLED:
        raise BlockchainDisabledError("Blockchain operations are disabled (BLOCKCHAIN_ENABLED=false).")


def _resolve_network(network: str) -> str:
    n = (network or "").strip().lower()
    if n not in (NETWORK_MAINNET, NETWORK_NILE, NETWORK_SHASTA):
        raise BlockchainConfigError(f"Unsupported network: {network!r}")
    if BLOCKCHAIN_MODE in (NETWORK_NILE, NETWORK_SHASTA) and n == NETWORK_MAINNET:
        raise BlockchainConfigError(f"Refusing mainnet operation while BLOCKCHAIN_MODE={BLOCKCHAIN_MODE!r}")
    if BLOCKCHAIN_MODE == NETWORK_MAINNET and n != NETWORK_MAINNET:
        raise BlockchainConfigError(f"Refusing {n} operation while BLOCKCHAIN_MODE='mainnet'")
    return n


def _get_tron(network: str) -> Tron:
    return Tron(HTTPProvider(network))
# ---------------------------------------------------------------------------
# Error classes
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# USDT TRC-20 ABI
# ---------------------------------------------------------------------------
# ---------------------------------------------------------------------------
# Minimal ABI for the escrow contract
# ---------------------------------------------------------------------------
# ---------------------------------------------------------------------------
# Escrow state codes matching the solidity contract
# ---------------------------------------------------------------------------

class EscrowState:
    CREATED = 0
    FUNDED = 1
    CONFIRMED = 2
    RELEASED = 3
    REFUNDED = 4
    EXPIRED = 5


# ---------------------------------------------------------------------------
# Escrow result
# ---------------------------------------------------------------------------

class EscrowResult:
    """Result of an escrow operation."""

    def __init__(self, success: bool, deal_id: int | None = None,
                 message: str = "", contract_address: str | None = None):
        self.success = success
        self.deal_id = deal_id
        self.message = message
        self.contract_address = contract_address

    def __bool__(self) -> bool:
        return self.success

ESCROW_ABI = [
    # View functions
    {
        "constant": True,
        "inputs": [],
        "name": "getState",
        "outputs": [{"name": "", "type": "uint8"}],
        "payable": False,
        "stateMutability": "view",
        "type": "function"
    },
    {
        "constant": True,
        "inputs": [],
        "name": "getAmount",
        "outputs": [{"name": "", "type": "uint256"}],
        "payable": False,
        "stateMutability": "view",
        "type": "function"
    },
    {
        "constant": True,
        "inputs": [],
        "name": "getBuyer",
        "outputs": [{"name": "", "type": "address"}],
        "payable": False,
        "stateMutability": "view",
        "type": "function"
    },
    {
        "constant": True,
        "inputs": [],
        "name": "getSeller",
        "outputs": [{"name": "", "type": "address"}],
        "payable": False,
        "stateMutability": "view",
        "type": "function"
    },
    {
        "constant": True,
        "inputs": [],
        "name": "getDepositTime",
        "outputs": [{"name": "", "type": "uint256"}],
        "payable": False,
        "stateMutability": "view",
        "type": "function"
    },
    {
        "constant": True,
        "inputs": [],
        "name": "getDeadline",
        "outputs": [{"name": "", "type": "uint256"}],
        "payable": False,
        "stateMutability": "view",
        "type": "function"
    },
    {
        "constant": True,
        "inputs": [],
        "name": "isTimeoutPassed",
        "outputs": [{"name": "", "type": "bool"}],
        "payable": False,
        "stateMutability": "view",
        "type": "function"
    },
    {
        "constant": True,
        "inputs": [],
        "name": "isFinal",
        "outputs": [{"name": "", "type": "bool"}],
        "payable": False,
        "stateMutability": "view",
        "type": "function"
    },
    {
        "constant": True,
        "inputs": [],
        "name": "released",
        "outputs": [{"name": "", "type": "bool"}],
        "payable": False,
        "stateMutability": "view",
        "type": "function"
    },
    {
        "constant": True,
        "inputs": [],
        "name": "refunded",
        "outputs": [{"name": "", "type": "bool"}],
        "payable": False,
        "stateMutability": "view",
        "type": "function"
    },

    # Transaction functions
    {
        "constant": False,
        "inputs": [
            {"name": "buyer", "type": "address"},
            {"name": "seller", "type": "address"},
            {"name": "amount", "type": "uint256"}
        ],
        "name": "fund",
        "outputs": [],
        "payable": True,
        "stateMutability": "payable",
        "type": "function"
    },
    {
        "constant": False,
        "inputs": [],
        "name": "confirmReceipt",
        "outputs": [],
        "payable": False,
        "stateMutability": "nonpayable",
        "type": "function"
    },
    {
        "constant": False,
        "inputs": [],
        "name": "triggerRefund",
        "outputs": [],
        "payable": False,
        "stateMutability": "nonpayable",
        "type": "function"
    },
    # Events
    {
        "anonymous": False,
        "inputs": [
            {"indexed": True, "name": "from", "type": "address"},
            {"indexed": True, "name": "to", "type": "address"},
            {"indexed": False, "name": "value", "type": "uint256"}
        ],
        "name": "Transfer",
        "type": "event"
    },
    {
        "anonymous": False,
        "inputs": [
            {"indexed": True, "name": "owner", "type": "address"},
            {"indexed": True, "name": "spender", "type": "address"},
            {"indexed": False, "name": "value", "type": "uint256"}
        ],
        "name": "Approval",
        "type": "event"
    },
]

USDT_ABI = [
    {
        "constant": False,
        "inputs": [
            {"name": "spender", "type": "address"},
            {"name": "value", "type": "uint256"}
        ],
        "name": "approve",
        "outputs": [{"name": "", "type": "bool"}],
        "payable": False,
        "stateMutability": "nonpayable",
        "type": "function"
    },
    {
        "constant": False,
        "inputs": [
            {"name": "recipient", "type": "address"},
            {"name": "amount", "type": "uint256"}
        ],
        "name": "transfer",
        "outputs": [{"name": "", "type": "bool"}],
        "payable": False,
        "stateMutability": "nonpayable",
        "type": "function"
    },
    {
        "constant": True,
        "inputs": [],
        "name": "balanceOf",
        "outputs": [{"name": "", "type": "uint256"}],
        "payable": False,
        "stateMutability": "view",
        "type": "function"
    },
]
class BlockchainDisabledError(RuntimeError):
    """Raised when a blockchain operation is attempted while disabled."""


class BlockchainConfigError(RuntimeError):
    """Raised for invalid network/amount configuration."""


class EscrowNotConfiguredError(RuntimeError):
    """Raised when no escrow contract address is configured."""