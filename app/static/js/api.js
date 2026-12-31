// Alle Aufrufe an das Backend an einer Stelle
import { settings } from "./dom.js";

// Kennung dieses Browsers: Besprechungen und Kodierprofile gelten nur hier.
// Ohne Browser-Speicher (z. B. privates Fenster) gilt sie bis zum Neuladen.
// Nicht crypto.randomUUID(): Das gibt es nur über https oder localhost.
function workspaceId() {
  let id = settings.get("workspace");
  if (!/^[0-9a-f]{32}$/.test(id)) {
    id = [...crypto.getRandomValues(new Uint8Array(16))].map((b) => b.toString(16).padStart(2, "0")).join("");
    settings.set("workspace", id);
  }
  return id;
}
const WORKSPACE = workspaceId();

async function call(path, options = {}) {
  const r = await fetch(path, { ...options, headers: { ...options.headers, "X-Workspace": WORKSPACE } });
  if (r.ok) return r;
  const { detail } = await r.json().catch(() => ({}));
  // FastAPI liefert Fehler als Text oder als Liste von Prüffehlern
  const error = new Error((Array.isArray(detail) ? detail.map((d) => d.msg).join("; ") : detail) || `Fehler ${r.status}`);
  throw Object.assign(error, { status: r.status });
}
const request = async (path, options) => (await call(path, options)).json();
const inLanguage = (lang, options = {}) => ({ ...options, headers: { ...options.headers, "X-Language": lang } });
const json = (method, data) => ({ method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(data) });

/** Upload mit Fortschritt; fetch kann das nicht. */
function upload(path, fields, onProgress) {
  const body = new FormData();
  Object.entries(fields).forEach(([k, v]) => body.append(k, v));
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", path);
    xhr.setRequestHeader("X-Workspace", WORKSPACE);
    xhr.responseType = "json";
    xhr.upload.onprogress = (e) => { if (e.lengthComputable) onProgress(e.loaded / e.total); };
    xhr.onerror = () => reject(new Error("Verbindung zum Server unterbrochen"));
    xhr.onload = () => {
      if (xhr.status < 300) { resolve(xhr.response); return; }
      const detail = xhr.response?.detail;
      const tooLarge = xhr.status === 413 && "Die Datei ist zu groß für den Server";
      reject(new Error((typeof detail === "string" && detail) || tooLarge || `Fehler ${xhr.status}`));
    };
    xhr.send(body);
  });
}

async function file(path) {
  const r = await call(path);
  const name = (r.headers.get("Content-Disposition") || "").match(/filename="(.+)"/)?.[1] || "protokoll";
  return { blob: await r.blob(), name };
}

export const api = {
  health: () => request("api/health"),
  releaseNotes: (lang) => request(`api/release-notes?lang=${lang}`),
  // Texte der Kodierprofile kommen und gehen in der Sprache des Formulars
  getProfiles: (lang) => request("api/profiles", inLanguage(lang)),
  createProfile: (profile, lang) => request("api/profiles", inLanguage(lang, json("POST", profile))),
  updateProfile: (id, profile, lang) => request(`api/profiles/${id}`, inLanguage(lang, json("PUT", profile))),
  getTranslations: (id) => request(`api/profiles/${id}/translations`),
  deleteProfile: (id) => call(`api/profiles/${id}`, { method: "DELETE" }),
  listMeetings: () => request("api/meetings"),
  getMeeting: (id) => request(`api/meetings/${id}`),
  createMeeting: (fields, onProgress) => upload("api/meetings", fields, onProgress),
  deleteMeeting: (id) => call(`api/meetings/${id}`, { method: "DELETE" }),
  /** Nach einem Fehler weitermachen oder neu auswerten, auf Wunsch mit einem anderen Kodierprofil. */
  process: (id, profile) => request(`api/meetings/${id}/process`, json("POST", { profile })),
  exportFile: (id, ending) => file(`api/meetings/${id}/export.${ending}`),

  startRecording: (fields) => request("api/recordings", json("POST", fields)),
  sendPart: (id, index, { wav, start }) => request(`api/recordings/${id}/parts/${index}?start=${start.toFixed(3)}`,
    { method: "PUT", headers: { "Content-Type": "audio/wav" }, body: wav, signal: AbortSignal.timeout(30000) }),
  live: (id, paragraphs, codings) => request(`api/recordings/${id}/live?paragraphs=${paragraphs}&codings=${codings}`),
  /** Ohne Angaben: eine unterbrochene Aufnahme abschließen. */
  finishRecording: (id, fields) => request(`api/recordings/${id}/finish`, fields ? json("POST", fields) : { method: "POST" }),
};
