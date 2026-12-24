// Aufnahme über das Mikrofon. Der Ton geht in kurzen Abschnitten laufend zum Server (segmenter.js, sender.js), der Orbit
// (orb.js) und der Mitschnitt (livelog.js) zeigen, dass und wie gut aufgenommen wird. Zusätzlich entsteht im Browser eine
// zusammenhängende Aufnahme: zum Anhören und als Ersatz, falls der Server unterwegs ausfällt.
import { $, errorHtml, timecode } from "./dom.js";
import { api } from "./api.js";
import { breatheIcon } from "./favicon.js";
import { startLog } from "./livelog.js";
import { createOrb } from "./orb.js";
import { Segmenter, toWav } from "./segmenter.js";
import { PartSender } from "./sender.js";
import { showSpace } from "./space.js";
import { state } from "./state.js";
import { changed, hasUnsaved, readFields, send, setUploading } from "./upload.js";

const FORMATS = [["audio/webm;codecs=opus", "webm"], ["audio/mp4", "m4a"], ["audio/ogg;codecs=opus", "ogg"]];
const BITS = 48000;           // für Sprache reichlich, eine Stunde sind etwa 22 MB
const QUIET_SECONDS = 15;     // so lange ohne Ton, dann ein Hinweis

let session = null;           // laufende Aufnahme
let finishing = false;

const elapsed = (s) => s.before + (s.since ? (performance.now() - s.since) / 1000 : 0);

function level(s) {
  s.analyser.getFloatTimeDomainData(s.samples);
  let sum = 0, peak = 0;
  for (const v of s.samples) { sum += v * v; peak = Math.max(peak, Math.abs(v)); }
  if (peak > 0.985) s.clipped = performance.now();
  return Math.min(1, Math.sqrt(sum / s.samples.length) * 5);
}

function note(s, now) {
  if (s.sender.refused) return "Der Server nimmt die Abschnitte nicht an. Die Aufnahme läuft im Browser weiter und wird am Ende hochgeladen.";
  if (s.sender.failures > 1) return "Verbindung zum Server unterbrochen. Die Aufnahme läuft weiter und wird nachgereicht.";
  if (s.since && now - Math.max(s.heard, s.since) > QUIET_SECONDS * 1000) return "Es kommt kein Ton an. Bitte das Mikrofon prüfen.";
  if (now - s.clipped < 5000) return "Der Ton ist übersteuert. Bitte das Mikrofon weiter weg stellen oder leiser stellen.";
  if (s.live.error) return s.live.error;
  return s.live.coding_error ? "Die Kodierung steht gerade still. Die Aufnahme läuft weiter, Fehlendes wird später nachgeholt." : "";
}

function tick() {
  const s = session;
  if (!s) return;
  const t = timecode(elapsed(s)), now = performance.now();
  const loud = s.since ? level(s) : 0;
  if (loud > 0.02) s.heard = now;
  s.meter = Math.max(loud, (s.meter || 0) * 0.75);
  $("recorder-time").textContent = t;
  document.title = `${s.since ? "● Aufnahme" : "Pause"} ${t}`;
  $("meter-bar").style.width = `${Math.round(s.meter * 100)}%`;
  $("recorder-note").textContent = note(s, now);
  const quality = s.live.quality;
  $("recorder-quality").textContent = quality || "wird ermittelt";
  $("recorder-quality").dataset.quality = quality || "";
  const behind = s.sender.queue.length + (s.live.waiting || 0);
  $("recorder-behind").textContent = behind > 2 ? `· Whisper ist ${behind} Abschnitte im Rückstand` : "";
}

async function keepAwake(s) {
  try { s.lock = await navigator.wakeLock?.request("screen"); } catch { /* z. B. Energiesparmodus */ }
}

function showError(text) {
  $("upload-msg").innerHTML = errorHtml(text);
  $("upload-msg").hidden = false;
}

/** Ton abgreifen und an Sprechpausen geteilt zum Server schicken. */
async function capture(s) {
  await s.context.audioWorklet.addModule(new URL("./capture-worklet.js", import.meta.url));
  const node = new AudioWorkletNode(s.context, "capture", { numberOfOutputs: 0, channelCount: 1, channelCountMode: "explicit" });
  let encoding = Promise.resolve();
  s.segmenter = new Segmenter(s.context.sampleRate, (samples, start) => {
    encoding = encoding.then(async () => s.sender.push(await toWav(samples, s.context.sampleRate), start));
    s.encoded = encoding;
  });
  node.port.onmessage = (e) => { if (s.since) s.segmenter.push(e.data); };
  s.source.connect(node);
}

async function start() {
  $("record").disabled = true;
  const context = new AudioContext();   // noch im Klick, sonst bleibt er in Safari stumm
  let stream;
  try {
    stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } });
    await context.resume();
  } catch (err) {
    const reason = { NotAllowedError: "Der Zugriff auf das Mikrofon wurde nicht erlaubt.", NotFoundError: "Es wurde kein Mikrofon gefunden." };
    showError(reason[err.name] || `Das Mikrofon lässt sich nicht öffnen (${err.name}).`);
    context.close();
    $("record").disabled = false;
    return;
  }
  const [mimeType, ending] = FORMATS.find(([type]) => MediaRecorder.isTypeSupported(type)) || ["", "webm"];
  const recorder = new MediaRecorder(stream, { ...(mimeType && { mimeType }), audioBitsPerSecond: BITS });
  const analyser = context.createAnalyser();
  const source = context.createMediaStreamSource(stream);
  source.connect(analyser);
  analyser.fftSize = 1024;
  const s = session = {
    stream, recorder, context, analyser, source, ending, samples: new Float32Array(1024), chunks: [], discard: false,
    before: 0, since: performance.now(), heard: performance.now(), clipped: -Infinity, live: {}, encoded: Promise.resolve(),
    sender: new PartSender(readFields()),
  };
  recorder.addEventListener("dataavailable", (e) => { if (e.data.size) s.chunks.push(e.data); });
  recorder.addEventListener("stop", () => finish(s));   // auch wenn das Mikrofon abgezogen wird
  recorder.start(5000);
  capture(s).catch(() => { s.sender.refused = true; });
  keepAwake(s);

  $("recorder").classList.remove("mini", "paused");
  $("recorder").hidden = false;
  document.body.classList.add("recording");
  $("recorder-label").textContent = "Aufnahme läuft";
  $("recorder-pause").textContent = "Pause";
  $("recorder-size").textContent = "Verkleinern";
  $("recorder-stop").focus();
  showSpace($("space"));
  s.icon = breatheIcon(() => !s.since);
  s.orb = createOrb($("orb"), () => (s.since ? level(s) : 0), () => !s.since);
  s.log = startLog(() => s.sender.id, (live) => { s.live = live; });
  s.timer = setInterval(tick, 100);
  tick();
}

function togglePause() {
  const s = session;
  if (!s) return;
  if (s.since) {
    s.before = elapsed(s);
    s.since = null;
    s.recorder.pause();
    s.segmenter?.flush();
  } else {
    s.since = performance.now();
    s.recorder.resume();
  }
  $("recorder").classList.toggle("paused", !s.since);
  $("recorder-label").textContent = s.since ? "Aufnahme läuft" : "Aufnahme pausiert";
  $("recorder-pause").textContent = s.since ? "Pause" : "Fortsetzen";
  tick();
}

function stop(discard) {
  if (!session || session.recorder.state === "inactive") return;
  session.discard = discard;
  session.recorder.stop();
}

function close(s) {
  clearInterval(s.timer);
  s.orb.stop();
  s.icon.stop();
  s.log.stop();
  s.since = null;
  s.stream.getTracks().forEach((t) => t.stop());
  s.lock?.release().catch(() => {});
  session = null;
  $("recorder").hidden = true;
  document.body.classList.remove("recording");
  $("record").focus();
  document.title = "emunutes-F14";
}

async function finish(s) {
  finishing = true;
  close(s);
  try {
    if (s.discard) {
      s.sender.queue = [];
      await s.sender.running;
      if (s.sender.id) await api.deleteMeeting(s.sender.id).catch(() => {});
      changed();
      return;
    }
    const fields = readFields();   // erst jetzt lesen: verkleinert lassen sich die Angaben während der Aufnahme ergänzen
    const type = s.recorder.mimeType || "audio/webm";
    const stamp = new Date().toTimeString().slice(0, 5).replace(":", "-");
    const file = new File(s.chunks, `aufnahme_${fields.date || "heute"}_${stamp}.${s.ending}`, { type: type.split(";")[0] });
    setUploading("Die letzten Abschnitte werden übertragen …");
    if (!(await complete(s, fields, file)) && file.size) {
      // Der Server hat nicht alles bekommen: die ganze Aufnahme als Datei schicken
      if (!(await send(file, fields))) return;
      if (s.sender.id) { await api.deleteMeeting(s.sender.id).catch(() => {}); changed(); }
    }
    $("m-title").value = "";
  } finally {
    setUploading("");
    s.context.close();
    finishing = false;
    $("record").disabled = false;
  }
}

async function complete(s, fields, file) {
  try {
    s.segmenter?.flush();
    await s.encoded;
    if (!(await s.sender.drain()) || !s.sender.sent) return false;
    await api.finishRecording(s.sender.id, { ...fields, parts: s.sender.sent });
  } catch {
    return false;
  }
  state.files.set(s.sender.id, file);
  changed(s.sender.id);
  return true;
}

function confirmDiscard(e) {
  const button = e.currentTarget;
  if (button.dataset.sure) { delete button.dataset.sure; button.textContent = "Verwerfen"; stop(true); return; }
  button.dataset.sure = "1";
  button.textContent = "Wirklich verwerfen?";
  setTimeout(() => { delete button.dataset.sure; button.textContent = "Verwerfen"; }, 4000);
}

/** Läuft genau diese Aufnahme gerade in diesem Tab? */
export const isRecording = (id) => Boolean(session && session.sender.id === id);

export function initRecorder() {
  if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder || !window.AudioWorkletNode) {
    // Browser geben das Mikrofon nur über https oder localhost frei
    $("record").disabled = true;
    $("record-hint").textContent = window.isSecureContext ? "Dieser Browser kann nicht aufnehmen" : "Nur über https oder localhost möglich";
  }
  $("record").addEventListener("click", start);
  $("recorder-stop").addEventListener("click", () => stop(false));
  $("recorder-pause").addEventListener("click", togglePause);
  $("recorder-discard").addEventListener("click", confirmDiscard);
  $("recorder-size").addEventListener("click", (e) => {
    const mini = $("recorder").classList.toggle("mini");
    document.body.classList.toggle("recording", !mini);
    e.currentTarget.textContent = mini ? "Vergrößern" : "Verkleinern";
  });
  // Die Ausnahme von der Bildschirmsperre endet, wenn der Tab verdeckt wird
  document.addEventListener("visibilitychange", () => { if (session && !document.hidden) keepAwake(session); });
  window.addEventListener("beforeunload", (e) => { if (session || finishing || hasUnsaved()) e.preventDefault(); });
}
