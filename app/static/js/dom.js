// Kleine Hilfsfunktionen für DOM, Texte und Browser-Speicher

export const $ = (id) => document.getElementById(id);

/** Text für die Ausgabe in HTML entschärfen. */
export const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) =>
  ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

/** Fehlermeldung in einem Meldungsfeld anzeigen. */
export const errorHtml = (text) => `<span class="status-err">${esc(text)}</span>`;

// Einstellungen im Browser merken. Kann in privaten Fenstern fehlen, daher immer abgesichert.
// Texte werden unverändert gespeichert (das Farbschema liest index.html direkt), alles andere als JSON.
export const settings = {
  get(key, fallback = null) {
    let raw;
    try { raw = localStorage.getItem(key); } catch { return fallback; }
    if (raw === null) return fallback;
    try { return JSON.parse(raw); } catch { return raw; }
  },
  set(key, value) {
    try { localStorage.setItem(key, typeof value === "string" ? value : JSON.stringify(value)); } catch { /* ohne Speicher weiterarbeiten */ }
  },
};

/** Datei zum Speichern anbieten. */
export function download(blob, name) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 10000);
}

/** Sekunden als h:mm:ss, wie in app/timecode.py. */
export function timecode(seconds) {
  const s = Math.floor(seconds || 0);
  const two = (n) => String(n).padStart(2, "0");
  return `${Math.floor(s / 3600)}:${two(Math.floor(s / 60) % 60)}:${two(s % 60)}`;
}
