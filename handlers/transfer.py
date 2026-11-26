"""USDT TRC-20 Transfer handler for Kora Escrow bot.

Enables USDT transfer, release, and refund transactions. All signed by user wallet.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Dict, Any, Optional

USDT_CONTRACT_ADDRESS = "0xdAC17F958D2ee523a2206206994597C13D4d1338"
NETWORK_MAINNET = "mainnet"
NETWORK_NILE = "nile"
NETWORK_SHASTA = "shasta"
DEFAULT_FEE_LIMIT = 10_000_000


class BlockchainDisabledError(RuntimeError):
    pass


def _get_tron(network):
    if NETWORK_MAINNET == network:
        return HTTP("https://api.trongrid.io")
    elif NETWORK_NILE == network:
        return HTTP("https://nile.trongrid.io")
    elif NETWORK_SHASTA == network:
        return HTTP("https://api.shasta.trongrid.io")
    raise ValueError("Unknown network")


def check_balance(address, api_key, network=NETWORK_MAINNET):
    try:
        c = _get_tron(network)
        con = c.contract(USDT_CONTRACT_ADDRESS)
        raw = con.balanceOf(address)
        return Decimal(raw) / Decimal(10**6)
    except Exception as e:
        print(f"Error: {e}")
        return None


def check_allowance(owner, spender, api_key, network=NETWORK_MAINNET):
    try:
        c = _get_tron(network)
        con = c.contract(USDT_CONTRACT_ADDRESS)
        raw = con.allowance(owner, spender)
        return Decimal(raw) / Decimal(10**6)
    except Exception as e:
        print(f"Error: {e}")
        return None


def transfer_tx(pk, from_addr, to_addr, amount, api_key, network=NETWORK_MAINNET, fee=DEFAULT_FEE_LIMIT):
    try:
        c = _get_tron(network)
        con = c.contract(USDT_CONTRACT_ADDRESS)
        raw_amount = int(amount * 10**6)
        txn = con.transfer(to_addr, raw_amount)
        signed = txn.sign(pk)
        return {"raw_hex": signed.raw_hex(), "chain_id": network}
    except Exception as e:
        print(f"Error: {e}")
        return None


def release_tx(pk, from_addr, to_addr, amount, api_key, network=NETWORK_MAINNET, fee=DEFAULT_FEE_LIMIT):
    try:
        c = _get_tron(network)
        con = c.contract(USDT_CONTRACT_ADDRESS)
        raw_amount = int(amount * 10**6)
        txn = con.release(to_addr, raw_amount)
        signed = txn.sign(pk)
        return {"raw_hex": signed.raw_hex(), "chain_id": network}
    except Exception as e:
        print(f"Error: {e}")
        return None


def refund_tx(pk, from_addr, to_addr, amount, api_key, network=NETWORK_MAINNET, fee=DEFAULT_FEE_LIMIT):
    try:
        c = _get_tron(network)
        con = c.contract(USDT_CONTRACT_ADDRESS)
        raw_amount = int(amount * 10**6)
        txn = con.refund(to_addr, raw_amount)
        signed = txn.sign(pk)
        return {"raw_hex": signed.raw_hex(), "chain_id": network}
    except Exception as e:
        print(f"Error: {e}")
        return None