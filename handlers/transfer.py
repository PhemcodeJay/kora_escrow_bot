"""USDT Transfer handler for TRC-20 USDT escrow bot.

Handles the USDT TransferFrom transaction flow for:
- Release: Buyer releases USDT to seller after receiving goods
- Refund: Buyer refunds USDT after deadline or dispute
"""

from typing import Optional, Dict, Any
from datetime import datetime, timedelta

from tronpy import Tron
from tronpy.keys import PrivateKey

# USDT TRC-20 Contract Address
USDT_CONTRACT_ADDRESS = "0xdAC17F958D2ee523a2206206994597C13D4d1338"

# Default timeouts
REFUND_TIMEOUT_HOURS = 48  # 48 hours for refund after funding
RELEASE_TIMEOUT_SECONDS = 600  # 10 minutes for transaction validity


class USDTTransferHandler:
    """Handler for USDT TRC-20 TransferFrom transactions."""

    def __init__(self, api_key: str, network: str = "shasta"):
        """Initialize USDT transfer handler.

        Args:
            api_key: TronGrid API key
            network: Network name - "shasta" (testnet), "nile" (testnet), "mainnet"
        """
        self.tron = Tron(api_key, network=network)
        self.usdt_contract = self.tron.contract(USDT_CONTRACT_ADDRESS)

    def check_allowance(
        self, owner: str, spender: str, amount_usdt: Optional[float] = None
    ) -> Optional[float]:
        """Check USDT allowance from owner to spender.

        Args:
            owner: USDT owner's Tron address
            spender: Address allowed to spend (escrow address)
            amount_usdt: Optional specific amount to check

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

    def build_transfer_from_transaction(
        self,
        from_address: str,
        to_address: str,
        amount_usdt: float,
        private_key: str,
    ) -> Optional[Dict[str, Any]]:
        """Build a USDT TransferFrom transaction.

        Used for both Release (buyer to seller) and Refund (buyer to himself).

        Args:
            from_address: Address transferring USDT (buyer's address)
            to_address: Address receiving USDT (seller's address or buyer's own address)
            amount_usdt: Amount in USDT to transfer
            private_key: Private key for signing

        Returns:
            Transaction dict ready for signing, or None if error
        """
        try:
            # Convert USDT amount to raw (6 decimals)
            amount_raw = int(amount_usdt * (10 ** 6))

            # Build transfer transaction
            transaction = self.usdt_contract.build_transfer(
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
                "fee_limit": 10_000_000,
                "energy_fee_limit": 10_000_000,
                "net_fee": 0,
                "call_data": raw_txn.get("contract", [{}])[0].get("parameter", {}).get("value", {}).get("contract"),
                "visible": False,
            }
        except Exception as e:
            print(f"Error building transferFrom transaction: {e}")
            return None

    def parse_transfer_result(self, result: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Parse and validate a TransferFrom transaction result.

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
                    "amount_usdt": self._usdt_from_raw(
                        result.get("contract", [{}])[0].get("parameter", {}).get("value", {}).get("amount", 0)
                    ),
                }
            else:
                return {
                    "status": "failed",
                    "error": result.get("ret_msg", "Unknown error"),
                    "transaction_id": result.get("transaction_id"),
                }
        except Exception as e:
            print(f"Error parsing transfer result: {e}")
            return None

    def _usdt_from_raw(self, raw_amount: int) -> float:
        """Convert raw USDT amount to USDT format.

        Args:
            raw_amount: Amount in SUN (raw format from TronGrid)

        Returns:
            Amount in USDT (6 decimals)
        """
        return round(raw_amount / (10 ** 6), 6)


# Convenience function
def transfer_usdt(
    tron_handler, from_address: str, to_address: str, amount_usdt: float, private_key: str
) -> Optional[Dict[str, Any]]:
    """Quick USDT transferFrom check."""
    from handlers.transfer import USDTTransferHandler
    handler = USDTTransferHandler(
        api_key="your_trongrid_api_key",
        network="shasta",
    )
    return handler.build_transfer_from_transaction(
        from_address, to_address, amount_usdt, private_key
    )