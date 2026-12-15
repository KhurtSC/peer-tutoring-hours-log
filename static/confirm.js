// A styled "Are you sure?" box for delete buttons, instead of the browser's confirm().
// Put data-confirm="Delete this user?" (and optionally data-detail="...") on a <form>.
// It uses the built-in <dialog> element, so focus stays inside it, Esc cancels, and
// focus returns to the button that opened it. Without JavaScript the form just submits.
(() => {
  let dialog;
  let resolveAnswer = () => {};

  const TRASH = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 7h16M10 11v6M14 11v6M5.5 7l1 12a2 2 0 0 0 2 1.8h7a2 2 0 0 0 2-1.8l1-12M9 7V4.8A.8.8 0 0 1 9.8 4h4.4a.8.8 0 0 1 .8.8V7"/></svg>';

  function build() {
    dialog = document.createElement("dialog");
    dialog.className = "confirm";
    dialog.setAttribute("aria-labelledby", "confirm-title");
    dialog.setAttribute("aria-describedby", "confirm-text");
    // Fixed markup only; every piece of text is set with textContent below.
    dialog.innerHTML = `
      <form method="dialog">
        <span class="confirm-icon">${TRASH}</span>
        <h2 id="confirm-title"></h2>
        <div id="confirm-text">
          <p class="confirm-message">This cannot be undone.</p>
          <p class="confirm-detail"></p>
        </div>
        <div class="confirm-actions">
          <button value="cancel" class="secondary confirm-cancel">Cancel</button>
          <button value="ok" class="confirm-ok">Delete</button>
        </div>
      </form>`;
    dialog.addEventListener("close", () => {
      resolveAnswer(dialog.returnValue === "ok");
      dialog.returnValue = "";
    });
    // A click on the dark backdrop (outside the box) cancels.
    dialog.addEventListener("click", (event) => {
      if (event.target === dialog) dialog.close("cancel");
    });
    document.body.append(dialog);
  }

  function confirmDialog(title, detail) {
    if (!dialog) build();
    dialog.querySelector("#confirm-title").textContent = title;
    const detailText = dialog.querySelector(".confirm-detail");
    detailText.textContent = detail || "";
    detailText.hidden = !detail;
    return new Promise((resolve) => {
      resolveAnswer = resolve;
      dialog.showModal();
      dialog.querySelector(".confirm-cancel").focus(); // the safe choice is selected first
    });
  }

  document.addEventListener("submit", async (event) => {
    const form = event.target;
    if (!form.dataset || !form.dataset.confirm || form.dataset.confirmed) return;
    event.preventDefault();
    if (await confirmDialog(form.dataset.confirm, form.dataset.detail)) {
      form.dataset.confirmed = "1";
      form.submit(); // submit() does not fire the submit event again
    }
  });
})();
