// Eingaben in zwei Sprachen: Hinweis, was noch auf die Übersetzung wartet, und woher die Übersetzungen kommen.
// Der Server liefert { waiting, log }, siehe bilingual_texts.py. Diese Datei ist in mehreren Anwendungen gleich.
const esc = (text) => String(text ?? "").replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
const other = { de: "en", en: "de" };
const time = (iso) => new Date(iso).toLocaleString(Lang.locale, { dateStyle: "medium", timeStyle: "short" });
const short = (text) => (text.length > 60 ? `${text.slice(0, 60).trimEnd()}…` : text);

const entryHtml = (e) => `<details><summary><span translate="no">${e.source.toUpperCase()} → ${other[e.source].toUpperCase()} · ${esc(time(e.at))}</span> <q translate="no">${esc(short(e[e.source]))}</q></summary>
  <p class="tr-origin">Modell <span translate="no">${esc(e.model)}</span> <span>Version der Anweisung</span> <span translate="no">${esc(e.prompt_version)}</span>${e.user ? ` <span>Eingegeben von</span> <span translate="no">${esc(e.user)}</span>` : ""}</p>
  <div class="tr-pair"><p translate="no" lang="${e.source}">${esc(e[e.source])}</p><p translate="no" lang="${other[e.source]}">${esc(e[other[e.source]])}</p></div></details>`;

/** Zeichnet den Bereich „Übersetzungen“ in das Element. `load` holt die Angaben vom Server. */
export async function showTranslations(element, load) {
  const run = element.trRun = (element.trRun || 0) + 1;
  const data = await load().catch(() => null);
  if (run !== element.trRun) return;
  element.hidden = !data || (!data.waiting && !data.log.length);
  if (element.hidden) { element.innerHTML = ""; return; }
  const open = element.querySelector("details.tr-log")?.open;
  const waiting = data.waiting === 1 ? "Übersetzung ausstehend: 1 Text" : `Übersetzung ausstehend: ${data.waiting} Texte`;
  element.classList.add("translations");
  element.innerHTML = `${data.waiting ? `<p class="tr-waiting">${waiting}</p>` : ""}
    ${data.log.length ? `<details class="tr-log"${open ? " open" : ""}><summary>Übersetzungen</summary>${data.log.map(entryHtml).join("")}</details>` : ""}`;
}
