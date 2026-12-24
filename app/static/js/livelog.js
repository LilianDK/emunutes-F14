// Mitschnitt über dem Orbit: Rohfassung und erste Iteration der Kodierung schieben sich hoch, rechts daneben steht je
// Kategorie eine Zusammenfassung, die sich laufend aktualisiert
import { $, esc, timecode } from "./dom.js";
import { api } from "./api.js";
import { categoryTag, duty } from "./categories.js";

const POLL_MS = 1500;
const MAX_LINES = 150;       // ältere Zeilen verschwinden aus der Anzeige, nicht aus der Besprechung
const TYPE_MS = 1100;        // so lange dauert es, bis eine neue Zeile ausgeschrieben ist
const reducedMotion = matchMedia("(prefers-reduced-motion: reduce)");

/** Zeile anhängen und nach oben schieben, außer jemand hat zum Nachlesen zurückgescrollt. */
function append(pane, html, text) {
  const atEnd = pane.scrollHeight - pane.scrollTop - pane.clientHeight < 60;
  const line = document.createElement("div");
  line.className = "log-line";
  line.innerHTML = html;
  type(line.querySelector(".log-text"), text);
  pane.append(line);
  while (pane.children.length > MAX_LINES) pane.firstChild.remove();
  if (atEnd) pane.scrollTo({ top: pane.scrollHeight, behavior: reducedMotion.matches ? "auto" : "smooth" });
}

/** Text wie im Terminal Zeichen für Zeichen schreiben. Der Platz ist von Anfang an reserviert, nichts springt. */
function type(el, text) {
  if (reducedMotion.matches || document.hidden) { el.textContent = text; return; }
  const rest = document.createElement("span");
  rest.className = "log-rest";
  const begin = performance.now();
  const step = (now) => {
    const n = Math.min(text.length, Math.ceil(((now - begin) / TYPE_MS) * text.length));
    rest.textContent = text.slice(n);
    el.replaceChildren(text.slice(0, n), rest);
    if (n < text.length) requestAnimationFrame(step);
  };
  step(begin);
}

/** Jede Kategorie hat ihren festen Platz. Getauscht wird nur, was sich geändert hat. */
function showSummaries(pane, summaries) {
  for (const s of summaries) {
    const box = [...pane.children].find((el) => el.dataset.key === s.kategorie);
    if (!box || box.dataset.text === s.text) continue;
    box.dataset.text = s.text;
    box.classList.remove("empty");
    type(box.querySelector(".log-text"), s.text);
  }
}

export function startLog(profile, getId, onState) {
  const raw = $("log-raw"), codes = $("log-codes");
  raw.innerHTML = "";
  codes.innerHTML = "";
  const summaries = $("log-summaries");
  summaries.innerHTML = profile.categories.map((c) =>
    `<div class="log-summary empty" data-key="${esc(c.key)}">${categoryTag(profile, c.key)}<p class="log-text">noch nichts</p></div>`).join("");
  $("log-profile").textContent = profile.name;
  let paragraphs = 0, codings = 0, timer, stopped = false;
  const qualities = [];

  async function poll() {
    const id = getId();
    if (id) {
      try {
        const s = await api.live(id, paragraphs, codings);
        if (stopped) return;
        for (const p of s.transcript) {
          append(raw, `<time>${timecode(p.start)}</time> <span class="log-text ${p.quality === "schwach" ? "weak" : ""}"></span>`, p.text);
          qualities.push(p.quality);
        }
        for (const k of s.codings) {
          append(codes, `<time>${k.zeit === null ? "–" : timecode(k.zeit)}</time> ${categoryTag(profile, k.kategorie)}
            <span class="log-text"></span>${duty(k) ? `<span class="log-more">${duty(k)}</span>` : ""}`, k.paraphrase);
        }
        showSummaries(summaries, s.summaries);
        paragraphs += s.transcript.length;
        codings += s.codings.length;
        onState({ ...s, quality: rate(qualities.slice(-5)) });
      } catch { /* Verbindung weg: der Sender zeigt das an, hier geht es beim nächsten Mal weiter */ }
    }
    if (!stopped) timer = setTimeout(poll, POLL_MS);
  }
  poll();
  return { stop() { stopped = true; clearTimeout(timer); } };
}

/** Gesamturteil über die letzten Absätze: der schlechtere Mittelwert zählt. */
function rate(list) {
  const known = list.filter(Boolean);
  if (!known.length) return null;
  const points = { gut: 2, mittel: 1, schwach: 0 };
  const mean = known.reduce((sum, q) => sum + points[q], 0) / known.length;
  return mean >= 1.5 ? "gut" : mean >= 0.75 ? "mittel" : "schwach";
}
