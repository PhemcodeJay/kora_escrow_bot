"""TON client for contract state polling and building transaction payloads."""

from typing import Optional, Dict, Any, Callable
import time
import base64

from pytoniq import LiteClient
from pytoniq.namedtuple import Address
from pytoniq import begin_cell


# Network configuration
TESTNET_ENDPOINT = "https://testnet.toncenter.com/api/v2/jsonRPC"
MAINNET_ENDPOINT = "https://mainnet.toncenter.com/api/v2/jsonRPC"

VALID_UNTIL_SECONDS = 600


def get_network_endpoint(network: str) -> str:
    """Return the RPC endpoint for the given network."""
    if network == "testnet":
        return TESTNET_ENDPOINT
    elif network == "mainnet":
        return MAINNET_ENDPOINT
    else:
        raise ValueError(f"Unknown network: {network}")
async def wait_for_funding(
    client: LiteClient,
    contract_address: str,
    timeout_seconds: int = 300,
) -> Optional[Dict[str, Any]]:
    """Wait until the escrow contract shows FUNDED state.

    Args:
        client: PyToniq LiteClient connected to the network
        contract_address: Escrow contract address
        timeout_seconds: Max time to wait for funding

    Returns:
        Contract state dict once FUNDED, None if timed out
    """
    contract_addr = Address(contract_address)

    def is_funded(state: Dict[str, Any]) -> bool:
        """Check if contract state is FUNDED."""
        current_state = state.get("state_path", "") or state.get("state", "")
        return "FUNDED" in str(current_state).upper()

    return await poll_contract_state(
        client, contract_addr, is_funded, timeout_seconds
    )


async def wait_for_release(
    client: LiteClient,
    contract_address: str,
    timeout_seconds: int = 300,
) -> Optional[Dict[str, Any]]:
    """Wait until the escrow contract shows RELEASED state."""

    def is_released(state: Dict[str, Any]) -> bool:
        """Check if contract state is RELEASED."""
        current_state = state.get("state_path", "") or state.get("state", "")
        return "RELEASED" in str(current_state).upper()

    return await poll_contract_state(
        client, contract_addr, is_released, timeout_seconds
    )


def build_deposit_payload(
    amount_nanotons: int,
    contract_address: str,
) -> Dict[str, Any]:
    """Build a TON Connect sendTransaction payload for deposit.

    The payload is built using pytoniq's begin_cell() helpers.
    The op code must match the deployed Tact contract op codes.

    Args:
        amount_nanotons: Amount to deposit in nanoTON (1 TON = 10^9 nanotons)
        contract_address: Escrow contract address

    Returns:
        Transaction dict valid for TON Connect sendTransaction
    """
    from pytoniq import begin_cell

    # Opcode for deposit - MUST match the deployed Tact contract
    # This is a placeholder - replace with actual opcode from your contract
    DEPOSIT_OPCODE = 0x11de0a73

    msg_cell = (
        begin_cell()
        .store_uint(DEPOSIT_OPCODE, 32)
        .store_coins(amount_nanotons)
        .end_cell()
    )

    payload_b64 = base64.b64encode(msg_cell.to_boc()[0]).decode()

    transaction = {
        "validUntil": int(time.time()) + VALID_UNTIL_SECONDS,
        "messages": [
            {
                "address": contract_address,
                "amount": str(amount_nanotons),
                "payload": payload_b64,
            }
        ],
    }
    return transaction


def build_release_payload(
    contract_address: str,
) -> Dict[str, Any]:
    """Build a TON Connect sendTransaction payload for release.

    Buyer clicks "I received it" -> bot builds release() transaction.

    Args:
        contract_address: Escrow contract address

    Returns:
        Transaction dict for TON Connect sendTransaction
    """
    from pytoniq import begin_cell

    # Opcode for release - MUST match the contract
    RELEASE_OPCODE = 0x2bce0a73  # Placeholder - match your contract

    msg_cell = (
        begin_cell()
        .store_uint(RELEASE_OPCODE, 32)
        .end_cell()
    )

    payload_b64 = base64.b64encode(msg_cell.to_boc()[0]).decode()

    transaction = {
        "validUntil": int(time.time()) + VALID_UNTIL_SECONDS,
        "messages": [
            {
                "address": contract_address,
                "amount": "0",
                "payload": payload_b64,
            }
        ],
    }
    return transaction


def build_refund_payload(
    contract_address: str,
) -> Dict[str, Any]:
    """Build a TON Connect sendTransaction payload for refund.

    Seller can click "Cancel / Refund" before delivery.
    Buyer can trigger refund after timeout.

    Args:
        contract_address: Escrow contract address

    Returns:
        Transaction dict for TON Connect sendTransaction
    """
    from pytoniq import begin_cell

    # Opcode for refund - MUST match the contract
    REFUND_OPCODE = 0x3abfa5a3  # Placeholder - match your contract

    msg_cell = (
        begin_cell()
        .store_uint(REFUND_OPCODE, 32)
        .end_cell()
    )

    payload_b64 = base64.b64encode(msg_cell.to_boc()[0]).decode()

    transaction = {
        "validUntil": int(time.time()) + VALID_UNTIL_SECONDS,
        "messages": [
            {
                "address": contract_address,
                "amount": "0",
                "payload": payload_b64,
            }
        ],
    }
    return transaction