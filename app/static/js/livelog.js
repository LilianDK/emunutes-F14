// Mitschnitt über dem Orbit: Rohfassung und Kodierung schieben sich hoch, rechts daneben stehen die Themen, die das LLM dabei
// aus dem Gespräch bildet, je mit kurzer Zusammenfassung und Textstelle
import { $, esc, timecode } from "./dom.js";
import { api } from "./api.js";
import { themeTag } from "./categories.js";

const POLL_MS = 1500;
const MAX_LINES = 150;       // ältere Zeilen verschwinden aus der Anzeige, nicht aus der Besprechung
const SLOW_SECONDS = 30;     // ab dann sagt der Mitschnitt, dass das LLM lange braucht
const TYPE_MS = 1100;        // so lange dauert es, bis eine neue Zeile ausgeschrieben ist
const reducedMotion = matchMedia("(prefers-reduced-motion: reduce)");

const atEnd = (pane, tolerance = 60) => pane.scrollHeight - pane.scrollTop - pane.clientHeight < tolerance;
const toEnd = (pane) => pane.scrollTo({ top: pane.scrollHeight, behavior: reducedMotion.matches ? "auto" : "smooth" });

/** Zeile anhängen und nach oben schieben, außer jemand hat zum Nachlesen zurückgescrollt. */
function append(pane, html, text) {
  const follow = atEnd(pane);
  const line = document.createElement("div");
  line.className = "log-line";
  line.innerHTML = html;
  type(line.querySelector(".log-text"), text);
  pane.append(line);
  while (pane.children.length > MAX_LINES) pane.firstChild.remove();
  if (follow) toEnd(pane);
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

/** Themen in der Reihenfolge, in der sie entstanden sind. Getauscht wird nur, was sich geändert hat. */
function showThemes(pane, themes) {
  for (const box of [...pane.children]) if (!themes.some((t) => t.key === box.dataset.key)) box.remove();   // zusammengelegt
  for (const t of themes) {
    let box = [...pane.children].find((el) => el.dataset.key === t.key);
    if (!box) {
      box = document.createElement("div");
      box.className = "log-summary";
      box.dataset.key = t.key;
      box.innerHTML = '<span class="log-tag"></span> <span class="log-count"></span><p class="log-text"></p><p class="log-quote"></p>';
      pane.append(box);
      box.scrollIntoView({ block: "nearest", behavior: reducedMotion.matches ? "auto" : "smooth" });
    }
    if (box.dataset.name !== t.name) { box.dataset.name = t.name; box.querySelector(".log-tag").innerHTML = themeTag(t); }
    box.querySelector(".log-count").textContent = `${t.anzahl} ${t.anzahl === 1 ? "Textstelle" : "Textstellen"}`;
    box.querySelector(".log-quote").innerHTML = t.zitat ? `<time>${timecode(t.zeit)}</time> „${esc(t.zitat)}“` : "";
    if (box.dataset.text !== t.text) { box.dataset.text = t.text; type(box.querySelector(".log-text"), t.text); }
  }
}

/** Schon angezeigte Kodierungen bekommen den neuen Namen, wenn ihr Thema umbenannt oder zusammengelegt wurde. */
function retag(pane, themes) {
  for (const el of pane.querySelectorAll(".log-tag")) {
    const theme = themes.find((t) => t.key === el.dataset.key || t.merged.includes(el.dataset.key));
    if (theme && el.dataset.name !== theme.name) {
      el.dataset.name = theme.name;
      el.innerHTML = themeTag(theme);
    }
  }
}

/** Was die Kodierung gerade tut. Ein Stillstand soll nie ohne Grund dastehen. */
function codingStatus(s, any, seconds) {
  if (s.coding_error) return `Gerade wird nichts kodiert. ${s.coding_error.replace(/[.\s]*$/, "")}. Der nächste Versuch folgt mit dem nächsten Abschnitt.`;
  if (s.uncoded) {
    if (seconds >= SLOW_SECONDS) return `Das LLM braucht ungewöhnlich lange, es liest seit ${Math.round(seconds)} Sekunden.`;
    return "Das LLM liest den neuen Text …";
  }
  if (!any) return s.error ? "Wartet auf die Rohfassung, Whisper ist gestört." : "Wartet auf den ersten Text. Er kommt nach einer Sprechpause, spätestens nach 30 Sekunden.";
  return s.empty ? "Im letzten Abschnitt war nichts Inhaltliches für ein Thema." : "";
}

export function startLog(getId, onState) {
  const raw = $("log-raw"), codes = $("log-codes"), themes = $("log-themes"), status = $("log-status");
  for (const pane of [raw, codes, themes]) pane.innerHTML = "";
  let paragraphs = 0, codings = 0, timer, stopped = false;
  let progress = "", since = performance.now();   // seit wann derselbe Text auf die Kodierung wartet
  const qualities = [];

  function showStatus(s) {
    const now = `${paragraphs - s.uncoded}/${s.uncoded > 0}`;
    if (now !== progress) { progress = now; since = performance.now(); }
    const text = codingStatus(s, paragraphs > 0, (performance.now() - since) / 1000);
    if (Lang.source(status) !== text) status.textContent = text;
    status.classList.toggle("warn", Boolean(s.coding_error));
  }
  showStatus({ uncoded: 0 });

  async function poll() {
    const id = getId();
    if (id) {
      try {
        const s = await api.live(id, paragraphs, codings);
        if (stopped) return;
        const follow = atEnd(codes);
        for (const p of s.transcript) {
          append(raw, `<time>${timecode(p.start)}</time> <span class="log-text ${p.quality === "schwach" ? "weak" : ""}"></span>`, p.text);
          qualities.push(p.quality);
        }
        for (const k of s.codings) {
          append(codes, `<time>${k.zeit === null ? "–" : timecode(k.zeit)}</time> <span class="log-tag" data-key="${esc(k.kategorie)}"></span>
            <span class="log-text"></span>`, k.paraphrase);
        }
        retag(codes, s.themes);
        showThemes(themes, s.themes);
        paragraphs += s.transcript.length;
        codings += s.codings.length;
        showStatus(s);
        if (follow && !atEnd(codes, 2)) toEnd(codes);   // Marken und Statuszeile ändern die Höhe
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
