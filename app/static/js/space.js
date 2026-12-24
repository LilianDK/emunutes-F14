// Weltall hinter der Aufnahme: weiche Nebel und drei Ebenen Sterne. Alles wird einmal gezeichnet, danach bewegt nur noch
// css/recorder.css die Ebenen. Die Farben stehen in css/theme.css.

const NEBULA = [240, 150];                       // klein genügt, vergrößert wird es weich
const STARS = [[1500, 0.6, 0.75], [260, 1, 0.95], [70, 1.6, 1]];     // je Ebene: Anzahl bei 1440 × 900, Größe, Helligkeit

/** Zufall mit festem Anfang, damit der Himmel immer gleich aussieht. */
function randomizer(seed) {
  return () => {
    seed = (seed + 0x6d2b79f5) | 0;
    let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function clouds(random) {
  const grid = Array.from({ length: 4096 }, random);
  const at = (x, y) => grid[((y & 63) << 6) | (x & 63)];
  const noise = (x, y) => {
    const i = Math.floor(x), j = Math.floor(y);
    let u = x - i, v = y - j;
    u *= u * (3 - 2 * u); v *= v * (3 - 2 * v);
    return (at(i, j) * (1 - u) + at(i + 1, j) * u) * (1 - v) + (at(i, j + 1) * (1 - u) + at(i + 1, j + 1) * u) * v;
  };
  return (x, y) => 0.5 * noise(x, y) + 0.27 * noise(x * 2 + 9, y * 2 + 4) + 0.15 * noise(x * 4 + 3, y * 4 + 8) + 0.08 * noise(x * 8, y * 8);
}

const smooth = (a, b, x) => { const t = Math.min(1, Math.max(0, (x - a) / (b - a))); return t * t * (3 - 2 * t); };

function drawNebula(canvas) {
  const [w, h] = [canvas.width, canvas.height] = NEBULA;
  const context = canvas.getContext("2d"), image = context.createImageData(w, h), cloud = clouds(randomizer(14));
  const styles = getComputedStyle(document.documentElement);
  const colors = [1, 2, 3].map((n) => styles.getPropertyValue(`--nebula-${n}`).split(",").map(Number));
  for (let y = 0, i = 0; y < h; y++) for (let x = 0; x < w; x++, i += 4) {
    const u = x / 48, v = y / 48;
    const bend = 1.8 * (cloud(u + 20, v + 5) - 0.5), lift = 1.8 * (cloud(u + 3, v + 31) - 0.5);
    const amounts = [
      0.62 * smooth(0.38, 0.86, cloud(u + bend, v + lift)),
      0.55 * smooth(0.44, 0.84, cloud(u + 11 + lift, v + 17 + bend)),
      0.42 * smooth(0.50, 0.78, cloud(u * 1.3 + 40 + bend, v * 1.3 + 23 - lift)),
    ];
    const rest = amounts.reduce((product, a) => product * (1 - a), 1);
    const sum = amounts[0] + amounts[1] + amounts[2] || 1;
    for (let c = 0; c < 3; c++) image.data[i + c] = amounts.reduce((total, a, n) => total + a * colors[n][c], 0) / sum;
    image.data[i + 3] = 255 * (1 - rest);
  }
  context.putImageData(image, 0, 0);
}

function drawStars(canvas, [count, size, light], random) {
  const ratio = Math.min(devicePixelRatio || 1, 2);
  const w = canvas.width = Math.max(1, Math.round(canvas.clientWidth * ratio));
  const h = canvas.height = Math.max(1, Math.round(canvas.clientHeight * ratio));
  const context = canvas.getContext("2d"), area = (w * h) / (ratio * ratio) / (1440 * 900);
  for (let i = 0; i < count * area; i++) {
    const x = random() * w, y = random() * h, r = size * (0.6 + 0.8 * random() ** 3) * ratio;
    const tone = ["255,255,255", "200,225,255", "226,208,255"][Math.floor(random() * 3)], alpha = light * (0.4 + 0.6 * random());
    if (size > 1) {                               // nahe Sterne haben einen weichen Hof
      const glow = context.createRadialGradient(x, y, 0, x, y, r * 6);
      glow.addColorStop(0, `rgba(${tone},${alpha * 0.4})`);
      glow.addColorStop(1, `rgba(${tone},0)`);
      context.fillStyle = glow;
      context.fillRect(x - r * 6, y - r * 6, r * 12, r * 12);
    }
    context.fillStyle = `rgba(${tone},${alpha})`;
    context.beginPath();
    context.arc(x, y, r, 0, 2 * Math.PI);
    context.fill();
  }
}

let resized = null;

/** Zeichnet den Himmel beim ersten Aufruf; bei neuer Fenstergröße werden nur die Sterne neu gesetzt. */
export function showSpace(box) {
  if (box.children.length) return;
  const [nebula, ...layers] = Array.from({ length: 1 + STARS.length }, () => box.appendChild(document.createElement("canvas")));
  drawNebula(nebula);
  const stars = () => { if (box.clientWidth) layers.forEach((canvas, n) => drawStars(canvas, STARS[n], randomizer(n + 1))); };
  new ResizeObserver(() => { clearTimeout(resized); resized = setTimeout(stars, 150); }).observe(box);
  stars();
}
