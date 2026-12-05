import pytest

from config import BLOCKCHAIN_ENABLED, BLOCKCHAIN_MODE
import handlers.transfer as transfer
from handlers.wallet import NETWORK_MAINNET, TronLinkWallet
from handlers.transfer import BlockchainConfigError
from services.accounting import LedgerLine, validate_ledger_lines


def test_blockchain_settlement_is_hard_disabled():
    assert BLOCKCHAIN_ENABLED is False
    assert BLOCKCHAIN_MODE == "disabled"


def test_transfer_network_is_mainnet_only(monkeypatch):
    monkeypatch.setattr(transfer, "BLOCKCHAIN_MODE", "mainnet")
    assert transfer._resolve_network("mainnet") == "mainnet"
    with pytest.raises(BlockchainConfigError, match="Only TRON mainnet"):
        transfer._resolve_network("nile")


def test_wallet_network_is_mainnet_only():
    assert TronLinkWallet().network == NETWORK_MAINNET
    with pytest.raises(ValueError, match="Only TRON mainnet"):
        TronLinkWallet("nile")
    with pytest.raises(ValueError, match="Only TRON mainnet"):
        TronLinkWallet("shasta")


def test_blockchain_simulator_is_local_and_never_claims_confirmation():
    from decimal import Decimal

    from blockchain_simulator import BLOCKCHAIN_ENABLED as SIMULATOR_ENABLED
    from blockchain_simulator import BLOCKCHAIN_MODE as SIMULATOR_MODE
    from blockchain_simulator import get_simulator

    simulator = get_simulator()
    assert SIMULATOR_ENABLED is False
    assert SIMULATOR_MODE == "disabled"
    assert simulator.get_network() == "simulation"
    sender = "T" + "A" * 33
    recipient = "T" + "B" * 33
    simulator._addresses[sender] = Decimal("2")
    tx_hash = simulator.send_transaction(sender, recipient, Decimal("1"))
    assert tx_hash is not None
    assert simulator.get_transaction_status(tx_hash)["status"] == "simulated"


def test_ledger_accepts_balanced_atomic_entries():
    assert validate_ledger_lines(
        [
            LedgerLine("escrow_asset", "debit", 2_500_000),
            LedgerLine("escrow_liability", "credit", 2_500_000),
        ]
    )


@pytest.mark.parametrize(
    "lines",
    [
        [LedgerLine("escrow_asset", "debit", 1)],
        [
            LedgerLine("escrow_asset", "debit", 2),
            LedgerLine("escrow_liability", "credit", 1),
        ],
        [
            LedgerLine("escrow_asset", "debit", 1.5),
            LedgerLine("escrow_liability", "credit", 1.5),
        ],
    ],
)
def test_ledger_rejects_unbalanced_or_non_atomic_entries(lines):
    with pytest.raises(ValueError):
        validate_ledger_lines(lines)
