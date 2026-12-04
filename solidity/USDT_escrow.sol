// -----------------------------------------------------------------------------
// NOT DEPLOYABLE — UNVERIFIED LEGACY DRAFT
// This source is syntactically incomplete and has not been audited.
// Blockchain operations are disabled in the current Kora Telegram bot.
// Do not compile, deploy, fund, or use this contract for real assets.
// -----------------------------------------------------------------------------
// SPDX-License-Identifier: MIT
// TRC-20 USDT Escrow Contract for Tron Blockchain

// The contract escrows USDT TRC-20 tokens and releases them based on conditions:
// - Buyer confirms receipt -> contract releases funds to seller
// - 48-hour timeout -> buyer can trigger refund

// The contract interacts with the existing USDT TRC-20 at:
// TAUcf5194etRMLMumVJboVXky4jf9Kw4sA (Tron mainnet)

// The bot (using tronpy) handles:
// - Building Approve transactions (buyer approves contract to spend USDT)
// - Building Transfer transactions (buyer funds contract, contract releases/refunds)
// - Monitoring contract events and state

// Bot never holds private keys or funds - all transactions signed by user wallets.

pragma solidity ^0.8.20;

// ---------- ReentrancyGuard library ----------
library ReentrancyGuard {
    uint256 private constant NOT_ENTERED = 0;
    uint256 private constant ENTERED = 1;
    uint256 private _status;

    constructor() { _status = NOT_ENTERED; }

    modifier nonReentrant() {
        require(_status != ENTERED, "ReentrancyGuard: reentrant call");
        _status = ENTERED;
        _;
        _status = NOT_ENTERED;
    }
}

// ---------- USDT Interface (minimal) ----------
interface IUSDT {
    function transfer(address recipient, uint256 amount) external returns (bool);
    function balanceOf(address account) external view returns (uint256);
    function allowance(address owner, address spender) external view returns (uint256);
    function approve(address spender, uint256 amount) external returns (bool);
    event Transfer(address indexed from, address indexed to, uint256 value);
    event Approval(address indexed owner, address indexed spender, uint256 value);
}

// ---------- Escrow State Enum ----------
enum EscrowState {
    CREATED, FUNDED, CONFIRMED, RELEASED, REFUNDED,
    DISPUTED, CANCELLED, EXPIRED
}

// ---------- Events ----------
event EscrowCreated(
    bytes32 indexed dealId,
    address indexed seller,
    address indexed buyer,
    uint256 amount,
    string description,
    uint256 creationTime,
    string network
);
event FundsDeposited(
    bytes32 indexed dealId,
    address indexed depositor,
    address indexed buyer,
    address indexed seller,
    uint256 amount,
    uint256 blockNumber
);
event EscrowReleased(
    bytes32 indexed dealId,
    address indexed from,
    address indexed to,
    uint256 amount,
    uint256 blockNumber
);
event EscrowRefunded(
    bytes32 indexed dealId,
    address indexed to,
    address indexed initiator,
    uint256 amount,
    uint256 blockNumber,
    string reason
);
event DisputeRaised(
    bytes32 indexed dealId,
    address indexed caller,
    string reason,
    uint256 blockNumber
);
event DisputeResolved(
    bytes32 indexed dealId,
    address indexed resolver,
    bool favorBuyer,
    string resolution,
    uint256 blockNumber
);
event EscrowCancelled(
    bytes32 indexed dealId,
    address indexed by,
    string reason,
    uint256 blockNumber
);
}

// ---------- Main USDEscrow Contract ----------
contract USDEscrow {
    using ReentrancyGuard for ReentrancyGuard;

    // Configuration (immutable, set at deployment)
    address private immutable USDT_CONTRACT;
    string private immutable NETWORK_NAME;
    uint8 private immutable DECIMALS;

    // Escrow records
    struct Escrow {
        bytes32 dealId;
        address seller;
        address buyer;
        uint256 amount;
        uint256 creationTime;
        uint256 deadline;
        EscrowState state;
        string description;
        address arbitrationSR;
    }

    mapping(bytes32 => Escrow) private escrows;
    bytes32 private lastDealId;

    // Constructor
    constructor(address _usdtContract, string memory _networkName, uint8 _decimals) {
        USDT_CONTRACT = _usdtContract;
        NETWORK_NAME = _networkName;
        DECIMALS = _decimals;
    }

    // --- Views ---
    function getState(bytes32 _dealId) external view nonReentrant returns (EscrowState) {
        require(escrows[_dealId].dealId == _dealId, "Escrow not found");
        return escrows[_dealId].state;
    }

    function getAmount(bytes32 _dealId) external view nonReentrant returns (uint256) {
        require(escrows[_dealId].dealId == _dealId, "Escrow not found");
        return escrows[_dealId].amount;
    }

    function getBuyer(bytes32 _dealId) external view nonReentrant returns (address) {
        require(escrows[_dealId].dealId == _dealId, "Escrow not found");
        return escrows[_dealId].buyer;
    }

    function getSeller(bytes32 _dealId) external view nonReentrant returns (address) {
        require(escrows[_dealId].dealId == _dealId, "Escrow not found");
        return escrows[_dealId].seller;
    }

    function stateToString(bytes32 _dealId) external view nonReentrant returns (string memory) {
        require(escrows[_dealId].dealId == _dealId, "Escrow not found");
        switch (escrows[_dealId].state) {
            case EscrowState.CREATED:    return "CREATED";
            case EscrowState.FUNDED:     return "FUNDED";
            case EscrowState.CONFIRMED:  return "CONFIRMED";
            case EscrowState.RELEASED:   return "RELEASED";
            case EscrowState.REFUNDED:   return "REFUNDED";
            case EscrowState.DISPUTED:   return "DISPUTED";
            case EscrowState.CANCELLED:  return "CANCELLED";
            case EscrowState.EXPIRED:    return "EXPIRED";
            default: return "UNKNOWN";
        }
    }

    // 2. DEPOSIT
    function deposit(bytes32 _dealId) external nonReentrant {
        Escrow storage e = escrows[_dealId];
        require(e.dealId == _dealId, "Escrow not found");
        require(e.state == EscrowState.CREATED, "Escrow not in CREATED state");
        require(msg.sender == e.buyer, "Only buyer can deposit");

        e.state = EscrowState.FUNDED;

        emit FundsDeposited(_dealId, msg.sender, e.buyer, e.seller, e.amount, block.number);
    }

    // 3. RELEASE
    function release(bytes32 _dealId) external nonReentrant {
        Escrow storage e = escrows[_dealId];
        require(e.dealId == _dealId, "Escrow not found");
        require(e.state != EscrowState.CREATED, "Escrow not funded");
        require(e.state != EscrowState.DISPUTED, "Cannot release while in dispute");
        require(e.state != EscrowState.RELEASED, "Already released");
        require(msg.sender == e.seller || msg.sender == e.buyer, "Not authorized");

        e.state = EscrowState.RELEASED;

        emit EscrowReleased(_dealId, msg.sender, e.seller, e.amount, block.number);
    }

    // 4. TRIGGER REFUND
    function triggerRefund(bytes32 _dealId) external nonReentrant {
        Escrow storage e = escrows[_dealId];
        require(e.dealId == _dealId, "Escrow not found");
        require(e.state == EscrowState.FUNDED, "Escrow not funded");
        require(block.timestamp > e.deadline, "Refund deadline not yet passed");
        require(msg.sender == e.buyer, "Only buyer can trigger refund");

        e.state = EscrowState.REFUNDED;

        emit EscrowRefunded(_dealId, e.buyer, msg.sender, e.amount, block.number, "48-hour timeout refund");
    }

    // 5. RAISE DISPUTE
    function raiseDispute(bytes32 _dealId, string memory _reason) external nonReentrant {
        Escrow storage e = escrows[_dealId];
        require(e.dealId == _dealId, "Escrow not found");
        require(e.state != EscrowState.DISPUTED, "Dispute already active");
        require(msg.sender == e.seller || msg.sender == e.buyer, "Not authorized");
        require(_reason.length > 0, "Reason required");

        e.state = EscrowState.DISPUTED;

        emit DisputeRaised(_dealId, msg.sender, _reason, block.number);
    }

    // 6. RESOLVE DISPUTE
    function resolveDispute(bytes32 _dealId, address _resolver, bool _favorBuyer, string memory _resolution) external nonReentrant {
        Escrow storage e = escrows[_dealId];
        require(e.dealId == _dealId, "Escrow not found");
        require(e.state == EscrowState.DISPUTED, "Not in dispute state");
        require(msg.sender == _resolver, "Only resolver can resolve");

        if (_favorBuyer) {
            e.state = EscrowState.REFUNDED;
            emit EscrowRefunded(_dealId, e.buyer, _resolver, e.amount, block.number, "Dispute resolved in favor of buyer");
        } else {
            e.state = EscrowState.RELEASED;
            emit EscrowReleased(_dealId, msg.sender, e.seller, e.amount, block.number);
        }

        emit DisputeResolved(_dealId, _resolver, _favorBuyer, _resolution, block.number);
    }

    // 7. CANCEL
    function cancel(bytes32 _dealId) external nonReentrant {
        Escrow storage e = escrows[_dealId];
        require(e.dealId == _dealId, "Escrow not found");
        require(e.state == EscrowState.CREATED || e.state == EscrowState.FUNDED, "Cannot cancel from current state");

        e.state = EscrowState.CANCELLED;

        emit EscrowCancelled(_dealId, msg.sender, "Deal cancelled", block.number);
    }

    // Utility functions
    function exists(bytes32 _dealId) external view nonReentrant returns (bool) {
        return escrows[_dealId].dealId == _dealId;
    }

    function seller(bytes32 _dealId) external view nonReentrant returns (address) {
        return escrows[_dealId].seller;
    }

    function buyer(bytes32 _dealId) external view nonReentrant returns (address) {
        return escrows[_dealId].buyer;
    }

    function amountRaw(bytes32 _dealId) external view nonReentrant returns (uint256) {
        return escrows[_dealId].amount;
    }
}