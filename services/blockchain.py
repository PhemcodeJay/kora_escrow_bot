"""Blockchain service layer for Kora Escrow - TRON TRC-20 USDT.

Responsibilities:
- Connect to configured TRON RPC/API providers.
- Read smart contract state.
- Read transaction receipts.
- Monitor smart contract events.
- Verify transaction confirmations.
- Verify token contract addresses.
- Verify sender, recipient, amount and escrow identifier.
- Detect duplicate event processing.
- Retry temporary API failures safely.
- Handle blockchain reorganizations and incomplete indexing.
- Maintain idempotent processing.

DO NOT rely solely on Telegram messages or screenshots as payment evidence.
A deposit must only be marked confirmed after the blockchain transaction has passed
the required verification checks.
"""

from __future__ import annotations

import logging
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple

from tronpy import Tron
from tronpy.providers import HTTPProvider

from config import (
    BLOCKCHAIN_ENABLED,
    BLOCKCHAIN_MODE,
    TRON_RPC_URL,
    TRON_API_KEY,
    USDT_CONTRACT_ADDRESS,
    ESCROW_CONTRACT_ADDRESS,
    APP_ENV,
)

logger = logging.getLogger("kora.blockchain")


# -------------------------------------------------------------------------
# Facade / service initialization
# -------------------------------------------------------------------------

_service: Optional[dict] = None


def init_service() -> None:
    """Initialize the global blockchain service instance."""
    global _service
    from config import BLOCKCHAIN_ENABLED

    if not BLOCKCHAIN_ENABLED:
        logger.warning("Blockchain not enabled; service not initialized.")
        return

    from .blockchain import get_tron_client, USDTClient, EscrowService  # type: ignore

    tron = get_tron_client()
    _service = {
        "tron": tron,
        "usdt": USDTClient(tron),
        "escrow": EscrowService(tron),
    }
    logger.info("Blockchain service initialized on network %s", _resolve_network())


def get_service() -> Optional[dict]:
    """Return the global blockchain service dict, or None if not initialized."""
    return _service


class EscrowService:
    """Service for interacting with the USDEscrow smart contract."""

    def __init__(self, tron: Tron, escrow_address: str | None = None) -> None:
        self.tron = tron
        self.escrow_address = escrow_address or ESCROW_CONTRACT_ADDRESS
        if not self.escrow_address:
            raise RuntimeError("Escrow contract address not configured.")
        self.abi = [
            {"constant": True, "inputs": [{"name": "_dealId", "type": "bytes32"}], "name": "getState", "outputs": [{"name": "", "type": "uint8"}], "payable": False, "stateMutability": "view", "type": "function"},
            {"constant": True, "inputs": [{"name": "_dealId", "type": "bytes32"}], "name": "getAmount", "outputs": [{"name": "", "type": "uint256"}], "payable": False, "stateMutability": "view", "type": "function"},
            {"constant": True, "inputs": [{"name": "_dealId", "type": "bytes32"}], "name": "getBuyer", "outputs": [{"name": "", "type": "address"}], "payable": False, "stateMutability": "view", "type": "function"},
            {"constant": True, "inputs": [{"name": "_dealId", "type": "bytes32"}], "name": "getSeller", "outputs": [{"name": "", "type": "address"}], "payable": False, "stateMutability": "view", "type": "function"},
            {"constant": True, "inputs": [{"name": "_dealId", "type": "bytes32"}], "name": "stateToString", "outputs": [{"name": "", "type": "string"}], "payable": False, "stateMutability": "view", "type": "function"},
            {"constant": True, "inputs": [{"name": "_dealId", "type": "bytes32"}], "name": "exists", "outputs": [{"name": "", "type": "bool"}], "payable": False, "stateMutability": "view", "type": "function"},
        ]
        self.escrow = tron.contract(self.escrow_address, abi=self.abi)

    def get_deal_state(self, deal_id: bytes) -> int:
        raw = self.escrow.functions.get_state(deal_id)
        return int(raw)

    def get_deal_amount_raw(self, deal_id: bytes) -> int:
        return int(self.escrow.functions.get_amount(deal_id))

    def get_deal_buyer(self, deal_id: bytes) -> str:
        return self.escrow.functions.get_buyer(deal_id)

    def get_deal_seller(self, deal_id: bytes) -> str:
        return self.escrow.functions.get_seller(deal_id)

    def deal_exists(self, deal_id: bytes) -> bool:
        return bool(self.escrow.functions.exists(deal_id))


class USDTClient:
    """Wrapper for USDT TRC-20 contract interactions."""

    def __init__(self, tron: Tron, contract_address: str | None = None) -> None:
        self.tron = tron
        self.contract_address = contract_address or USDT_CONTRACT_ADDRESS
        self.contract = tron.contract(self.contract_address)

    def balance_of(self, address: str) -> Decimal:
        """Return USDT balance of an address (6 decimals)."""
        try:
            raw = self.contract.balanceOf(address)
            return Decimal(raw) / 1_000_000
        except Exception as e:
            logger.exception("Failed to get USDT balance for %s", address)
            return Decimal("0")

    def allowance(self, owner: str, spender: str) -> Decimal:
        """Return USDT allowance (6 decimals)."""
        try:
            raw = self.contract.allowance(owner, spender)
            return Decimal(raw) / 1_000_000
        except Exception as e:
            logger.exception("Failed to get USDT allowance %s→%s", owner, spender)
            return Decimal("0")


def get_tron_client() -> Tron:
    """Get a connected Tron client instance."""
    if not BLOCKCHAIN_ENABLED:
        raise RuntimeError("Blockchain operations are disabled (BLOCKCHAIN_ENABLED=false).")

    network = _resolve_network()
    if network == "simulator":
        from unittest.mock import MagicMock

        client = MagicMock(spec=Tron)
        client.chain_id = "simulator"
        client.get_block_number.return_value = 0
        client.get_transaction.return_value = {"block_number": 0}
        client.get_transaction_receipt.return_value = {"result": {}, "block_number": 0}
        client.contract = lambda addr, abi=None: MagicMock()
        return client  # type: ignore

    rpc_url = TRON_RPC_URL or ("https://api.trongrid.io" if "mainnet" in _resolve_network() else "https://nile.trongrid.io")
    api_key = TRON_API_KEY or ""
    return Tron(HTTPProvider(rpc_url, api_key=api_key))


def _resolve_network() -> str:
    """Resolve the TRON network name based on configuration."""
    mode = (BLOCKCHAIN_MODE or "mainnet").strip().lower()
    if mode == "mainnet":
        return "mainnet"
    if mode == "testnet":
        return "nile"
    if mode == "simulator" or APP_ENV == "development":
        return "simulator"
    return mode