const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const ganache = require("ganache");
const solc = require("solc");
const { BrowserProvider, ContractFactory, keccak256, toUtf8Bytes } = require("ethers");

const escrowSource = fs.readFileSync(
  path.join(__dirname, "..", "KoraEscrow.sol"),
  "utf8",
);
const mockTokenSource = `// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;
contract MockUSDT {
    mapping(address => uint256) public balanceOf;
    mapping(address => mapping(address => uint256)) public allowance;
    function mint(address to, uint256 amount) external { balanceOf[to] += amount; }
    function approve(address spender, uint256 amount) external returns (bool) {
        allowance[msg.sender][spender] = amount;
        return true;
    }
    function transfer(address to, uint256 amount) external returns (bool) {
        require(balanceOf[msg.sender] >= amount, "balance");
        balanceOf[msg.sender] -= amount;
        balanceOf[to] += amount;
        return true;
    }
    function transferFrom(address from, address to, uint256 amount) external returns (bool) {
        require(allowance[from][msg.sender] >= amount, "allowance");
        require(balanceOf[from] >= amount, "balance");
        allowance[from][msg.sender] -= amount;
        balanceOf[from] -= amount;
        balanceOf[to] += amount;
        return true;
    }
}`;

function compileContracts() {
  const input = {
    language: "Solidity",
    sources: {
      "KoraEscrow.sol": { content: escrowSource },
      "MockUSDT.sol": { content: mockTokenSource },
    },
    settings: {
      outputSelection: {
        "*": { "*": ["abi", "evm.bytecode.object"] },
      },
    },
  };
  const output = JSON.parse(solc.compile(JSON.stringify(input)));
  const errors = (output.errors || []).filter((entry) => entry.severity === "error");
  assert.deepEqual(errors, [], errors.map((entry) => entry.formattedMessage).join("\n"));
  return output.contracts;
}

test("escrow requires multisig HOLD then RELEASEs only to the fixed beneficiary", async () => {
  const contracts = compileContracts();
  const chain = ganache.provider({ logging: { quiet: true } });
  const provider = new BrowserProvider(chain);
  try {
    const buyer = await provider.getSigner(0);
    const multisig = await provider.getSigner(1);
    const outsider = await provider.getSigner(2);
    const beneficiary = await provider.getSigner(3);

    const tokenArtifact = contracts["MockUSDT.sol"].MockUSDT;
    const token = await new ContractFactory(
      tokenArtifact.abi,
      tokenArtifact.evm.bytecode.object,
      buyer,
    ).deploy();
    await token.waitForDeployment();

    const escrowArtifact = contracts["KoraEscrow.sol"].KoraEscrow;
    const escrow = await new ContractFactory(
      escrowArtifact.abi,
      escrowArtifact.evm.bytecode.object,
      buyer,
    ).deploy(await token.getAddress(), await multisig.getAddress());
    await escrow.waitForDeployment();

    const amount = 5_000_000n;
    const dealId = keccak256(toUtf8Bytes("kora-test-deal"));
    await (await token.mint(await buyer.getAddress(), amount)).wait();
    await (await token.approve(await escrow.getAddress(), amount)).wait();
    await (
      await escrow.createEscrow(dealId, await beneficiary.getAddress(), amount)
    ).wait();

    assert.equal(await token.balanceOf(await escrow.getAddress()), amount);
    await assert.rejects(escrow.connect(outsider).hold(dealId));
    await assert.rejects(escrow.connect(multisig).release(dealId));

    await (await escrow.connect(multisig).hold(dealId)).wait();
    assert.equal((await escrow.getEscrow(dealId)).status, 2n);
    await assert.rejects(escrow.connect(outsider).release(dealId));
    await (await escrow.connect(multisig).release(dealId)).wait();

    assert.equal(await token.balanceOf(await beneficiary.getAddress()), amount);
    assert.equal(await token.balanceOf(await escrow.getAddress()), 0n);
    assert.equal((await escrow.getEscrow(dealId)).status, 3n);
    await assert.rejects(escrow.connect(multisig).release(dealId));
  } finally {
    await chain.disconnect();
  }
});
