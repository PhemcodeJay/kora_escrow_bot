"""Blockchain enabled tests: features active on mainnet."""

import pytest
from decimal import Decimal


def test_blockchain_enabled_by_default():
    """Test that blockchain is enabled by configuration."""
    from bot import BLOCKCHAIN_ENABLED, BLOCKCHAIN_MODE
    assert BLOCKCHAIN_ENABLED is True
    assert BLOCKCHAIN_MODE == "mainnet"


def test_simulator_import_and_basic_ops():
    """Test that the simulator can be imported and used for basic operations."""
    from blockchain_simulator import SimulatorAdapter, get_simulator, reset_simulator

    reset_simulator()
    simulator = get_simulator()

    # Test basic simulator operations
    assert simulator.get_network() == "nile"
    assert simulator.get_usdt_contract_address() == "TUSD_CONTRACT_SIMULATOR"

    # Test address validation (TRON format)
    assert simulator.validate_address("TJyourAddressHere1234567") is False  # wrong length
    assert simulator.validate_address("T") is False  # too short

    # Test amount validation
    assert simulator.validate_amount(Decimal("100.123456")) is True
    assert simulator.validate_amount(Decimal("0")) is False
    assert simulator.validate_amount(Decimal("-10")) is False

    # Test balance operations
    balance = simulator.get_balance("TJTESTADDRESS1234567890")
    assert balance == Decimal("0")

    # Test transaction sending
    tx_hash = simulator.send_transaction(
        "TJSELLER1234567890ABCDEFGHIJKLMN",  # 34-char TRON-style
        "TJBUYER1234567890ABCDEFGHIJKLMN",    # 34-char TRON-style
        Decimal("50.123456"),
    )
    assert tx_hash is not None
    assert len(tx_hash) == 64  # SHA256 truncated

    # Test balance after transaction
    balance = simulator.get_balance("TJSELLER1234567890ABCDEFGHIJKLMN")
    assert balance == Decimal("0")  # All sent

    balance = simulator.get_balance("TJBUYER1234567890ABCDEFGHIJKLMN")
    assert balance == Decimal("50.123456")  # Received

    # Test transaction status
    status = simulator.get_transaction_status(tx_hash)
    assert status is not None
    assert status["status"] == "confirmed"

    # Test reconciliation
    success, message = simulator.reconcile_transaction(
        tx_hash, deal_id=1, expected_amount=Decimal("50.123456")
    )
    assert success is True
    assert "reconciled" in message.lower()

    # Test reconciliation with wrong amount
    success, message = simulator.reconcile_transaction(
        tx_hash, deal_id=1, expected_amount=Decimal("25.000000")
    )
    assert success is False

    # Test reset
    reset_simulator()
    simulator_after = get_simulator()
    balance_after = simulator_after.get_balance("TJBUYER1234567890ABCDEFGHIJKLMN")
    assert balance_after == Decimal("0")  # State cleared


def test_simulator_insufficient_funds():
    """Test that simulator rejects transactions with insufficient funds."""
    from blockchain_simulator import get_simulator, reset_simulator

    reset_simulator()
    simulator = get_simulator()

    # Send from address with no balance
    tx_hash = simulator.send_transaction(
        "TJSELLER1234567890ABCDEFGHIJKLMN",
        "TJBUYER1234567890ABCDEFGHIJKLMN",
        Decimal("100.000000"),
    )
    assert tx_hash is None  # Should fail: insufficient funds


def test_simulator_invalid_address():
    """Test that simulator rejects transactions with invalid addresses."""
    from blockchain_simulator import get_simulator, reset_simulator

    reset_simulator()
    simulator = get_simulator()

    # Test with non-TRON address
    tx_hash = simulator.send_transaction(
        "invalid_address",
        "TJBUYER1234567890ABCDEFGHIJKLMN",
        Decimal("10.000000"),
    )
    assert tx_hash is None

    tx_hash = simulator.send_transaction(
        "TJSELLER1234567890ABCDEFGHIJKLMN",
        "also_invalid",
        Decimal("10.000000"),
    )
    assert tx_hash is None


def test_adapter_interface():
    """Test that the adapter interface is properly defined."""
    from blockchain_simulator import BlockchainAdapterInterface, SimulatorAdapter

    # Simulator must implement all interface methods
    adapter = SimulatorAdapter()
    methods = [
        "get_network",
        "get_usdt_contract_address",
        "validate_address",
        "validate_amount",
        "get_balance",
        "send_transaction",
        "get_transaction_status",
    ]
    for method in methods:
        assert hasattr(adapter, method), f"Missing method: {method}"

    # Verify it's an instance of the interface
    assert isinstance(adapter, BlockchainAdapterInterface)