// Malt eine weiche Vorlage mit Pinselstrichen nach, wie bei einer Gouache: erst große Striche für die Flächen, dann immer
// kleinere dort, wo die Vorlage Formen hat. Die Striche folgen der Rundung, ihre Farbe schwankt etwas, Kanten im Licht
// bekommen helle Akzente und Schatten dunkle.

/** Zufall mit festem Anfang, damit der Himmel immer gleich aussieht. */
export function randomizer(seed) {
  return () => {
    seed = (seed + 0x6d2b79f5) | 0;
    let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

// Länge und Breite der Striche, Abstand, Deckkraft, ab welchem Kontrast der Vorlage gemalt wird, Schwankung der Helligkeit
const PASSES = [
  { length: 46, width: 13, gap: 13, alpha: 0.75, from: 0, vary: 12 },
  { length: 26, width: 7, gap: 7.5, alpha: 0.8, from: 5, vary: 20 },
  { length: 15, width: 3.6, gap: 5, alpha: 0.85, from: 13, vary: 34 },
];

/** Ein Strich: setzt spitz an, wird breit und läuft aus, leicht gebogen. */
function stroke(context, x, y, angle, length, width, bend) {
  const cos = Math.cos(angle), sin = Math.sin(angle);
  const point = (along, across) => [x + cos * along - sin * across, y + sin * along + cos * across];
  const half = length / 2;
  context.beginPath();
  context.moveTo(...point(-half, 0));
  context.quadraticCurveTo(...point(-half * 0.3, bend - width), ...point(half, 0));
  context.quadraticCurveTo(...point(half * 0.1, bend + width), ...point(-half, 0));
  context.fill();
}

/** canvas: Ziel, draft: Vorlage mit gleichem Seitenverhältnis. */
export function paintOver(canvas, draft, random) {
  const { width: w, height: h } = draft, context = canvas.getContext("2d"), scale = canvas.width / w;
  const pixels = draft.getContext("2d").getImageData(0, 0, w, h).data;
  const index = (x, y) => 4 * (Math.min(h - 1, Math.max(0, Math.round(y))) * w + Math.min(w - 1, Math.max(0, Math.round(x))));
  const bright = (x, y) => { const i = index(x, y); return 0.3 * pixels[i] + 0.5 * pixels[i + 1] + 0.2 * pixels[i + 2]; };
  context.drawImage(draft, 0, 0, canvas.width, canvas.height);
  for (const { length, width, gap, alpha, from, vary } of PASSES) {
    const spots = [];
    for (let y = 0; y < h + gap; y += gap) for (let x = 0; x < w + gap; x += gap) spots.push([x + (random() - 0.5) * gap * 1.4, y + (random() - 0.5) * gap * 1.4]);
    for (let i = spots.length - 1; i > 0; i--) { const j = Math.floor(random() * (i + 1)); [spots[i], spots[j]] = [spots[j], spots[i]]; }
    const reach = width / scale + 1;
    for (const [x, y] of spots) {
      const dx = bright(x + reach, y) - bright(x - reach, y), dy = bright(x, y + reach) - bright(x, y - reach);
      const contrast = Math.hypot(dx, dy);
      if (contrast < from) continue;
      // Quer zum Helligkeitsverlauf, also an der Form entlang; auf glatten Flächen fast waagerecht
      const along = contrast > 2.5 ? Math.atan2(dy, dx) + Math.PI / 2 : -0.12;
      const i = index(x, y), accent = contrast > 26 && random() < 0.3 ? (bright(x, y) > 70 ? 34 : -20) : 0;
      const shift = (random() - 0.5) * 2 * vary * (0.35 + Math.min(1, bright(x, y) / 120)) + accent;
      context.fillStyle = `rgba(${pixels[i] + shift}, ${pixels[i + 1] + shift * 0.95}, ${pixels[i + 2] + shift * 0.7}, ${alpha * (0.6 + 0.4 * random())})`;
      stroke(context, x * scale, y * scale, along + (random() - 0.5) * 0.32, length * scale / 2 * (0.7 + 0.6 * random()),
        width * scale / 2 * (0.7 + 0.6 * random()), (random() - 0.5) * width * scale);
    }
  }
}
