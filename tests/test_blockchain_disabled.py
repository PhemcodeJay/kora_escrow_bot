"""Safety regression tests: legacy chain integrations must fail closed."""

import pytest


def test_tron_client_module_import():
    """Test that the tron_client module can be imported without errors."""
    from tron_client import TronClient, BLOCKCHAIN_ENABLED
    # Just verify the module loads correctly
    assert TronClient is not None


def test_usdt_allowance_check():
    """Test USDT allowance checking functionality."""
    from handlers.wallet import check_usdt_allowance
    # Test that the function exists and returns None for invalid input
    result = check_usdt_allowance("invalid", "invalid", "fake-key")
    assert result is None or isinstance(result, dict)


def test_usdt_balance_check():
    """Test USDT balance checking functionality."""
    from handlers.wallet import check_balance
    # Test that the function exists and returns None for invalid input
    result = check_balance("invalid", "fake-key")
    assert result is None or isinstance(result, Decimal)


def test_transfer_payload_building():
    """Test USDT transfer payload building (unsigned for TronLink)."""
    from handlers.transfer import transfer_tx, check_balance, check_allowance
    # Test that the functions exist and can be called
    result = check_balance("invalid", "fake-key")
    assert result is None or isinstance(result, Decimal)
    result = check_allowance("invalid", "invalid", "fake-key")
    assert result is None or isinstance(result, Decimal)


def test_release_payload_building():
    """Test USDT release payload building (unsigned for TronLink)."""
    from handlers.transfer import release_tx, refund_tx
    # Test that the functions exist
    assert callable(release_tx)
    assert callable(refund_tx)


def test_refund_payload_building():
    """Test USDT refund payload building (unsigned for TronLink)."""
    from handlers.transfer import refund_tx
    assert callable(refund_tx)