import os

def env_bool(name, default=False):
    raw = os.getenv(name)
    return default if raw is None else raw.strip().lower() in ("1","true","yes","on")

BLOCKCHAIN_ENABLED = False
BLOCKCHAIN_MODE = "disabled"
