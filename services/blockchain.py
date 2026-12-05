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
import os
from decimal import Decimal
from typing import Optional

from tronpy import Tron

from config import BLOCKCHAIN_ENABLED
from tron_client import USDT_CONTRACT_ADDRESS

logger = logging.getLogger("kora.blockchain")


# -------------------------------------------------------------------------
# Facade / service initialization
# -------------------------------------------------------------------------

_service: Optional[dict] = None


def init_service() -> None:
    """Keep the unimplemented chain integration fail-closed."""
    global _service
    if not BLOCKCHAIN_ENABLED:
        logger.warning("Blockchain not enabled; service not initialized.")
        return
    raise RuntimeError("Blockchain settlement integration is not implemented.")


def get_service() -> Optional[dict]:
    """Return the global blockchain service dict, or None if not initialized."""
    return _service


class EscrowService:
    """Service for interacting with the USDEscrow smart contract."""

    def __init__(self, tron: Tron, escrow_address: str | None = None) -> None:
        self.tron = tron
        self.escrow_address = escrow_address or os.getenv("ESCROW_CONTRACT_ADDRESS", "").strip()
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
        except Exception:
            logger.exception("Failed to get USDT balance for %s", address)
            raise

    def allowance(self, owner: str, spender: str) -> Decimal:
        """Return USDT allowance (6 decimals)."""
        try:
            raw = self.contract.allowance(owner, spender)
            return Decimal(raw) / 1_000_000
        except Exception:
            logger.exception("Failed to get USDT allowance %s→%s", owner, spender)
            raise


def get_tron_client() -> Tron:
    """Fail closed until the production chain adapter has been implemented."""
    if not BLOCKCHAIN_ENABLED:
        raise RuntimeError("Blockchain operations are disabled (BLOCKCHAIN_ENABLED=false).")
    raise RuntimeError("Blockchain settlement integration is not implemented.")