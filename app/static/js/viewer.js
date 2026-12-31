// Rechts: Protokoll, daneben Rohfassung mit beiden Iterationen der Kodierung; Sprung zur Textstelle, Export
import { $, download, errorHtml, esc, timecode } from "./dom.js";
import { api } from "./api.js";
import { isRunning, state } from "./state.js";
import { codingTag, duty } from "./categories.js";
import { profileOptions } from "./profiles.js";
import { isRecording } from "./recorder.js";
import { TRASH, confirmHtml, remove, title } from "./remove.js";
import { changed, retry } from "./upload.js";

let meeting = null;      // vollständige Besprechung in der Ansicht
let tab = "minutes";
let iteration = 2;       // gezeigte Iteration der Kodierung
let playerFile = null;
let asking = false;      // Rückfrage zum Löschen ist offen

const time = (s) => (s === null || s === undefined ? "" : ` <button class="time" type="button" data-time="${s}" title="Zur Textstelle">${timecode(s)}</button>`);
const list = (items, html) => `<ul>${items.map((i) => `<li>${html(i)}</li>`).join("")}</ul>`;
const section = (title, items, html) => (items.length ? `<h2>${title}</h2>${html(items)}` : "");

function minutesHtml(m) {
  const p = m.minutes;
  if (!p) return "";
  const open = '<span class="null">offen</span>';
  const tasks = (items) => `<div class="table-wrap"><table><thead><tr><th>Was</th><th>Wer</th><th>Bis wann</th></tr></thead><tbody>${items.map((t) =>
    `<tr><td>${esc(t.text)}${time(t.zeit)}</td><td>${esc(t.verantwortlich) || open}</td><td>${esc(t.frist) || open}</td></tr>`).join("")}</tbody></table></div>`;
  const plain = (items) => list(items, (i) => esc(i.text) + time(i.zeit));
  const last = m.iterations.at(-1);
  return `<h2>Zusammenfassung</h2><p translate="no">${esc(p.zusammenfassung)}</p>`
    + p.listen.map((l) => section(esc(l.titel), l.eintraege, l.form === "aufgaben" ? tasks : plain)).join("")
    + section("Themen", p.themen, (items) => items.map((t) => `<h3 translate="no">${esc(t.titel)}</h3>${plain(t.punkte)}`).join(""))
    + `<p class="facts">Whisper: ${esc(m.whisper_model)} · LLM: ${esc(last.llm_model)} · Kodierprofil: ${esc(last.profile.name)}. Bitte vor der Weitergabe prüfen.</p>`;
}

function codingHtml(it, k) {
  const details = [k.zitat && `<q>${esc(k.zitat)}</q>${k.belegt ? "" : " (nicht wörtlich in der Rohfassung)"}`,
    k.generalisierung && `Kernaussage: ${esc(k.generalisierung)}`].filter(Boolean).join("<br>");
  return `<details class="coding"><summary>${codingTag(it, k.kategorie)} ${esc(k.paraphrase)}${duty(k) ? ` <span class="sub">${duty(k)}</span>` : ""}</summary><p>${details}</p></details>`;
}

/** Je Thema (1. Iteration) oder je Kategorie (2.) eine Zusammenfassung, immer zur gezeigten Iteration. */
function summariesHtml(it) {
  const summaries = it?.themes ? it.themes.map((t) => ({ kategorie: t.key, text: t.text })) : it?.summaries;
  if (!summaries?.length) return "";
  return `<section class="summaries"><h3 class="label">${it.themes ? "Themen im Gespräch" : "Je Kategorie zusammengefasst"}</h3>${summaries.map((s) =>
    `<div>${codingTag(it, s.kategorie)}<p translate="no">${esc(s.text)}</p></div>`).join("")}</section>`;
}

/** Rohfassung links, die Kodierung derselben Stelle rechts daneben. */
function sourceHtml(m) {
  if (!m.transcript.length) return "";
  const it = m.iterations.find((i) => i.number === iteration) || m.iterations[0];
  const codings = it?.codings || [];
  const starts = new Set(m.transcript.map((p) => Math.floor(p.start)));
  const without = codings.filter((k) => !starts.has(k.zeit));
  const seen = new Set();   // Whisper-Server ohne Zeitmarken können mehrere Absätze mit demselben Beginn liefern
  const rows = m.transcript.map((p) => {
    const start = Math.floor(p.start);
    const own = seen.has(start) ? [] : codings.filter((k) => k.zeit === start);
    seen.add(start);
    return `<div class="row" data-start="${start}"><div><button class="time" type="button" data-play="${p.start}">${timecode(p.start)}</button> <span translate="no">${esc(p.text)}</span>
      ${p.quality === "schwach" ? '<span class="sub">schwach erkannt</span>' : ""}</div><div>${own.map((k) => codingHtml(it, k)).join("")}</div></div>`;
  }).join("");
  const toggle = m.iterations.map((i) => `<button type="button" data-iteration="${i.number}" aria-pressed="${i === it}">${i.number}. Iteration (${i.codings.length})</button>`).join("");
  return `<div class="source-columns">${summariesHtml(it)}<div class="source"><div class="row source-head"><div class="label">Rohfassung</div><div><span class="label">Kodierung</span> <span class="tabs">${toggle}</span></div></div>
    ${rows}${without.length ? `<h3>Ohne Textstelle</h3>${without.map((k) => codingHtml(it, k)).join("")}` : ""}</div></div>`;
}

function render() {
  const m = meeting;
  $("viewer-title").textContent = title(m);
  for (const name of ["minutes", "source"]) $(`tab-${name}`).setAttribute("aria-selected", String(name === tab));
  const notices = (m.error ? `<div class="notice warn">${esc(m.error)}</div>` : "")
    + m.notes.map((n) => `<div class="notice warn">${esc(n)}</div>`).join("");
  const scroll = $("viewer-body").scrollTop;
  const empty = isRunning(m) || m.status === "aufnahme" ? "Wird gerade erstellt …" : "Nicht vorhanden.";
  $("viewer-body").innerHTML = notices + ((tab === "minutes" ? minutesHtml(m) : sourceHtml(m)) || `<p class="hint">${empty}</p>`);
  $("viewer-body").scrollTop = scroll;   // beim Nachladen nicht nach oben springen
  renderFoot(m);
}

function renderFoot(m) {
  if (asking) { $("viewer-foot").innerHTML = confirmHtml(m); return; }
  const button = (action, text, kind = "secondary") => `<button type="button" class="${kind}" data-action="${action}">${text}</button>`;
  const hasFile = state.files.has(m.id);
  const recording = m.status === "aufnahme";
  const idle = !isRunning(m) && !recording;
  const again = idle && m.can_process;
  $("viewer-foot").innerHTML = [
    m.minutes && button("html", "HTML exportieren", "primary"),
    m.transcript.length && button("json", "JSON exportieren"),
    recording && m.interrupted && !isRecording(m.id) && button("finish", "Protokoll erstellen", "primary"),
    again && `<select id="again-profile" class="input again" aria-label="Kodierprofil">${profileOptions(m.profile)}</select>`,
    again && button("process", m.minutes ? "Neu auswerten" : "Erneut versuchen", m.minutes ? "secondary" : "primary"),
    idle && !m.can_process && hasFile && button("retry", "Erneut hochladen", "primary"),
    hasFile && button("audio", "Audio speichern"),
    '<span class="spacer"></span>',
    !isRecording(m.id) && button("delete", `${TRASH} Löschen`, "delete"),
  ].filter(Boolean).join("");
}

function updatePlayer() {
  const player = $("player");
  const file = state.files.get(meeting?.id) || null;
  player.hidden = !file;
  if (file === playerFile) return;
  if (player.src) URL.revokeObjectURL(player.src);
  playerFile = file;
  if (file) player.src = URL.createObjectURL(file);
  else player.removeAttribute("src");
}

/** Browser-Aufnahmen haben keine Längenangabe: einmal ans Ende springen, dann kennt der Player sie. */
function fixDuration() {
  const player = $("player");
  if (player.duration !== Infinity) return;
  player.addEventListener("durationchange", () => { player.currentTime = 0; }, { once: true });
  player.currentTime = 1e7;
}

function jumpTo(seconds) {
  tab = "source";
  render();
  const row = $("viewer-body").querySelector(`[data-start="${seconds}"]`);
  row?.classList.add("active");
  row?.scrollIntoView({ block: "center" });
  play(seconds, false);
}

function play(seconds, start = true) {
  const player = $("player");
  if (player.hidden) return;
  player.currentTime = seconds;
  if (start) player.play().catch(() => {});
}

export async function showMeeting(id) {
  if (id && id !== meeting?.id) { tab = "minutes"; iteration = 2; asking = false; $("viewer-msg").textContent = ""; }
  let loaded = null;
  if (id) {
    try { loaded = await api.getMeeting(id); } catch { /* inzwischen gelöscht */ }
    if (state.selectedId !== id) return;   // inzwischen wurde eine andere angeklickt
  }
  meeting = loaded;
  $("viewer-empty").hidden = Boolean(meeting);
  $("viewer-content").hidden = !meeting;
  updatePlayer();
  if (meeting) render();
}

const actions = {
  html: async (m) => { const f = await api.exportFile(m.id, "html"); download(f.blob, f.name); },
  json: async (m) => { const f = await api.exportFile(m.id, "json"); download(f.blob, f.name); },
  audio: async (m) => { const f = state.files.get(m.id); download(f, f.name); },
  process: async (m) => { await api.process(m.id, $("again-profile").value); changed(); },
  finish: async (m) => { await api.finishRecording(m.id); changed(); },
  retry: async (m) => { await retry(m); },
  delete: async (m) => { asking = true; renderFoot(m); $("viewer-foot").querySelector('[data-delete="no"]').focus(); },
};

export function initViewer() {
  for (const name of ["minutes", "source"]) $(`tab-${name}`).addEventListener("click", () => { tab = name; render(); });
  $("player").addEventListener("loadedmetadata", fixDuration);
  $("viewer-body").addEventListener("click", (e) => {
    const { time: jump, play: from, iteration: number } = e.target.dataset;
    if (number) { iteration = Number(number); render(); }
    if (jump !== undefined) jumpTo(Number(jump));
    if (from !== undefined) play(Number(from));
  });
  $("viewer-foot").addEventListener("click", async (e) => {
    const button = e.target.closest("[data-action], [data-delete]");
    if (!button) return;
    $("viewer-msg").textContent = "";
    if (button.dataset.delete) {
      asking = false;
      renderFoot(meeting);
      if (button.dataset.delete === "yes") {
        try { await remove(meeting.id); } catch (err) { $("viewer-msg").innerHTML = errorHtml(err.message); }
      }
      return;
    }
    try { await actions[button.dataset.action](meeting, button); } catch (err) { $("viewer-msg").innerHTML = errorHtml(err.message); }
  });
}
