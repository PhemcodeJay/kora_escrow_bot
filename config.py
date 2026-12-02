# config.py
import os

def env_bool(name, default=False):
    raw = os.getenv(name)
    return default if raw is None else raw.strip().lower() in ("1","true","yes","on")

BLOCKCHAIN_ENABLED = env_bool("BLOCKCHAIN_ENABLED", False)
_mode = os.getenv("BLOCKCHAIN_MODE", "mainnet" if BLOCKCHAIN_ENABLED else "disabled").strip().lower()
if BLOCKCHAIN_ENABLED and _mode == "disabled":
    _mode = "mainnet"
if not BLOCKCHAIN_ENABLED and _mode != "disabled":
    _mode = "disabled"
BLOCKCHAIN_MODE = _mode