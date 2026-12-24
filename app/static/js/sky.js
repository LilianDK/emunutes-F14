// Gemalter Nachthimmel für die Schichten des Orbits: Quellwolken wie mit Gouache auf Blau getupft. Jeder Himmel wird einmal
// gezeichnet und lässt sich waagerecht endlos aneinanderlegen, so kann er sich im Orbit wie ein Planet drehen.
// Farben: css/theme.css, --orb-1 bis --orb-3 (Himmel) und --orb-cloud-… (Wolken).
import { randomizer } from "./space.js";

export const SKY = 640;                 // Höhe des Bildes in Pixeln, die Breite ist doppelt so groß
const WIDTH = 2 * SKY;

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
    const a = (i / 44) * 2 * Math.PI, edge = r * (1 + 0.10 * Math.sin(3 * a + phase) + 0.06 * Math.sin(5 * a - phase * 2) + 0.03 * Math.sin(11 * a + phase * 3));
    context.lineTo(x + Math.cos(a) * edge, y + Math.sin(a) * edge * squash);
  }
  context.fill();
}

/** Quellwolke aus vielen Tupfern, von hinten oben nach vorne unten. */
function cloud(context, random, x, y, w, h, tones, strength) {
  const dabs = Array.from({ length: Math.round(34 + w / 5) }, () => {
    const side = random() * 2 - 1, height = (1 - side * side) * random() ** 0.75, size = random();
    return { x: x + side * w / 2, y: y - height * h, r: h * (0.07 + 0.27 * size * size) * (1 - 0.4 * Math.abs(side)) };
  }).sort((a, b) => a.y - b.y);
  for (const d of dabs) {
    // Über den Rand hinaus gemalte Wolken gehen auf der anderen Seite weiter
    const state = random() * 1e9;
    for (const shift of [-WIDTH, 0, WIDTH]) {
      if (d.x + shift + d.r * 1.2 > 0 && d.x + shift - d.r * 1.2 < WIDTH) dab(context, randomizer(state), d.x + shift, d.y, d.r, tones, strength);
    }
  }
}

/** sky: Grundfarbe; clouds: [Licht, Mitte, Schatten] je Wolkenart, von hinten nach vorne. */
export function paintSky(sky, clouds, seed) {
  const canvas = document.createElement("canvas"), random = randomizer(seed);
  canvas.width = WIDTH;
  canvas.height = SKY;
  const context = canvas.getContext("2d");
  const ground = context.createLinearGradient(0, 0, 0, SKY);
  ground.addColorStop(0, rgba(mix(sky, [8, 14, 60], 0.45), 1));
  ground.addColorStop(0.55, rgba(sky, 1));
  ground.addColorStop(1, rgba(mix(sky, [150, 190, 240], 0.28), 1));
  context.fillStyle = ground;
  context.fillRect(0, 0, WIDTH, SKY);
  // Lasierte Farbflecken, damit das Blau lebendig wirkt
  for (let i = 0; i < 26; i++) {
    const x = random() * WIDTH, y = random() * SKY, r = SKY * (0.12 + 0.2 * random());
    const tone = [[28, 150, 190], [110, 70, 190], [16, 26, 96], [60, 110, 220]][i % 4];
    for (const shift of [-WIDTH, 0, WIDTH]) {
      const wash = context.createRadialGradient(x + shift, y, 0, x + shift, y, r);
      wash.addColorStop(0, rgba(tone, 0.42));
      wash.addColorStop(1, rgba(tone, 0));
      context.fillStyle = wash;
      context.fillRect(x + shift - r, y - r, 2 * r, 2 * r);
    }
  }
  clouds.forEach((tones, n) => {
    const count = [8, 7, 5][n] ?? 5, strength = [0.5, 0.85, 0.95][n] ?? 0.9;
    for (let i = 0; i < count; i++) {
      const x = ((i + 0.2 + 0.6 * random()) / count) * WIDTH, y = SKY * (0.22 + 0.72 * random());
      const w = SKY * (0.28 + 0.26 * random()) * [1.4, 1, 0.8][n];
      cloud(context, random, x, y, w, w * (0.42 + 0.16 * random()), tones, strength);
    }
  });
  // Feine Sternchen zwischen den Wolken
  for (let i = 0; i < 90; i++) {
    context.fillStyle = rgba([255, 246, 214], 0.25 + 0.55 * random());
    context.beginPath();
    context.arc(random() * WIDTH, random() * SKY, 0.6 + 1.3 * random() ** 3, 0, 2 * Math.PI);
    context.fill();
  }
  return canvas;
}
