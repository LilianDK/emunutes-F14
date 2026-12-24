// Teilt den laufenden Ton an Sprechpausen in kurze Abschnitte. Nur wenn lange niemand Luft holt, wird an der leisesten
// Stelle geschnitten. Whisper arbeitet mit Fenstern von 30 Sekunden, deshalb bleibt jeder Abschnitt darunter.

export const MIN_SECONDS = 8;     // kürzere Abschnitte haben für Whisper zu wenig Zusammenhang
export const MAX_SECONDS = 28;
const PAUSE = 0.6;                // so lange muss es still sein
const SEARCH = 10;                // so weit zurück wird sonst die leiseste Stelle gesucht
const STEP = 0.1;                 // Lautstärke je 0,1 s

export class Segmenter {
  /** onSegment(samples, startInSeconds) */
  constructor(rate, onSegment) {
    this.rate = rate;
    this.onSegment = onSegment;
    this.step = Math.round(rate * STEP);
    this.buffer = new Float32Array((MAX_SECONDS + 2) * rate);
    this.length = 0;      // Werte im Puffer
    this.levels = [];     // Lautstärke der vollen 0,1-s-Stücke im Puffer
    this.position = 0;    // Werte, die schon in fertigen Abschnitten stecken
    this.floor = 0.01;    // Grundrauschen des Raums, passt sich an
  }

  push(samples) {
    for (let i = 0; i < samples.length;) {
      const n = Math.min(samples.length - i, (this.levels.length + 1) * this.step - this.length);
      this.buffer.set(samples.subarray(i, i + n), this.length);
      this.length += n;
      i += n;
      if (this.length === (this.levels.length + 1) * this.step) this.measure();
    }
  }

  measure() {
    let sum = 0;
    for (let i = this.length - this.step; i < this.length; i++) sum += this.buffer[i] ** 2;
    const level = Math.sqrt(sum / this.step);
    this.levels.push(level);
    // Nach unten sofort, nach oben langsam: Sprache hebt das Grundrauschen kaum an
    this.floor = level < this.floor ? Math.max(level, 0.0005) : this.floor * 1.003;

    const count = this.levels.length;
    const pause = Math.round(PAUSE / STEP);
    if (count * STEP >= MIN_SECONDS) {
      const quiet = Math.max(0.004, this.floor * 2.5);
      if (this.levels.slice(-pause).every((l) => l < quiet)) { this.cut(count - pause / 2); return; }
    }
    if (count * STEP >= MAX_SECONDS) this.cut(this.quietest());
  }

  quietest() {
    const from = this.levels.length - Math.round(SEARCH / STEP);
    let best = from;
    for (let i = from; i < this.levels.length - 1; i++) {
      if (this.levels[i] + this.levels[i + 1] < this.levels[best] + (this.levels[best + 1] ?? Infinity)) best = i;
    }
    return best + 1;
  }

  /** Die ersten count Stücke abgeben, der Rest beginnt den nächsten Abschnitt. */
  cut(count) {
    const end = Math.min(this.length, count * this.step);
    if (!end) return;
    this.onSegment(this.buffer.slice(0, end), this.position / this.rate);
    this.buffer.copyWithin(0, end, this.length);
    this.length -= end;
    this.position += end;
    this.levels = this.levels.slice(count);
  }

  /** Alles abgeben, was noch im Puffer liegt (Pause oder Ende der Aufnahme). */
  flush() {
    if (this.length) this.cut(Math.ceil(this.length / this.step));
  }
}

/** Auf 16 kHz umrechnen und als WAV verpacken (mono, 16 Bit), wie Whisper es erwartet. */
export async function toWav(samples, rate) {
  const target = 16000;
  const length = Math.max(1, Math.round((samples.length * target) / rate));
  const offline = new OfflineAudioContext(1, length, target);
  const source = offline.createBufferSource();
  source.buffer = offline.createBuffer(1, samples.length, rate);
  source.buffer.copyToChannel(samples, 0);
  source.connect(offline.destination);
  source.start();
  return encodeWav((await offline.startRendering()).getChannelData(0), target);
}

export function encodeWav(samples, rate) {
  const view = new DataView(new ArrayBuffer(44 + samples.length * 2));
  const text = (at, s) => [...s].forEach((c, i) => view.setUint8(at + i, c.charCodeAt(0)));
  text(0, "RIFF"); view.setUint32(4, 36 + samples.length * 2, true); text(8, "WAVEfmt ");
  view.setUint32(16, 16, true); view.setUint16(20, 1, true); view.setUint16(22, 1, true);
  view.setUint32(24, rate, true); view.setUint32(28, rate * 2, true); view.setUint16(32, 2, true); view.setUint16(34, 16, true);
  text(36, "data"); view.setUint32(40, samples.length * 2, true);
  samples.forEach((v, i) => view.setInt16(44 + i * 2, Math.max(-1, Math.min(1, v)) * 32767, true));
  return view.buffer;
}
