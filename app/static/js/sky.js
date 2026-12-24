// Gemalte Wolkenwelt hinter der Aufnahme: Quellwolken auf Nachtblau. Erst entsteht eine weiche Vorlage, danach malt brush.js
// sie mit vielen sichtbaren Pinselstrichen nach. Wird einmal gezeichnet. Farben und Stärke: css/theme.css, --sky-…
import { paintOver, randomizer } from "./brush.js";

const WIDTH = 1000, HEIGHT = 625;      // Vorlage; das fertige Bild ist doppelt so groß

const rgba = (c, alpha) => `rgba(${c[0]}, ${c[1]}, ${c[2]}, ${alpha})`;
const mix = (a, b, t) => a.map((v, i) => Math.round(v + (b[i] - v) * t));

/** Ein Tupfer mit unruhigem Rand: oben links Licht und klare Kante, nach unten rechts läuft die Farbe aus. */
function dab(context, random, x, y, r, [light, middle, shade], strength) {
  const phase = random() * 7, squash = 0.8 + 0.2 * random();
  const paint = context.createLinearGradient(x - r * 0.5, y - r * 0.85, x + r * 0.45, y + r * 0.85);
  paint.addColorStop(0, rgba(light, 0.8 * strength));
  paint.addColorStop(0.3, rgba(mix(light, middle, 0.7), 0.62 * strength));
  paint.addColorStop(0.62, rgba(mix(middle, shade, 0.5), 0.3 * strength));
  paint.addColorStop(1, rgba(shade, 0));
  context.fillStyle = paint;
  context.beginPath();
  for (let i = 0; i < 44; i++) {
    const a = (i / 44) * 2 * Math.PI;
    const edge = r * (1 + 0.10 * Math.sin(3 * a + phase) + 0.06 * Math.sin(5 * a - phase * 2) + 0.03 * Math.sin(11 * a + phase * 3));
    context.lineTo(x + Math.cos(a) * edge, y + Math.sin(a) * edge * squash);
  }
  context.fill();
}

/** Quellwolke aus vielen Tupfern, von hinten oben nach vorne unten. */
function cloud(context, random, x, y, w, h, tones, strength) {
  Array.from({ length: Math.round(34 + w / 5) }, () => {
    const side = random() * 2 - 1, height = (1 - side * side) * random() ** 0.75, size = random();
    return { x: x + side * w / 2, y: y - height * h, r: h * (0.07 + 0.27 * size * size) * (1 - 0.4 * Math.abs(side)) };
  }).sort((a, b) => a.y - b.y).forEach((d) => dab(context, random, d.x, d.y, d.r, tones, strength));
}

export function paintSky(canvas) {
  const draft = document.createElement("canvas");
  draft.width = WIDTH;
  draft.height = HEIGHT;
  const context = draft.getContext("2d", { willReadFrequently: true }), random = randomizer(5), styles = getComputedStyle(document.documentElement);
  const [light, peach, pink, lilac, far] = ["light", "peach", "pink", "lilac", "far"].map((name) =>
    styles.getPropertyValue(`--sky-${name}`).split(",").map(Number));

  context.fillStyle = styles.getPropertyValue("--orb-bg");
  context.fillRect(0, 0, WIDTH, HEIGHT);
  // Lasierte Farbflecken, damit das Nachtblau lebendig wirkt
  for (let i = 0; i < 22; i++) {
    const x = random() * WIDTH, y = random() * HEIGHT, r = HEIGHT * (0.18 + 0.25 * random());
    const wash = context.createRadialGradient(x, y, 0, x, y, r);
    wash.addColorStop(0, rgba([far, lilac][i % 2], 0.28));
    wash.addColorStop(1, rgba([far, lilac][i % 2], 0));
    context.fillStyle = wash;
    context.fillRect(x - r, y - r, 2 * r, 2 * r);
  }
  // Von hinten nach vorne: Farben, Anzahl, Bereich von oben nach unten, Breite, Deckkraft
  for (const [tones, count, top, bottom, width, strength] of [
    [[far, lilac, lilac], 9, 0.2, 0.5, 0.36, 0.5],
    [[pink, lilac, lilac], 6, 0.2, 0.42, 0.25, 0.75],
    [[light, peach, pink], 3, 0.16, 0.34, 0.22, 0.9],
    [[far, lilac, lilac], 8, 0.6, 0.85, 0.36, 0.6],
    [[pink, lilac, far], 6, 0.62, 0.84, 0.28, 0.75],
    [[pink, lilac, far], 7, 0.92, 1.04, 0.4, 0.85],
    [[peach, pink, lilac], 5, 1.02, 1.12, 0.34, 0.95],
    [[light, peach, pink], 3, 1.08, 1.18, 0.3, 0.95],
  ]) {
    for (let i = 0; i < count; i++) {
      const x = ((i + 0.1 + 0.8 * random()) / count) * WIDTH, y = HEIGHT * (top + (bottom - top) * random());
      const w = WIDTH * width * (0.7 + 0.5 * random());
      cloud(context, random, x, y, w, w * (0.3 + 0.14 * random()), tones, strength);
    }
  }
  canvas.width = 2 * WIDTH;
  canvas.height = 2 * HEIGHT;
  paintOver(canvas, draft, random);
}
