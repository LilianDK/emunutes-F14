// Hell/Dunkel, im Browser gemerkt
import { $, settings } from "./dom.js";

function applyTheme(theme) {
  document.documentElement.dataset.theme = theme;
  $("theme-toggle").textContent = theme === "dark" ? "☀ Hell" : "☾ Dunkel";
}

export function initTheme() {
  applyTheme(document.documentElement.dataset.theme || "light");
  $("theme-toggle").addEventListener("click", () => {
    const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
    settings.set("theme", next);
    applyTheme(next);
  });
}
