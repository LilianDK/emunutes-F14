// Liste der Besprechungen; fragt den Stand ab, solange etwas verarbeitet wird
import { $, esc, settings, timecode } from "./dom.js";
import { api } from "./api.js";
import { isRunning, state } from "./state.js";
import { isRecording } from "./recorder.js";
import { TRASH, confirmHtml, remove, title } from "./remove.js";
import { showMeeting } from "./viewer.js";

const POLL_MS = 2000;
let timer;
let asking = null;       // { id, error }: für diese Besprechung ist die Rückfrage zum Löschen offen

const STEPS = {
  wartet: "Wartet", audio: "Aufnahme wird vorbereitet", transkription: "Whisper schreibt mit", kodierung1: "1. Kodierung",
  kodierung2: "2. Kodierung", reduktion: "Protokoll wird erstellt",
};

export function statusHtml(m) {
  if (m.status === "fertig") return `<span class="status-ok">Fertig</span>${m.notes.length ? '<span class="sub">mit Hinweis</span>' : ""}`;
  if (m.status === "fehler") return '<span class="status-err">Fehler</span>';
  if (m.status === "aufnahme") {
    return m.interrupted && !isRecording(m.id) ? '<span class="status-err">Aufnahme unterbrochen</span>' : '<span class="status-run">Aufnahme läuft …</span>';
  }
  const [i, n] = m.progress || [];
  const part = n > 1 ? ` (${i} von ${n})` : "";
  const bar = n > 1 ? `<span class="bar"><i style="width:${Math.round(((i - 1) / n) * 100)}%"></i></span>` : "";
  return `<span class="status-run">${STEPS[m.status]}${part} …</span>${bar}`;
}

const day = (iso) => iso.split("-").reverse().join(Lang.current === "en" ? "/" : ".");

function render() {
  $("meeting-count").textContent = state.meetings.length;
  $("meeting-word").textContent = state.meetings.length === 1 ? "Besprechung" : "Besprechungen";
  $("empty").hidden = state.meetings.length > 0;
  $("table-wrap").hidden = !state.meetings.length;
  $("meeting-rows").innerHTML = state.meetings.map((m) => `
    <tr data-id="${m.id}" class="${m.id === state.selectedId ? "selected" : ""}">
      <td><button class="row-open" type="button"${m.title || m.filename ? ' translate="no"' : ""}>${esc(title(m))}</button>${m.participants ? `<span class="sub" translate="no">${esc(m.participants)}</span>` : ""}</td>
      <td>${day(m.date)}</td>
      <td>${m.duration ? timecode(m.duration) : "–"}</td>
      <td>${statusHtml(m)}</td>
      <td class="row-delete">${isRecording(m.id) ? "" : `<button type="button" class="delete" data-delete="ask" title="Löschen" aria-label="${esc(title(m))} löschen">${TRASH}</button>`}</td>
    </tr>${asking?.id === m.id ? `<tr data-id="${m.id}" class="row-confirm"><td colspan="5">${confirmHtml(m, asking.error)}</td></tr>` : ""}`).join("");
}

async function onDelete(action, id) {
  if (action === "yes") {
    try { await remove(id); asking = null; } catch (err) { asking = { id, error: err.message }; }
  } else {
    asking = action === "ask" && asking?.id !== id ? { id } : null;
  }
  render();
  const row = $("meeting-rows").querySelector(`tr[data-id="${id}"]`);
  (asking ? $("meeting-rows").querySelector('.row-confirm [data-delete="no"]') : row?.querySelector(".delete"))?.focus();
}

export async function select(id) {
  state.selectedId = id;
  settings.set("meeting", id || "");
  render();
  await showMeeting(id);
}

export async function refresh() {
  clearTimeout(timer);
  const before = state.meetings.find((m) => m.id === state.selectedId);
  try {
    state.meetings = await api.listMeetings();
  } catch {
    timer = setTimeout(refresh, POLL_MS * 5);   // Server kurz weg: später wieder versuchen
    return;
  }
  render();
  const now = state.meetings.find((m) => m.id === state.selectedId);
  if (JSON.stringify(before) !== JSON.stringify(now)) await showMeeting(now ? now.id : null);
  if (state.meetings.some(isRunning)) timer = setTimeout(refresh, POLL_MS);
  else if (state.meetings.some((m) => m.status === "aufnahme")) timer = setTimeout(refresh, POLL_MS * 5);
}

export async function initMeetings() {
  $("meeting-rows").addEventListener("click", (e) => {
    const row = e.target.closest("tr");
    const button = e.target.closest("[data-delete]");
    if (button) onDelete(button.dataset.delete, row.dataset.id);
    else if (row && !row.classList.contains("row-confirm")) select(row.dataset.id);
  });
  document.addEventListener("lang:change", render);
  document.addEventListener("meetings-changed", (e) => (e.detail.id === undefined ? refresh() : select(e.detail.id).then(refresh)));
  await refresh();
  const last = settings.get("meeting");
  const first = state.meetings.find((m) => m.id === last) || state.meetings[0];
  if (first) await select(first.id);
}
