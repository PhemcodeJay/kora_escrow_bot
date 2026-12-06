const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const solc = require("solc");
const { Interface, keccak256, toUtf8Bytes, getAddress } = require("ethers");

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
      evmVersion: "paris",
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

test("escrow requires multisig HOLD before RELEASE or REFUND", async () => {
  const [
    { Common, Hardfork, Mainnet },
    { createLegacyTx },
    { bytesToHex, createAccount, createAddressFromPrivateKey, hexToBytes },
    { createVM, runTx },
  ] = await Promise.all([
    import("@ethereumjs/common"),
    import("@ethereumjs/tx"),
    import("@ethereumjs/util"),
    import("@ethereumjs/vm"),
  ]);
  const contracts = compileContracts();
  const common = new Common({ chain: Mainnet, hardfork: Hardfork.Prague });
  const vm = await createVM({ common });
  const keys = [1, 2, 3, 4].map((byte) => hexToBytes(`0x${byte.toString(16).padStart(2, "0").repeat(32)}`));
  const addresses = keys.map(createAddressFromPrivateKey);
  const addressHex = (address) => getAddress(bytesToHex(address.bytes));
  const nonces = new Map(addresses.map((address) => [bytesToHex(address.bytes), 0n]));
  for (const address of addresses) {
    await vm.stateManager.putAccount(
      address,
      createAccount({ balance: 10n ** 20n }),
    );
  }
  const [buyer, multisig, outsider, beneficiary] = addresses;
  const [buyerKey, multisigKey] = keys;
  const amount = 5_000_000n;
  const dealId = keccak256(toUtf8Bytes("kora-test-deal"));
  const refundDealId = keccak256(toUtf8Bytes("kora-refund-test-deal"));
  const tokenArtifact = contracts["MockUSDT.sol"].MockUSDT;
  const escrowArtifact = contracts["KoraEscrow.sol"].KoraEscrow;
  const tokenInterface = new Interface(tokenArtifact.abi);
  const escrowInterface = new Interface(escrowArtifact.abi);

  async function send(from, key, to, data) {
    const senderKey = bytesToHex(from.bytes);
    const nonce = nonces.get(senderKey);
    nonces.set(senderKey, nonce + 1n);
    return runTx(vm, {
      tx: createLegacyTx(
        {
          nonce,
          gasLimit: 15_000_000n,
          gasPrice: 1_000_000_000n,
          to,
          data: hexToBytes(data),
        },
        { common },
      ).sign(key),
    });
  }

  async function call(from, to, data) {
    return vm.evm.runCall({
      caller: from,
      to,
      data: hexToBytes(data),
      gasLimit: 15_000_000n,
      skipNonceIncrement: true,
    });
  }

  const tokenDeployment = await send(
    buyer,
    buyerKey,
    undefined,
    `0x${tokenArtifact.evm.bytecode.object}`,
  );
  assert.equal(tokenDeployment.execResult.exceptionError, undefined);
  const tokenAddress = tokenDeployment.createdAddress;
  assert.ok(tokenAddress);

  const escrowDeployment = await send(
    buyer,
    buyerKey,
    undefined,
    `0x${escrowArtifact.evm.bytecode.object}${escrowInterface.encodeDeploy([
      addressHex(tokenAddress),
      addressHex(multisig),
    ]).slice(2)}`,
  );
  assert.equal(escrowDeployment.execResult.exceptionError, undefined);
  const escrowAddress = escrowDeployment.createdAddress;
  assert.ok(escrowAddress);

  await send(
    buyer,
    buyerKey,
    tokenAddress,
    tokenInterface.encodeFunctionData("mint", [addressHex(buyer), amount]),
  );
  await send(
    buyer,
    buyerKey,
    tokenAddress,
    tokenInterface.encodeFunctionData("approve", [
      addressHex(escrowAddress),
      amount,
    ]),
  );
  await send(
    buyer,
    buyerKey,
    escrowAddress,
    escrowInterface.encodeFunctionData("createEscrow", [
      dealId,
      addressHex(beneficiary),
      amount,
    ]),
  );

  async function balanceOf(account) {
    const result = await call(
      buyer,
      tokenAddress,
      tokenInterface.encodeFunctionData("balanceOf", [addressHex(account)]),
    );
    assert.equal(result.execResult.exceptionError, undefined);
    return tokenInterface.decodeFunctionResult(
      "balanceOf",
      bytesToHex(result.execResult.returnValue),
    )[0];
  }

  async function escrowStatus(from) {
    const result = await call(
      from,
      escrowAddress,
      escrowInterface.encodeFunctionData("getEscrow", [dealId]),
    );
    assert.equal(result.execResult.exceptionError, undefined);
    return escrowInterface.decodeFunctionResult(
      "getEscrow",
      bytesToHex(result.execResult.returnValue),
    )[0].status;
  }

  async function expectRevert(from, data) {
    const result = await call(from, escrowAddress, data);
    assert.ok(result.execResult.exceptionError);
  }

  assert.equal(await balanceOf(escrowAddress), amount);
  await expectRevert(
    outsider,
    escrowInterface.encodeFunctionData("hold", [dealId]),
  );
  await expectRevert(
    multisig,
    escrowInterface.encodeFunctionData("release", [dealId]),
  );

  await send(
    multisig,
    multisigKey,
    escrowAddress,
    escrowInterface.encodeFunctionData("hold", [dealId]),
  );
  assert.equal(await escrowStatus(buyer), 2n);
  await expectRevert(
    outsider,
    escrowInterface.encodeFunctionData("release", [dealId]),
  );
  await send(
    multisig,
    multisigKey,
    escrowAddress,
    escrowInterface.encodeFunctionData("release", [dealId]),
  );

  assert.equal(await balanceOf(beneficiary), amount);
  assert.equal(await balanceOf(escrowAddress), 0n);
  assert.equal(await escrowStatus(buyer), 3n);
  await expectRevert(
    multisig,
    escrowInterface.encodeFunctionData("release", [dealId]),
  );

  await send(
    buyer,
    buyerKey,
    tokenAddress,
    tokenInterface.encodeFunctionData("mint", [addressHex(buyer), amount]),
  );
  await send(
    buyer,
    buyerKey,
    tokenAddress,
    tokenInterface.encodeFunctionData("approve", [
      addressHex(escrowAddress),
      amount,
    ]),
  );
  await send(
    buyer,
    buyerKey,
    escrowAddress,
    escrowInterface.encodeFunctionData("createEscrow", [
      refundDealId,
      addressHex(beneficiary),
      amount,
    ]),
  );
  await expectRevert(
    multisig,
    escrowInterface.encodeFunctionData("refund", [refundDealId]),
  );
  await send(
    multisig,
    multisigKey,
    escrowAddress,
    escrowInterface.encodeFunctionData("hold", [refundDealId]),
  );
  await send(
    multisig,
    multisigKey,
    escrowAddress,
    escrowInterface.encodeFunctionData("refund", [refundDealId]),
  );

  assert.equal(await balanceOf(buyer), amount);
  assert.equal(await balanceOf(escrowAddress), 0n);
  const refunded = await call(
    buyer,
    escrowAddress,
    escrowInterface.encodeFunctionData("getEscrow", [refundDealId]),
  );
  assert.equal(refunded.execResult.exceptionError, undefined);
  assert.equal(
    escrowInterface.decodeFunctionResult(
      "getEscrow",
      bytesToHex(refunded.execResult.returnValue),
    )[0].status,
    4n,
  );
  await expectRevert(
    multisig,
    escrowInterface.encodeFunctionData("refund", [refundDealId]),
  );
});
