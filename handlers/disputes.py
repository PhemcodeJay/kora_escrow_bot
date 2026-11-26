"""Pure time calculation helper; does not interact with any blockchain."""
from datetime import datetime, timezone

REFUND_TIMEOUT_HOURS = 48
REFUND_TIMEOUT_SECONDS = REFUND_TIMEOUT_HOURS * 3600


def check_refund_eligibility(funded_time: datetime, current_time: datetime | None = None):
    """Calculate whether 48 hours elapsed. This does NOT initiate a refund."""
    now = current_time or datetime.now(timezone.utc)
    funded = funded_time if funded_time.tzinfo else funded_time.replace(tzinfo=timezone.utc)
    elapsed = (now - funded).total_seconds()
    return {
        "eligible_for_refund": elapsed >= REFUND_TIMEOUT_SECONDS,
        "timeout_hours": REFUND_TIMEOUT_HOURS,
        "time_elapsed_hours": round(elapsed / 3600, 2),
        "time_remaining_hours": round(max(0, REFUND_TIMEOUT_HOURS - elapsed / 3600), 2),
        "funded_at": funded.isoformat(),
        "checked_at": now.isoformat(),
        "note": "Eligibility calculation only; no refund transaction is created.",
    }


def get_status_message(eligibility: dict) -> str:
    if eligibility["eligible_for_refund"]:
        return "48-hour threshold elapsed. Manual review is required; no refund was initiated."
    return f"48-hour threshold has not elapsed. Approximately {eligibility['time_remaining_hours']} hours remain."
