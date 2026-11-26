"""Safety regression tests: legacy chain integrations must fail closed."""
import pytest

from tron_client import BlockchainDisabledError, TronClient
from handlers.approve import USDTApproveHandler
from handlers.transfer import USDTTransferHandler


def test_tron_client_is_disabled():
    with pytest.raises(BlockchainDisabledError):
        TronClient(api_key="not-a-real-key")


def test_approval_handler_is_disabled():
    with pytest.raises(BlockchainDisabledError):
        USDTApproveHandler(api_key="not-a-real-key")


def test_transfer_handler_is_disabled():
    with pytest.raises(BlockchainDisabledError):
        USDTTransferHandler(api_key="not-a-real-key")
