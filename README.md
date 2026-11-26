# TRC-20 USDT Escrow Bot

A non-custodial Telegram bot for TRC-20 USDT escrow using TronLink + Smart Contract.

## Features
- TronLink wallet connection via QR code
- USDT Approve transaction flow
- Release/Refund via TransferFrom
- 48-hour timeout refund path
- /dispute + admin commands
- SQLite persistence

## Installation

1. Install dependencies: pip install -r requirements.txt

2. Configure environment: cp .env.example .env

3. Get test USDT from faucet

4. Run bot: python bot.py

## Usage

### Wallet Connection
1. /start - TronLink QR code displayed
2. Scan QR with TronLink extension
3. Approve connection
4. Wallet stored in database

### Creating a Deal
1. /escrow command
2. Seller username + amount in USDT
3. Deal created + contract address displayed

### Depositing USDT
1. Click Approve USDT
2. Sign Approve tx in TronLink
3. Bot checks approval
4. USDT held in escrow

### Release USDT
1. After receiving goods
2. Release USDT tx in TronLink
3. USDT transferred to seller

### Refund (48h timeout)
1. After 48h without delivery
2. Request Refund tx in TronLink
3. USDT refunded to buyer

### Admin Commands
/admin_orders - list active deals

## Configuration
.env with BOT_TOKEN, TRONGRID_API_KEY, USDT contract, Admin ID

## Testing
End-to-end test with two accounts

## Safety
- Never stores private keys
- All tx signed via TronLink
- 48h timeout
- Network mismatch handling

## Dependencies
- aiogram 3.x
- tronpy
- tronweb
- python-dotenv

## TronLink QR Code
Bot generates QR code for wallet connection

## USDT Details
- Contract: 0xdAC17F958D2ee523a2206206994597C13D4d1338
- Decimals: 6
- Networks: Shasta testnet, Mainnet

## Dispute & Timeout
- 48h timeout after funding
- Buyer can trigger refund
- Admin can view stuck deals

## Network
- shasta (testnet) default
- mainnet with explicit flag

## Safety Warning - CRITICAL READ BEFORE USE

⚠️ **NON-CUSTODIAL MODE (DEFAULT)**:
- The bot **never** holds your private keys or USDT funds
- All transactions are signed by your TronLink wallet
- The bot only builds and broadcasts transactions
- **Your funds are always in your control**

⚠️ **CUSTODIAL MODE (opt-in only, behind CUSTODIAL_MODE=true env flag)**:
- **HIGH RISK**: When CUSTODIAL_MODE=true, the bot holds your TRON private key
- The bot can sign and send transfers on your behalf
- **If the bot server is compromised, your funds can be stolen**
- **Only enable CUSTODIAL_MODE if you trust the bot operator completely**
- **Never enable CUSTODIAL_MODE on production without thorough security audit**
- **Always keep your own backup of the private key**

⚠️ **Network Mismatch Warning**:
- Default network is `shasta` (testnet)
- Setting `NETWORK=mainnet` without proper configuration can result in fund loss
- **Always verify the network matches your wallet and USDT holdings**
- Testnet USDT has no value; mainnet USDT has real value

⚠️ **USDT Decimal Precision**:
- USDT TRC-20 has 6 decimal places
- Always convert amounts as: `amount_usdt * 1_000_000` for raw transactions
- Sending wrong decimal amounts will result in loss of funds

⚠️ **Rate Limiting**:
- TronGrid API has rate limits
- The bot implements backoff retries
- **Do not make excessive API calls** in short periods
- Monitor the bot logs for rate limit warnings

## Production Deployment Checklist

Before deploying to production:

- [ ] **Set CUSTODIAL_MODE=false** (default, recommended)
- [ ] **Configure TRONGRID_API_KEY** with sufficient rate limits
- [ ] **Set ADMIN_TG_ID** to your Telegram user ID
- [ ] **Test on shasta testnet** before mainnet
- [ ] **Fund test wallets** with testnet USDT from faucet
- [ ] **Test the full flow**: create deal → approve → deposit → release/refund
- [ ] **Test dispute flow** with 48-hour timeout
- [ ] **Verify database persistence** works correctly
- [ ] **Test network switch** from shasta to mainnet carefully
- [ ] **Backup your bot.db SQLite file**
- [ ] **Set up monitoring** for bot errors and rate limits

## Getting Testnet USDT

### Shasta Testnet Faucet:
1. Go to: https://faucet.tronscan.org/
2. Enter your Shasta testnet Tron address
3. Click "Request USDT"
4. You'll receive testnet USDT for testing

### Mainnet USDT:
- Purchase from centralized exchanges (Binance, OKX, etc.)
- Or receive from another user
- **Never use testnet faucet USDT on mainnet**

## Verifying Deposits on TronExplorer

1. Find the escrow contract address from the deal
2. Visit: https://shasta.tronscan.org/#/address/<contract_address>
3. Go to "Transactions" tab
4. Look for USDT TRC-20 transfer transactions
5. Verify the deposit event was emitted
6. Check the contract state using the get-methods

## End-to-End Test Workflow

### Test with Two Wallets

1. **Setup**:
   - Create two Telegram accounts (or use @userinfobot)
   - Connect both wallets via /start
   - Fund both wallets with testnet USDT

2. **Create Deal**:
   - User A (seller) runs /escrow
   - Seller: @user_b
   - Amount: 10 USDT
   - Description: "Test USDT escrow"

3. **Approve USDT**:
   - User B (buyer) clicks "Approve USDT"
   - Signs Approve transaction in TronLink
   - Bot checks approval status → FUNDED

4. **Release USDT**:
   - User B clicks "Release USDT"
   - Signs Release transaction in TronLink
   - USDT transferred to seller
   - State becomes RELEASED

5. **Test Refund**:
   - Create a new deal
   - Wait 48+ hours (or simulate by modifying funding time)
   - User B clicks "Request Refund"
   - Signs Refund transaction in TronLink
   - USDT refunded to buyer
   - State becomes REFUNDED

## Additional Resources

- **TronGrid Documentation**: https://developers.tron.org/docs
- **TronLink Wallet**: https://tronlink.wallet/
- **TronScan Explorer**: https://shasta.tronscan.org/
- **TronPy Docs**: https://python.tao.dev/tronpy/
- **Solidity Documentation**: https://docs.soliditylang.org/
"]