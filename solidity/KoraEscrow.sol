// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

interface IERC20Kora {
    function balanceOf(address account) external view returns (uint256);
    function transfer(address recipient, uint256 amount) external returns (bool);
    function transferFrom(address sender, address recipient, uint256 amount) external returns (bool);
}

contract KoraEscrow {
    enum Status {
        NONE,
        FUNDED,
        HELD,
        RELEASED,
        REFUNDED
    }

    struct Escrow {
        address buyer;
        address beneficiary;
        uint128 amount;
        uint64 fundedAt;
        Status status;
    }

    IERC20Kora public immutable token;
    address public immutable arbitratorMultisig;
    mapping(bytes32 => Escrow) private escrows;
    uint256 private entered = 1;

    event EscrowFunded(
        bytes32 indexed dealId,
        address indexed buyer,
        address indexed beneficiary,
        uint256 amount
    );
    event EscrowHeld(bytes32 indexed dealId, address indexed arbitrator);
    event EscrowReleased(
        bytes32 indexed dealId,
        address indexed beneficiary,
        uint256 amount
    );
    event EscrowRefunded(
        bytes32 indexed dealId,
        address indexed buyer,
        uint256 amount
    );

    error Unauthorized();
    error InvalidEscrow();
    error InvalidState();
    error TokenTransferFailed();
    error ReentrantCall();

    constructor(address tokenAddress, address multisigAddress) {
        if (tokenAddress == address(0) || multisigAddress == address(0)) {
            revert InvalidEscrow();
        }
        token = IERC20Kora(tokenAddress);
        arbitratorMultisig = multisigAddress;
    }

    modifier onlyMultisig() {
        if (msg.sender != arbitratorMultisig) revert Unauthorized();
        _;
    }

    modifier nonReentrant() {
        if (entered != 1) revert ReentrantCall();
        entered = 2;
        _;
        entered = 1;
    }

    function createEscrow(
        bytes32 dealId,
        address beneficiary,
        uint128 amount
    ) external nonReentrant {
        if (
            dealId == bytes32(0) ||
            beneficiary == address(0) ||
            amount == 0 ||
            escrows[dealId].status != Status.NONE
        ) revert InvalidEscrow();

        uint256 balanceBefore = token.balanceOf(address(this));
        _safeTransferFrom(msg.sender, address(this), amount);
        if (token.balanceOf(address(this)) - balanceBefore != amount) {
            revert TokenTransferFailed();
        }

        escrows[dealId] = Escrow({
            buyer: msg.sender,
            beneficiary: beneficiary,
            amount: amount,
            fundedAt: uint64(block.timestamp),
            status: Status.FUNDED
        });
        emit EscrowFunded(dealId, msg.sender, beneficiary, amount);
    }

    function hold(bytes32 dealId) external onlyMultisig {
        Escrow storage escrow = escrows[dealId];
        if (escrow.status != Status.FUNDED) revert InvalidState();
        escrow.status = Status.HELD;
        emit EscrowHeld(dealId, msg.sender);
    }

    function release(bytes32 dealId) external onlyMultisig nonReentrant {
        Escrow storage escrow = escrows[dealId];
        if (escrow.status != Status.HELD) revert InvalidState();
        escrow.status = Status.RELEASED;
        _safeTransfer(escrow.beneficiary, escrow.amount);
        emit EscrowReleased(dealId, escrow.beneficiary, escrow.amount);
    }

    function refund(bytes32 dealId) external onlyMultisig nonReentrant {
        Escrow storage escrow = escrows[dealId];
        if (escrow.status != Status.HELD) revert InvalidState();
        escrow.status = Status.REFUNDED;
        _safeTransfer(escrow.buyer, escrow.amount);
        emit EscrowRefunded(dealId, escrow.buyer, escrow.amount);
    }

    function getEscrow(bytes32 dealId) external view returns (Escrow memory) {
        return escrows[dealId];
    }

    function _safeTransfer(address recipient, uint256 amount) private {
        (bool success, bytes memory result) = address(token).call(
            abi.encodeWithSelector(IERC20Kora.transfer.selector, recipient, amount)
        );
        if (!success || (result.length != 0 && !abi.decode(result, (bool)))) {
            revert TokenTransferFailed();
        }
    }

    function _safeTransferFrom(address sender, address recipient, uint256 amount) private {
        (bool success, bytes memory result) = address(token).call(
            abi.encodeWithSelector(
                IERC20Kora.transferFrom.selector,
                sender,
                recipient,
                amount
            )
        );
        if (!success || (result.length != 0 && !abi.decode(result, (bool)))) {
            revert TokenTransferFailed();
        }
    }
}
