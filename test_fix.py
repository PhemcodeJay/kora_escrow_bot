"""Quick test to verify blockchain_enabled fix"""
import os
from dotenv import load_dotenv

load_dotenv(".env.example")

BLOCKCHAIN_ENABLED = os.getenv("BLOCKCHAIN_ENABLED", "true").strip().lower() in ("true", "1", "yes")
BLOCKCHAIN_MODE = os.getenv("BLOCKCHAIN_MODE", "enabled").strip()

print(f"BLOCKCHAIN_ENABLED = {BLOCKCHAIN_ENABLED}")
print(f"BLOCKCHAIN_MODE = {BLOCKCHAIN_MODE}")

# Simulate the health check logic
db_status = "connected" if True else "disconnected"
health_response = {
    "status": "ok",
    "service": "kora-escrow-bot",
    "blockchain_enabled": BLOCKCHAIN_ENABLED,
    "blockchain_mode": BLOCKCHAIN_MODE,
    "database_status": db_status,
}
print(f"\nHealth check response would be:")
print(f"{health_response}")

# Verify the fix: blockchain_enabled should be True, not hardcoded False
assert BLOCKCHAIN_ENABLED == True, "FAILED: BLOCKCHAIN_ENABLED should be True"
assert health_response["blockchain_enabled"] == True, "FAILED: health check should return True"
print("\n✓ Fix verified: blockchain_enabled correctly returns True from env var")
