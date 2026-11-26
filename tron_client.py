BLOCKCHAIN_ENABLED = True
USDT_CONTRACT_ADDRESS = "0xdAC17F958D2ee523a2206206994597C13D4d1338"
USDT_DECIMALS = 6
DEFAULT_FEE_LIMIT = 10_000_000

class TronClient:
    def __init__(self, api_key, network="mainnet"):
        self.network = network
        self.usdt_address = USDT_CONTRACT_ADDRESS
        self.usdt_decimals = USDT_DECIMALS
        self.rpc = None  # Initialize later

    def get_usdt_balance(self, address):
        try:
            import tonic
            contract = self.rpc.contract(self.usdt_address)
            balance = contract.balanceOf(address)
            return round(balance / (10 ** self.usdt_decimals), 6)
        except Exception as e:
            print(f"Error: {e}")
            return None

    def build_transfer_tx(self, from_private_key, to_address, amount_usdt, fee_limit=DEFAULT_FEE_LIMIT):
        try:
            from tonic import PrivateKey
            amount_raw = int(amount_usdt * (10 ** self.usdt_decimals))
            contract = self.rpc.contract(self.usdt_address)
            txn = contract.transfer(to_address, amount_raw)
            signed = txn.sign(PrivateKey(from_private_key))
            return {"raw_hex": signed.raw_hex(), "chain_id": self.network}
        except Exception as e:
            print(f"Transfer error: {e}")
            return None

    def build_approve_tx(self, from_private_key, spender, amount_usdt, fee_limit=DEFAULT_FEE_LIMIT):
        try:
            from tonic import PrivateKey
            amount_raw = int(amount_usdt * (10 ** self.usdt_decimals))
            contract = self.rpc.contract(self.usdt_address)
            txn = contract.approve(spender, amount_raw)
            signed = txn.sign(PrivateKey(from_private_key))
            return {"raw_hex": signed.raw_hex(), "chain_id": self.network}
        except Exception as e:
            print(f"Approve error: {e}")
            return None