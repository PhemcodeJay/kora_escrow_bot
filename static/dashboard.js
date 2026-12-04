document.addEventListener("DOMContentLoaded", () => {
  const copyButton = document.querySelector("[data-copy-invite]");
  const inviteInput = document.querySelector("#invite-link");
  if (copyButton && inviteInput) {
    copyButton.addEventListener("click", async () => {
      try {
        await navigator.clipboard.writeText(inviteInput.value);
        copyButton.textContent = "Copied";
      } catch {
        inviteInput.select();
        document.execCommand("copy");
      }
    });
  }

  const list = document.querySelector("[data-milestones]");
  const addButton = document.querySelector("[data-add-milestone]");

  if (!list || !addButton) return;

  const updateRemoveButtons = () => {
    const buttons = list.querySelectorAll("[data-remove-milestone]");
    buttons.forEach((button) => {
      button.disabled = buttons.length === 1;
    });
  };

  addButton.addEventListener("click", () => {
    const row = list.querySelector(".milestone-row").cloneNode(true);
    row.querySelectorAll("input").forEach((input) => {
      input.value = "";
    });
    list.appendChild(row);
    updateRemoveButtons();
  });

  list.addEventListener("click", (event) => {
    const button = event.target.closest("[data-remove-milestone]");
    if (button && list.querySelectorAll(".milestone-row").length > 1) {
      button.closest(".milestone-row").remove();
      updateRemoveButtons();
    }
  });

  updateRemoveButtons();
});
