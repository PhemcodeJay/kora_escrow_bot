"""Tron client for TRC-20 USDT escrow bot.

Handles TronGrid RPC interactions, USDT contract calls,
and transaction building for TRC-20 token transfers.

All transaction payloads are unsigned - the user's TronLink
extension signs them. The bot never handles private keys.
"""

BLOCKCHAIN_ENABLED = False
USDT_DECIMALS = 6
DEFAULT_FEE_LIMIT = 10_000_000

# TRC-20 USDT contract address for Tron mainnet
# Official Tron USDT contract (Tether Ltd.): TR7NHqjeKQxGTCi8q8ZY4pL8otSzgjLj6t
USDT_CONTRACT_ADDRESS = "TR7NHqjeKQxGTCi8q8ZY4pL8otSzgjLj6t"

class TronClient:
    """Tron blockchain client for USDT TRC-20 escrow operations.

    Supports mainnet, Nile testnet, and Shasta testnet.
    All USDT transactions use the standard USDT TRC-20 contract address.
    All transaction payloads are unsigned - user's TronLink extension signs them.
    """

    def __init__(self, api_key: str, network: str = "mainnet"):
        """Initialize Tron client.

        Args:
            api_key: TronGrid API key
            network: Network name - "mainnet", "nile", or "shasta"
        """
        import json
        from urllib import parse
        from urllib.request import Request, urlopen

        class TronGridHTTP:
            """Small standard-library HTTP client for TronGrid endpoints."""

            def __init__(self, base_url: str, api_key: str):
                self.base_url = base_url.rstrip("/")
                self.api_key = api_key

            def post(self, path: str, payload: dict | None = None):
                body = json.dumps(payload or {}).encode("utf-8")
                request = Request(
                    f"{self.base_url}/{path.lstrip('/')}",
                    data=body,
                    headers={
                        "Content-Type": "application/json",
                        "TRON-PRO-API-KEY": self.api_key,
                    },
                    method="POST",
                )
                with urlopen(request) as response:
                    return json.loads(response.read().decode("utf-8"))

            def get(self, path: str, params: dict | None = None):
                url = f"{self.base_url}/{path.lstrip('/')}"
                if params:
                    url = f"{url}?{parse.urlencode(params)}"
                request = Request(
                    url,
                    headers={"TRON-PRO-API-KEY": self.api_key},
                    method="GET",
                )
                with urlopen(request) as response:
                    return json.loads(response.read().decode("utf-8"))

        if network == "mainnet":
            self.rpc = TronGridHTTP("https://api.trongrid.io", api_key)
            self.chain_id = "mainnet"
        elif network == "nile":
            self.rpc = TronGridHTTP("https://nile.trongrid.io", api_key)
            self.chain_id = "nile"
        elif network == "shasta":
            self.rpc = TronGridHTTP("https://api.shasta.trongrid.io", api_key)
            self.chain_id = "shasta"
        else:
            raise ValueError(f"Unknown network: {network}")

        self.network = network
        self.usdt_address = USDT_CONTRACT_ADDRESS
        self.usdt_decimals = USDT_DECIMALS
