// Aufnahmen und Dateien hochladen. Scheitert der Upload, bleibt die Datei hier zum Wiederholen und Speichern erhalten.
import { $, download, errorHtml, esc } from "./dom.js";
import { api } from "./api.js";
import { state } from "./state.js";

const FIELDS = ["title", "date", "participants", "terms", "language", "profile"];
const failed = new Map();   // Nummer -> { file, fields, message }
let seq = 0;
let uploading = "";

/** Liste neu laden; mit Kennung diese Besprechung anzeigen, mit null keine, ohne Angabe bleibt die Ansicht, wie sie ist. */
export const changed = (id) => document.dispatchEvent(new CustomEvent("meetings-changed", { detail: { id } }));
export const hasUnsaved = () => failed.size > 0 || uploading !== "";

export function localDate() {
  const d = new Date();
  return new Date(d - d.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
}

export function readFields() {
  return Object.fromEntries(FIELDS.map((name) => [name, $(`m-${name}`).value.trim()]).filter(([name, v]) => name === "language" || v));
}

function render() {
  const box = $("upload-msg");
  box.innerHTML = (uploading ? `<div>${esc(uploading)}</div>` : "") + [...failed].map(([id, f]) => `
    <div>${errorHtml(`${f.file.name}: ${f.message}`)}<br>
      <button class="secondary" type="button" data-retry="${id}">Erneut hochladen</button>
      <button class="secondary" type="button" data-save="${id}">Audio speichern</button>
      <button class="ghost" type="button" data-drop="${id}">Verwerfen</button></div>`).join("");
  box.hidden = !box.innerHTML;
}

export function setUploading(text) { uploading = text; render(); }

/** Liefert true, wenn die Aufnahme beim Server angekommen ist. */
export async function send(file, fields) {
  uploading = `${file.name} wird hochgeladen …`;
  render();
  try {
    const meeting = await api.createMeeting({ ...fields, file }, (part) => {
      uploading = `${file.name} wird hochgeladen … ${Math.round(part * 100)} %`;
      render();
    });
    state.files.set(meeting.id, file);
    changed(meeting.id);
    return true;
  } catch (err) {
    failed.set(++seq, { file, fields, message: err.message });
    return false;
  } finally {
    uploading = "";
    render();
  }
}

/** Fehlgeschlagene Verarbeitung mit der noch vorhandenen Aufnahme wiederholen; der alte Eintrag wird ersetzt. */
export async function retry(meeting) {
  const fields = Object.fromEntries(FIELDS.map((name) => [name, meeting[name] || ""]));
  if (await send(state.files.get(meeting.id), fields)) {
    await api.deleteMeeting(meeting.id);
    state.files.delete(meeting.id);
    changed();
  }
}

const EXTENSION = /\.(mp3|m4a|wav|ogg|oga|opus|flac|aac|wma|webm|mp4|mkv|mov|avi|m4v)$/i;
const isMedia = (f) => /^(audio|video)\//.test(f.type) || EXTENSION.test(f.name);

async function handleFiles(list) {
  const files = [...list];
  const media = files.filter(isMedia);
  const fields = readFields();
  if (media.length > 1) delete fields.title;   // ein Titel passt nicht zu mehreren Dateien
  let ok = media.length > 0;
  for (const file of media) ok = (await send(file, fields)) && ok;
  if (ok) $("m-title").value = "";
  if (media.length < files.length) {
    const box = $("upload-msg");
    box.innerHTML += `<div>${errorHtml(`Übersprungen, keine Audio- oder Videodatei: ${files.filter((f) => !isMedia(f)).map((f) => f.name).join(", ")}`)}</div>`;
    box.hidden = false;
  }
}

export function initUpload() {
  $("m-date").value = localDate();
  const drop = $("drop");
  ["dragenter", "dragover"].forEach((ev) => drop.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.add("over"); }));
  ["dragleave", "drop"].forEach((ev) => drop.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.remove("over"); }));
  drop.addEventListener("drop", (e) => handleFiles(e.dataTransfer.files));
  $("file-input").addEventListener("change", (e) => { handleFiles(e.target.files); e.target.value = ""; });
  $("upload-msg").addEventListener("click", (e) => {
    const { retry: again, save, drop: discard } = e.target.dataset;
    const entry = failed.get(Number(again || save || discard));
    if (!entry) return;
    if (save) { download(entry.file, entry.file.name); return; }
    failed.delete(Number(again || discard));
    if (again) send(entry.file, entry.fields); else render();
  });
}
