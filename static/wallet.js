document.addEventListener("DOMContentLoaded", () => {
  const controls = document.querySelector("[data-wallet-controls]");
  if (!controls) return;

  const status = controls.querySelector("[data-wallet-status]");
  const disconnectButton = controls.querySelector("[data-disconnect-wallet]");
  const state = { provider: null, type: null, address: null, network: null };

  const setStatus = (message) => {
    status.textContent = message;
  };

  const shortAddress = (address) =>
    `${address.slice(0, 6)}…${address.slice(-4)}`;

  const describeNetwork = (chainId) => {
    const networks = {
      "0x1": "Ethereum",
      "0x38": "BNB Smart Chain",
    };
    return networks[chainId.toLowerCase()] || `EVM chain ${chainId}`;
  };

  const refreshEvmAccount = async () => {
    if (state.type !== "evm" || !state.provider) return;
    const accounts = await state.provider.request({ method: "eth_accounts" });
    const chainId = await state.provider.request({ method: "eth_chainId" });
    state.address = accounts[0] || null;
    state.network = describeNetwork(chainId);
    if (state.address) {
      setStatus(`MetaMask · ${shortAddress(state.address)} · ${state.network}`);
      disconnectButton.hidden = false;
    } else {
      resetConnection("MetaMask access was removed.");
    }
  };

  const resetConnection = (message) => {
    state.provider = null;
    state.type = null;
    state.address = null;
    state.network = null;
    disconnectButton.hidden = true;
    setStatus(message);
  };

  const getMetaMaskProvider = () => {
    const providers = window.ethereum?.providers || [];
    return providers.find((provider) => provider.isMetaMask) ||
      (window.ethereum?.isMetaMask ? window.ethereum : null);
  };

  const connectMetaMask = async () => {
    const provider = getMetaMaskProvider();
    if (!provider) {
      throw new Error("MetaMask was not found. Install or enable the MetaMask extension.");
    }
    const accounts = await provider.request({ method: "eth_requestAccounts" });
    if (!Array.isArray(accounts) || !accounts[0]) {
      throw new Error("MetaMask did not return an account.");
    }
    state.provider = provider;
    state.type = "evm";
    state.address = accounts[0];
    const chainId = await provider.request({ method: "eth_chainId" });
    state.network = describeNetwork(chainId);
    provider.on?.("accountsChanged", refreshEvmAccount);
    provider.on?.("chainChanged", refreshEvmAccount);
    disconnectButton.hidden = false;
    setStatus(`MetaMask · ${shortAddress(state.address)} · ${state.network}`);
  };

  const connectTronLink = async () => {
    const tronLink = window.tronLink;
    if (!tronLink?.request || !window.tronWeb) {
      throw new Error("TronLink was not found. Install or enable the TronLink extension.");
    }
    await tronLink.request({ method: "tron_requestAccounts" });
    const address = window.tronWeb.defaultAddress?.base58;
    if (!address) {
      throw new Error("TronLink did not provide an active TRON account.");
    }
    state.provider = tronLink;
    state.type = "tron";
    state.address = address;
    state.network = "TRON (check the network in TronLink)";
    disconnectButton.hidden = false;
    setStatus(`TronLink · ${shortAddress(address)} · ${state.network}`);
  };

  controls.querySelectorAll("[data-connect-wallet]").forEach((button) => {
    button.addEventListener("click", async () => {
      button.disabled = true;
      try {
        if (button.dataset.connectWallet === "evm") {
          await connectMetaMask();
        } else {
          await connectTronLink();
        }
      } catch (error) {
        setStatus(error instanceof Error ? error.message : "Wallet connection failed.");
      } finally {
        button.disabled = false;
      }
    });
  });

  disconnectButton.addEventListener("click", () => {
    resetConnection("Disconnected in this app. To revoke wallet permissions, use the wallet extension.");
  });

  const restoreAuthorizedWallet = async () => {
    const evmProvider = getMetaMaskProvider();
    if (evmProvider) {
      const accounts = await evmProvider.request({ method: "eth_accounts" });
      if (accounts[0]) {
        state.provider = evmProvider;
        state.type = "evm";
        await refreshEvmAccount();
        evmProvider.on?.("accountsChanged", refreshEvmAccount);
        evmProvider.on?.("chainChanged", refreshEvmAccount);
        return;
      }
    }

    const tronAddress = window.tronWeb?.defaultAddress?.base58;
    if (tronAddress) {
      state.type = "tron";
      state.address = tronAddress;
      state.network = "TRON (check the network in TronLink)";
      disconnectButton.hidden = false;
      setStatus(`TronLink · ${shortAddress(tronAddress)} · ${state.network}`);
    }
  };

  restoreAuthorizedWallet().catch((error) => {
    setStatus(error instanceof Error ? error.message : "Could not read wallet connection.");
  });
});
