// Release Notes: Info-Symbol neben der Versionsnummer, Text aus app/RELEASE_NOTES.md, auf Englisch aus app/RELEASE_NOTES.en.md
import { $, esc } from "./dom.js";
import { api } from "./api.js";

/** Einfaches Markdown: "## Abschnitt", "### Unterabschnitt", "- " als Stichpunkt, sonst Absatz. */
function render(markdown) {
  const text = markdown.replace(/<!--[\s\S]*?-->/g, "");
  let html = "", list = false;
  for (const raw of text.split("\n")) {
    const line = raw.trim();
    const item = line.match(/^[-*]\s+(.*)/);
    if (!item && list) { html += "</ul>"; list = false; }
    if (!line || line.startsWith("# ")) continue;
    if (line.startsWith("## ")) html += `<h3>${esc(line.slice(3))}</h3>`;
    else if (line.startsWith("### ")) html += `<h4>${esc(line.slice(4))}</h4>`;
    else if (item) { if (!list) { html += "<ul>"; list = true; } html += `<li>${esc(item[1])}</li>`; }
    else html += `<p>${esc(line)}</p>`;
  }
  return html + (list ? "</ul>" : "");
}

async function open() {
  const body = $("notes-body");
  try {
    const { markdown } = await api.releaseNotes(Lang.current);
    body.innerHTML = render(markdown) || "<p>Noch keine Release Notes.</p>";
  } catch (err) {
    body.textContent = err.message;
  }
  $("notes").showModal();
}

export function initNotes() {
  $("notes-open").addEventListener("click", open);
  $("notes-close").addEventListener("click", () => $("notes").close());
  $("notes").addEventListener("click", (e) => { if (e.target === $("notes")) $("notes").close(); });  // Klick daneben
}
