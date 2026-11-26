"""USDT Approve handler for TRC-20 USDT escrow bot.

Handles the USDT Approve transaction flow where users approve
the escrow contract to spend their USDT tokens.
"""

from typing import Optional, Dict, Any
from datetime import datetime, timedelta

from tronpy import Tron
from tronpy.keys import PrivateKey

# USDT TRC-20 Contract Address
USDT_CONTRACT_ADDRESS = "0xdAC17F958D2ee523a2206206994597C13D4d1338"

# Default timeout for USDT approval (seconds)
APPROVAL_TIMEOUT = 600  # 10 minutes


class USDTApproveHandler:
    """Handler for USDT TRC-20 Approve transactions."""

    def __init__(self, api_key: str, network: str = "shasta"):
        """Initialize USDT approve handler.

        Args:
            api_key: TronGrid API key
            network: Network name - "shasta" (testnet), "nile" (testnet), "mainnet"
        """
        self.tron = Tron(api_key, network=network)
        self.usdt_contract = self.tron.contract(USDT_CONTRACT_ADDRESS)

    def check_allowance(self, owner: str, spender: str) -> Optional[float]:
        """Check USDT allowance from owner to spender.

        Args:
            owner: USDT owner's Tron address
            spender: Address allowed to spend (escrow address)

        Returns:
            Allowance amount in USDT, or None if error
        """
        try:
            allowance = self.usdt_contract.allowance(owner, spender)
            # Convert from SUN to USDT (6 decimals)
            usdt_allowance = allowance / (10 ** 6)
            return round(usdt_allowance, 6)
        except Exception as e:
            print(f"Error checking allowance: {e}")
            return None

    def build_approve_transaction(
        self,
        from_address: str,
        amount_usdt: float,
        private_key: str,
    ) -> Optional[Dict[str, Any]]:
        """Build a USDT Approve transaction.

        Args:
            from_address: Owner's Tron address
            amount_usdt: Amount to approve in USDT
            private_key: Owner's private key for signing

        Returns:
            Transaction dict ready for signing, or None if error
        """
        try:
            # Convert USDT amount to raw (6 decimals)
            amount_raw = int(amount_usdt * (10 ** 6))

            # Build approve transaction using the USDT contract
            transaction = self.usdt_contract.build_approve(
                from_address,
                amount_raw,
            )

            # Sign with private key
            private_key_obj = PrivateKey(private_key)
            signed_txn = transaction.sign(private_key_obj)

            # Get the raw transaction
            raw_txn = signed_txn._to_dict()

            return {
                "to": raw_txn["to"],
                "fee_limit": 10_000_000,
                "energy_fee_limit": 10_000_000,
                "net_fee": 0,
                "call_data": raw_txn.get("contract", [{}])[0].get("parameter", {}).get("value", {}).get("contract"),
                "visible": False,
            }
        except Exception as e:
            print(f"Error building approve transaction: {e}")
            return None

    def parse_approve_result(self, result: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Parse and validate an Approve transaction result.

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
                    "allowance": self.check_allowance(
                        result.get("from_address", ""),
                        result.get("spender", ""),
                    ),
                }
            else:
                return {
                    "status": "failed",
                    "error": result.get("ret_msg", "Unknown error"),
                    "transaction_id": result.get("transaction_id"),
                }
        except Exception as e:
            print(f"Error parsing approve result: {e}")
            return None


# Convenience function
def check_usdt_allowance(tron_client, owner: str, spender: str) -> Optional[float]:
    """Quick USDT allowance check."""
    from handlers.approve import USDTApproveHandler
    handler = USDTApproveHandler(
        api_key="your_trongrid_api_key",
        network="shasta",
    )
    return handler.check_allowance(owner, spender)