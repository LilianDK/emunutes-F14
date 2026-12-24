// Besprechung löschen, immer mit Rückfrage. Liste und Ansicht rechts nutzen denselben Ablauf.
import { errorHtml, esc } from "./dom.js";
import { api } from "./api.js";
import { state } from "./state.js";
import { changed } from "./upload.js";

export const title = (m) => m.title || m.filename || (m.status === "aufnahme" ? "Laufende Aufnahme" : "Besprechung");

export const TRASH = `<svg class="trash" viewBox="0 0 24 24" aria-hidden="true"><path d="M4 7h16M9.5 7V4.5h5V7M6.5 7l1 13h9l1-13M10.3 11v5.5M13.7 11v5.5"/></svg>`;

export const confirmHtml = (m, error = "") => `<div class="confirm" role="alertdialog" aria-label="Löschen bestätigen">
  <span><strong>„${esc(title(m))}“ endgültig löschen?</strong> Aufnahme, Rohfassung, Kodierungen und Protokoll lassen sich danach nicht wiederherstellen.</span>
  <button type="button" class="danger" data-delete="yes">Endgültig löschen</button>
  <button type="button" class="secondary" data-delete="no">Abbrechen</button>${error ? errorHtml(error) : ""}</div>`;

export async function remove(id) {
  await api.deleteMeeting(id);
  state.files.delete(id);
  changed(id === state.selectedId ? null : undefined);
}
