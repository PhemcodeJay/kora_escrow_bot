from config import BLOCKCHAIN_ENABLED, BLOCKCHAIN_MODE


def test_blockchain_settlement_is_hard_disabled():
    assert BLOCKCHAIN_ENABLED is False
    assert BLOCKCHAIN_MODE == "disabled"
