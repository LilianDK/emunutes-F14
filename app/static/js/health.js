// Statusmeldung oben: Audio-Dienst, Whisper und LLM
import { $, esc } from "./dom.js";
import { api } from "./api.js";

const code = (s) => `<code>${esc(s)}</code>`;

function problem(name, prefix, c) {
  if (c.status === "ok") return "";
  if (c.status === "model_missing") {
    const available = (c.models || []).map(code).join(", ") || "keine";
    return `<p>${name}: Das Modell ${code(c.model)} fehlt auf dem Server ${code(c.base_url)}. Verfügbar: ${available}. Modell dort laden oder ${code(`${prefix}_MODEL`)} anpassen.</p>`;
  }
  return `<p>${name} (${code(c.model)}) ${esc(c.status)}. Bitte ${code(`${prefix}_…`)} in der .env bzw. im Chart prüfen.</p>`;
}

export async function checkHealth() {
  const box = $("health");
  try {
    const h = await api.health();
    $("version").textContent = `v${h.version}`;
    const problems = (h.audio === "ok" ? "" : `<p>Audio-Dienst ${esc(h.audio)}.</p>`)
      + problem("Whisper", "WHISPER", h.whisper) + problem("LLM", "LLM", h.llm);
    const tracing = h.tracing ? ` · Tracing: Langfuse${h.tracing_content ? " mit Gesprächsinhalten" : " ohne Inhalte"}` : "";
    box.className = problems ? "notice warn" : "notice";
    box.innerHTML = problems || `Bereit: Whisper ${code(h.whisper.model)} · LLM ${code(h.llm.model)}${tracing}.`;
  } catch {
    box.className = "notice warn";
    box.textContent = "Backend nicht erreichbar.";
  }
}
