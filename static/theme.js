// Light and dark mode. Loaded as a plain script in <head> so the right colors are set
// before the page is drawn (no white flash in dark mode). Until the visitor picks a mode
// with the switch, the page follows the device setting.
(() => {
  const KEY = "theme";
  const root = document.documentElement;
  const system = window.matchMedia("(prefers-color-scheme: dark)");

  function saved() {
    try { return localStorage.getItem(KEY); } catch { return null; }
  }

  function current() {
    const choice = saved();
    if (choice === "light" || choice === "dark") return choice;
    return system.matches ? "dark" : "light";
  }

  function apply(theme) {
    root.dataset.theme = theme;
    const button = document.querySelector(".theme-toggle");
    if (button) {
      const next = theme === "dark" ? "light" : "dark";
      button.setAttribute("aria-label", `Switch to ${next} mode`);
      button.title = `Switch to ${next} mode`;
    }
  }

  apply(current());
  system.addEventListener("change", () => { if (!saved()) apply(current()); });

  const SUN = '<svg class="sun" viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/></svg>';
  const MOON = '<svg class="moon" viewBox="0 0 24 24" aria-hidden="true"><path d="M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5z"/></svg>';

  document.addEventListener("DOMContentLoaded", () => {
    const bar = document.querySelector(".masthead .bar");
    if (!bar) return;
    const button = document.createElement("button");
    button.type = "button";
    button.className = "theme-toggle";
    button.innerHTML = SUN + MOON; // fixed icons written here, no user text
    button.addEventListener("click", () => {
      const next = root.dataset.theme === "dark" ? "light" : "dark";
      try { localStorage.setItem(KEY, next); } catch { /* private mode: still switch for this page */ }
      root.classList.add("theme-switching");
      apply(next);
      document.dispatchEvent(new CustomEvent("themechange", { detail: next }));
      setTimeout(() => root.classList.remove("theme-switching"), 300);
    });
    bar.append(button);
    apply(root.dataset.theme);
  });
})();
