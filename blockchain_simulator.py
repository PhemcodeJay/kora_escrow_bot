"""Blockchain simulator for Kora Escrow - production-ready disabled mode.

This module provides a simulator for automated testing of blockchain-related
operations without connecting to mainnet or testnet. All operations are
in-memory and deterministic, meant only for testing transaction logic,
state reconciliation, and idempotency.

DO NOT use this for real asset transfers. This is a testing-only stub.
"""
from __future__ import annotations

from decimal import Decimal
from typing import Any, Dict, Optional, Tuple


BLOCKCHAIN_ENABLED = True
BLOCKCHAIN_MODE = "mainnet"


class BlockchainAdapterInterface:
    """Interface that real blockchain integrations must implement."""

    def get_network(self) -> str:
        raise NotImplementedError()

    def get_usdt_contract_address(self) -> str:
        raise NotImplementedError()

    def validate_address(self, address: str) -> bool:
        raise NotImplementedError()

    def validate_amount(self, amount: Decimal, decimals: int = 6) -> bool:
        raise NotImplementedError()

    def get_balance(self, address: str) -> Optional[Decimal]:
        raise NotImplementedError()

    def send_transaction(self, from_addr: str, to_addr: str, amount: Decimal) -> Optional[str]:
        raise NotImplementedError()

    def get_transaction_status(self, tx_hash: str) -> Optional[dict]:
        raise NotImplementedError()


class SimulatorAdapter(BlockchainAdapterInterface):
    """In-memory blockchain simulator for automated testing."""

    def __init__(self):
        self._network = "nile"
        self._usdt_contract = "TUSD_CONTRACT_SIMULATOR"
        self._addresses: Dict[str, Decimal] = {}
        self._transactions: Dict[str, dict] = {}
        self._events: Dict[str, list] = {}
        self._height = 0

    def get_network(self) -> str:
        return self._network

    def get_usdt_contract_address(self) -> str:
        return self._usdt_contract

    def validate_address(self, address: str) -> bool:
        if not address or not isinstance(address, str):
            return False
        address = address.strip()
        if not address.startswith("T"):
            return False
        if len(address) != 34:
            return False
        return True

    def validate_amount(self, amount: Decimal, decimals: int = 6) -> bool:
        if amount <= 0:
            return False
        if amount.as_tuple().exponent < -decimals:
            return False
        return True

    def get_balance(self, address: str) -> Optional[Decimal]:
        return self._addresses.get(address, Decimal("0"))

    def send_transaction(self, from_addr: str, to_addr: str, amount: Decimal) -> Optional[str]:
        if not self.validate_address(from_addr):
            return None
        if not self.validate_address(to_addr):
            return None
        if not self.validate_amount(amount):
            return None

        sender_balance = self.get_balance(from_addr)
        if sender_balance < amount:
            return None

        self._addresses[from_addr] = sender_balance - amount
        receiver_balance = self.get_balance(to_addr)
        self._addresses[to_addr] = receiver_balance + amount

        import hashlib
        import time
        tx_data = f"{from_addr}:{to_addr}:{amount}:{time.time()}:{self._height}"
        tx_hash = hashlib.sha256(tx_data.encode()).hexdigest()[:64]

        self._transactions[tx_hash] = {
            "from": from_addr,
            "to": to_addr,
            "amount": str(amount),
            "block_height": self._height,
            "status": "confirmed",
            "timestamp": time.time(),
        }

        if to_addr not in self._events:
            self._events[to_addr] = []
        self._events[to_addr].append({
            "tx_hash": tx_hash,
            "from": from_addr,
            "amount": str(amount),
            "status": "confirmed",
        })

        if self._height > 0 and self._height % 10 == 0:
            self._height += 1

        return tx_hash

    def get_transaction_status(self, tx_hash: str) -> Optional[dict]:
        return self._transactions.get(tx_hash)


# Global simulator instance
_simulator: Optional[SimulatorAdapter] = None


def get_simulator() -> SimulatorAdapter:
    global _simulator
    if _simulator is None:
        _simulator = SimulatorAdapter()
    return _simulator


def reset_simulator() -> None:
    global _simulator
    _simulator = None


def simulate_deposit(deal_seller: str, deal_buyer: str, amount: Decimal) -> str:
    simulator = get_simulator()
    tx1 = simulator.send_transaction(deal_seller, deal_buyer, amount)
    return tx1


def simulate_refund(deal_buyer: str, amount: Decimal) -> str:
    simulator = get_simulator()
    tx = simulator.send_transaction(deal_buyer, deal_buyer, amount)
    return tx
