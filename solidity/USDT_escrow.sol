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

pragma solidity ^0.8.0;// USDT TRC-20 Interface (minimal)
interface IUSDT {
    function transfer(address recipient, uint256 amount) external returns (bool);
    function balanceOf(address account) external view returns (uint256);
    function allowance(address owner, address spender) external view returns (uint256);
    function approve(address spender, uint256 amount) external returns (bool);
    event Transfer(address indexed from, address indexed to, uint256 value);
    event Approval(address indexed owner, address indexed spender, uint256 value);
}

//
function getState() external view returns (EscrowState) {
    return state;
}

function getAmount() external view returns (uint256) {
    return amount;
}

function getBuyer() external view returns (address) {
    return buyer;
}

function getSeller() external view returns (address) {
    return seller;
}

function getDepositTime() external view returns (uint256) {
    return depositTime;
}

function getDeadline() external view returns (uint256) {
    return deadline;
}

function isTimeoutPassed() external view returns (bool) {
    return block.timestamp > deadline;
}

function isFinal() external view returns (bool) {
    return released || refunded;
}
// GETTERS (view functions for bot monitoring)