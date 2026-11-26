"""Disputes handler for TRC-20 USDT escrow bot.

Handles the 48-hour timeout flow and dispute mechanism
for USDT TRC-20 escrow operations.
"""

from typing import Optional, Dict, Any
from datetime import datetime, timedelta

# Timeout configuration
REFUND_TIMEOUT_HOURS = 48  # 48 hours for refund after funding
REFUND_TIMEOUT_SECONDS = REFUND_TIMEOUT_HOURS * 3600


class USDTDisputeHandler:
    """Handler for USDT TRC-20 dispute and timeout operations."""

    def __init__(self, api_key: str, network: str = "shasta"):
        """Initialize dispute handler.

        Args:
            api_key: TronGrid API key
            network: Network name - "shasta" (testnet), "nile" (testnet), "mainnet"
        """
        self.tron = Tron(api_key, network=network)
        self.usdt_contract = self.tron.contract(USDT_CONTRACT_ADDRESS)

    def check_refund_eligibility(
        self, funded_time: datetime, current_time: datetime = None
    ) -> Dict[str, Any]:
        """Check if USDT is eligible for refund after timeout.

        Args:
            funded_time: When the escrow was funded
            current_time: Current time (defaults to now)

        Returns:
            Dict with eligibility status and details
        """
        if current_time is None:
            current_time = datetime.utcnow()

        timeout_delta = current_time - funded_time
        timeout_met = timeout_delta.total_seconds() >= REFUND_TIMEOUT_SECONDS

        return {
            "eligible_for_refund": timeout_met,
            "timeout_hours": REFUND_TIMEOUT_HOURS,
            "timeout_met": timeout_met,
            "time_elapsed_hours": round(timeout_delta.total_seconds() / 3600, 2),
            "time_remaining_hours": round(
                max(0, REFUND_TIMEOUT_HOURS - timeout_delta.total_seconds() / 3600), 2
            ),
            "funded_at": funded_time.isoformat(),
            "checked_at": current_time.isoformat() if current_time else datetime.utcnow().isoformat(),
        }

    def get_status_message(self, eligibility: Dict[str, Any]) -> str:
        """Get a human-readable status message.

        Args:
            eligibility: Result from check_refund_eligibility

        Returns:
            Status message string
        """
        if eligibility["eligible_for_refund"]:
            return (
                f"⏰ <b>Refund Eligible!</b>\n\n"
                f"48-hour timeout has passed.\n"
                f"• Time elapsed: {eligibility['time_elapsed_hours']} hours\n"
                f"• Request a refund using the refund command.\n\n"
                f"⚠️ Note: This will refund the full USDT amount to the buyer."
            )
        else:
            return (
                f"⏳ <b>Still Within Timeout Period</b>\n\n"
                f"• Time elapsed: {eligibility['time_elapsed_hours']} hours\n"
                f"• Time remaining: {eligibility['time_remaining_hours']} hours\n"
                f"• Total timeout: {eligibility['timeout_hours']} hours\n"
                f"• Use /dispute to start a dispute if needed."
            )


# Convenience function
def check_refund_eligibility(
    funded_time: datetime, current_time: datetime = None
) -> Dict[str, Any]:
    """Quick refund eligibility check."""
    from handlers.disputes import USDTDisputeHandler
    handler = USDTDisputeHandler(api_key="your_trongrid_api_key", network="shasta")
    return handler.check_refund_eligibility(funded_time, current_time)


def get_status_message(eligibility: Dict[str, Any]) -> str:
    """Quick status message generation."""
    from handlers.disputes import USDTDisputeHandler
    handler = USDTDisputeHandler(api_key="your_trongrid_api_key", network="shasta")
    return handler.get_status_message(eligibility)