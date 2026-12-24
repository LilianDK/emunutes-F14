// Gezeichnete Wolkenwelt hinter der Aufnahme: Wolken mit Tuschekontur, flächigen Farben und sichtbaren Pinselstrichen auf
// Nachtblau, wie in einem Bilderbuch. Wird einmal gezeichnet. Farben und Stärke: css/theme.css, --sky-…
const WIDTH = 2000, HEIGHT = 1250;

/** Zufall mit festem Anfang, damit der Himmel immer gleich aussieht. */
export function randomizer(seed) {
  return () => {
    seed = (seed + 0x6d2b79f5) | 0;
    let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

const rgba = (c, alpha = 1) => `rgba(${c[0]}, ${c[1]}, ${c[2]}, ${alpha})`;
const mix = (a, b, t) => a.map((v, i) => Math.round(v + (b[i] - v) * t));

/** Runde Form mit leicht zittriger Hand. */
function blob({ x, y, r, phase }, grow = 0, dx = 0, dy = 0) {
  const path = new Path2D();
  for (let i = 0; i < 60; i++) {
    const a = (i / 60) * 2 * Math.PI;
    const edge = r * (1 + 0.035 * Math.sin(3 * a + phase) + 0.02 * Math.sin(5 * a - phase * 2) + 0.007 * Math.sin(13 * a + phase * 3)) + grow;
    path.lineTo(x + dx + Math.cos(a) * edge, y + dy + Math.sin(a) * edge * 0.94);
  }
  path.closePath();
  return path;
}

/** Pinselstrich aus einzelnen Borsten, die unterschiedlich lang Farbe abgeben. bend: Wölbung nach oben. */
function brush(context, random, x, y, length, width, bend, color, alpha) {
  const bristles = Math.max(3, Math.round(width / 3));
  context.lineCap = "round";
  for (let i = 0; i < bristles; i++) {
    const off = (i / (bristles - 1) - 0.5) * width, from = 0.18 * random(), to = 1 - 0.35 * random() ** 2;
    const at = (t) => [x + (t - 0.5) * length, y + off - bend * 4 * t * (1 - t)];
    context.strokeStyle = rgba(color, alpha * (0.35 + 0.65 * random()));
    context.lineWidth = 1.2 + 2.4 * random();
    context.beginPath();
    for (let t = from; t <= to; t += 0.08) context.lineTo(...at(t));
    context.stroke();
  }
}

/** Wolke aus Ballen: erst die Kontur rundum, dann von hinten nach vorne jeder Ballen mit Licht, Farbe und Schatten als Flächen. */
function cloud(context, random, x, y, w, [light, middle, shade, line]) {
  const count = 7 + Math.round(random() * 3), puffs = [];
  for (let row = 0; row < 3; row++) {                // hinten hoch und groß, vorne flach und klein
    const n = count - 2 + row * 2;
    for (let i = 0; i < n; i++) {
      const side = ((i + 0.5) / n) * 2 - 1 + (random() - 0.5) * 0.3, dome = Math.sqrt(Math.max(0, 1 - side * side));
      puffs.push({ row, x: x + side * w * 0.5, y: y - dome * w * (0.25 - row * 0.105) * (0.8 + 0.4 * random()),
        r: w * (0.045 + 0.075 * dome) * (0.65 + 0.7 * random()) * (1 - row * 0.14), phase: random() * 7 });
    }
  }
  context.fillStyle = rgba(line);
  for (const p of puffs) context.fill(blob(p, 3.2));
  for (const p of puffs) {
    const { r } = p, form = blob(p), tone = mix(middle, shade, p.row * 0.22);
    context.save();
    context.clip(form);
    context.fillStyle = rgba(mix(light, middle, p.row * 0.18));
    context.fill(form);
    context.fillStyle = rgba(tone);
    context.fill(blob(p, 0, r * 0.17, r * 0.26));
    context.fillStyle = rgba(mix(tone, shade, 0.62));
    context.fill(blob(p, 0, r * 0.42, r * 0.72));
    // Striche entlang der Rundung
    brush(context, random, p.x - r * 0.1, p.y - r * 0.42, r * 1.3, r * 0.26, r * 0.28, light, 0.42);
    brush(context, random, p.x + r * 0.2, p.y + r * 0.32, r * 1.3, r * 0.3, r * 0.2, shade, 0.4);
    context.restore();
    // Innere Konturlinie nur ein Stück weit, wie mit dem Stift abgesetzt
    const from = Math.PI * (1.02 + 0.2 * random()), to = Math.PI * (1.6 + 0.3 * random());
    context.strokeStyle = rgba(line, 0.75);
    context.lineWidth = 1.6 + 1.2 * random();
    context.beginPath();
    for (let a = from; a < to; a += 0.09) context.lineTo(p.x + Math.cos(a) * r * 1.005, p.y + Math.sin(a) * r * 0.95);
    context.stroke();
  }
  // Unten läuft die Wolke in breiten Strichen aus
  for (let i = 0; i < 7; i++) {
    brush(context, random, x + (random() - 0.5) * w * 0.8, y + w * (0.02 + 0.07 * random()), w * (0.3 + 0.35 * random()), w * 0.035, -w * 0.008, mix(middle, shade, 0.5 + 0.5 * random()), 0.75);
  }
}

export function paintSky(canvas) {
  canvas.width = WIDTH;
  canvas.height = HEIGHT;
  const context = canvas.getContext("2d"), random = randomizer(5), styles = getComputedStyle(document.documentElement);
  const [light, peach, pink, lilac, far, line] = ["light", "peach", "pink", "lilac", "far", "line"].map((name) =>
    styles.getPropertyValue(`--sky-${name}`).split(",").map(Number));

  // Himmel in breiten, sichtbaren Pinselzügen
  for (let i = 0; i < 90; i++) {
    brush(context, random, random() * WIDTH, random() * HEIGHT, WIDTH * (0.12 + 0.2 * random()), 40 + 50 * random(), 30 * (random() - 0.3),
      [far, lilac, far][i % 3], 0.16);
  }
  // Von hinten nach vorne: Farben, Anzahl, Bereich von oben nach unten, Breite
  const distant = mix(far, line, 0.45), dusk = mix(lilac, line, 0.3);
  for (const [tones, count, top, bottom, width] of [
    [[mix(far, line, 0.2), distant, mix(distant, line, 0.4), line], 4, 0.45, 0.8, 0.26],
    [[pink, lilac, dusk, line], 3, 0.2, 0.42, 0.17],
    [[light, peach, pink, line], 2, 0.2, 0.34, 0.2],
    [[pink, lilac, dusk, line], 4, 0.97, 1.03, 0.36],
    [[light, peach, pink, line], 3, 1.05, 1.1, 0.34],
  ]) {
    for (let i = 0; i < count; i++) {
      const x = ((i + 0.1 + 0.8 * random()) / count) * WIDTH, y = HEIGHT * (top + (bottom - top) * random());
      cloud(context, random, x, y, WIDTH * width * (0.75 + 0.45 * random()), tones);
    }
  }
}
