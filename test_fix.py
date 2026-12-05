import pytest

import handlers.transfer as transfer
from config import BLOCKCHAIN_ENABLED, BLOCKCHAIN_MODE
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
