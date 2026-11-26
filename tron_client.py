"""Tron client for TRC-20 USDT escrow bot.

Handles TronGrid RPC interactions, USDT contract calls,
and transaction building for TRC-20 token transfers.
"""

from typing import Optional, Dict, Any
from datetime import datetime, timedelta


# USDT TRC-20 Contract Address
USDT_CONTRACT_ADDRESS = "0xdAC17F958D2ee523a2206206994597C13D4d1338"

# USDT has 6 decimals
USDT_DECIMALS = 6

# Default transaction timeout (seconds)
DEFAULT_TIMEOUT = 600  # 10 minutes

class TronClient:
    """Tron blockchain client for USDT TRC-20 escrow operations."""

    def __init__(self, api_key: str, network: str = "shasta"):
        """Initialize Tron client.

        Args:
            api_key: TronGrid API key
            network: Network name - "shasta" (testnet), "nile" (testnet), "mainnet"
        """
        from tronpy import Tron
        from tronpy.keys import PrivateKey

        self.tron = Tron(api_key, network=network)
        self.network = network
        self.usdt_address = USDT_CONTRACT_ADDRESS
        self.usdt_decimals = USDT_DECIMALS

    def get_account(self, address: str) -> Optional[Dict[str, Any]]:
        """Get account info from TronGrid."""
        try:
            acc = self.tron.account(address)
            return {
                "address": acc["address"],
                "balance": acc["balance"],  # in SUN (1 TRX = 1,000,000 SUN)
                "energy": acc.get("energy", 0),
                "net_weight": acc.get("net_weight", 0),
            }
        except Exception as e:
            print(f"Error getting account: {e}")
            return None

    def get_usdt_balance(self, address: str) -> Optional[float]:
        """Get USDT TRC-20 balance for an address.

        Returns balance in USDT (not SUN).
        """
        try:
            contract = self.tron.contract(self.usdt_address)
            balance = contract.balanceOf(address)
            # Convert from SUN to USDT (6 decimals)
            usdt_balance = balance / (10 ** self.usdt_decimals)
            return round(usdt_balance, 6)
        except Exception as e:
            print(f"Error getting USDT balance: {e}")
            return None

    def get_usdt_allowance(self, owner: str, spender: str) -> Optional[float]:
        """Get USDT allowance - how much spender can transfer from owner.

        Returns amount in USDT (not SUN).
        """
        try:
            contract = self.tron.contract(self.usdt_address)
            allowance = contract.allowance(owner, spender)
            # Convert from SUN to USDT (6 decimals)
            usdt_allowance = allowance / (10 ** self.usdt_decimals)
            return round(usdt_allowance, 6)
        except Exception as e:
            print(f"Error getting USDT allowance: {e}")
            return None
def build_transfer_transaction(
        self,
        from_address: str,
        to_address: str,
        amount_usdt: float,
        private_key: str,
        fee_limit: int = 10_000_000,
    ) -> Optional[Dict[str, Any]]:
        """Build a USDT transfer transaction.

        Uses the existing USDT contract's transfer method.
        Returns transaction dict ready for signing.

        Args:
            from_address: Sender's Tron address
            to_address: Receiver's Tron address
            amount_usdt: Amount in USDT (will be converted to raw)
            private_key: Sender's private key (for signing)
            fee_limit: Transaction fee limit in SUN

        Returns:
            Transaction dict or None if error
        """
        try:
            from tronpy.keys import PrivateKey

            # Convert USDT amount to raw (6 decimals)
            amount_raw = int(amount_usdt * (10 ** self.usdt_decimals))

            # Get the contract instance
            contract = self.tron.contract(self.usdt_address)

            # Build transfer transaction
            transaction = transaction.build_transfer(
                to_address,
                amount_raw,
            )

            # Sign with private key
            private_key_obj = PrivateKey(private_key)
            signed_txn = transaction.sign(private_key_obj)

            # Get the raw transaction
            raw_txn = signed_txn._to_dict()

            return {
                "to": raw_txn["to"],
                "fee_limit": fee_limit,
                "energy_fee_limit": fee_limit,
                "net_fee": 0,
                "call_data": raw_txn.get("contract", [{}])[0].get("parameter", {}).get("value", {}).get("contract", None),
                "visible": False,
            }
        except Exception as e:
            print(f"Error building transfer transaction: {e}")
            return None

    def build_approve_transaction(
        self,
        from_address: str,
        spender: str,
        amount_usdt: float,
        private_key: str,
        fee_limit: int = 10_000_000,
    ) -> Optional[Dict[str, Any]]:
        """Build a USDT Approve transaction.

        Approves the spender (escrow address) to transfer USDT from owner.

        Args:
            from_address: Owner's Tron address
            spender: Address allowed to spend (usually escrow address)
            amount_usdt: Amount to approve in USDT
            private_key: Owner's private key
            fee_limit: Transaction fee limit in SUN

        Returns:
            Transaction dict or None if error
        """
        try:
            from tronpy.keys import PrivateKey

            # Convert USDT amount to raw
            amount_raw = int(amount_usdt * (10 ** self.usdt_decimals))

            # Get the contract instance
            contract = self.tron.contract(self.usdt_address)

            # Build approve transaction
            transaction = transaction.build_approve(spender, amount_raw)

            # Sign with private key
            private_key_obj = PrivateKey(private_key)
            signed_txn = transaction.sign(private_key_obj)

            # Get the raw transaction
            raw_txn = signed_txn._to_dict()

            return {
                "to": raw_txn["to"],
                "fee_limit": fee_limit,
                "energy_fee_limit": fee_limit,
                "net_fee": 0,
                "call_data": raw_txn.get("contract", [{}])[0].get("parameter", {}).get("value", {}).get("contract", None),
                "visible": False,
            }
        except Exception as e:
            print(f"Error building approve transaction: {e}")
            return None

    def parse_transaction_result(self, result: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Parse and validate a transaction result.

        Args:
            result: Transaction result from TronGrid

        Returns:
            Parsed result or None if failed
        """
        try:
            if result.get("result") == "success":
                return {
                    "status": "success",
                    "transaction_id": result.get("transaction_id"),
                    "block_number": result.get("block_number"),
                    "message": result.get("ret_msg", ""),
                }
            else:
                return {
                    "status": "failed",
                    "error": result.get("ret_msg", "Unknown error"),
                    "transaction_id": result.get("transaction_id"),
                }
        except Exception as e:
            print(f"Error parsing transaction result: {e}")
            return None


def quick_usdt_balance(tron_client: TronClient, address: str) -> Optional[float]:
    """Quick USDT balance check."""
    return tron_client.get_usdt_balance(address)


def quick_usdt_allowance(tron_client: TronClient, owner: str, spender: str) -> Optional[float]:
    """Quick USDT allowance check."""
    return tron_client.get_usdt_allowance(owner, spender)