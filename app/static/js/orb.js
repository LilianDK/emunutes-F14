// Orbit während der Aufnahme: eine Kugel aus Milchglas, in der Pastelltöne ineinanderfließen und die wie ein Herz schlägt.
// Sie wird mit der Stimme heller und größer. Farben: css/theme.css (--orb-…).

const FPS = 30;
const BEAT = 1.25;           // Sekunden je Herzschlag, knapp 50 in der Minute: ruhig
const TAU = Math.PI * 2;
const rand = (a, b) => a + Math.random() * (b - a);
const reducedMotion = matchMedia("(prefers-reduced-motion: reduce)");

const color = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();

/** Weicher Lichtfleck als Bild; viel schneller als shadowBlur je Punkt. */
function glow(rgb) {
  const c = document.createElement("canvas");
  c.width = c.height = 256;
  const g = c.getContext("2d");
  const fill = g.createRadialGradient(128, 128, 0, 128, 128, 128);
  for (const [at, alpha] of [[0, 1], [0.25, 0.8], [0.5, 0.38], [0.75, 0.1], [1, 0]]) fill.addColorStop(at, `rgba(${rgb},${alpha})`);
  g.fillStyle = fill;
  g.fillRect(0, 0, 256, 256);
  return c;
}

// Farbwolken im Glas: Abstand von der Mitte und Größe (1 = Radius der Kugel), Tempo, Startwinkel, Deckkraft
const CLOUDS = [
  { tone: "hot", off: 0.52, size: 2.1, speed: 0.31, from: 3.6, light: 0.9 },
  { tone: "mid", off: 0.55, size: 2.2, speed: -0.24, from: 0.6, light: 0.85 },
  { tone: "hot", off: 0.6, size: 1.5, speed: -0.38, from: 1.9, light: 0.6 },
  { tone: "mid", off: 0.45, size: 1.6, speed: 0.45, from: 5.2, light: 0.6 },
];
const GLASS = 640;           // Kantenlänge des Zwischenbilds, in dem die Kugel entsteht

/** Feines Korn, damit das Glas matt statt glatt wirkt. */
function makeGrain() {
  const c = document.createElement("canvas");
  c.width = c.height = GLASS;
  const g = c.getContext("2d"), image = g.createImageData(GLASS, GLASS);
  for (let i = 0; i < image.data.length; i += 4) {
    image.data[i] = image.data[i + 1] = image.data[i + 2] = Math.random() < 0.5 ? 0 : 255;
    image.data[i + 3] = Math.random() * 9;
  }
  g.putImageData(image, 0, 0);
  return c;
}

/** Herzschlag: kräftiger erster und leiserer zweiter Schlag, danach Ruhe. t = Sekunden seit Beginn des Schlags, Ergebnis 0 bis 1. */
function heartbeat(t) {
  const hit = (s) => (s <= 0 ? 0 : (s / 0.09) * Math.exp(1 - s / 0.09));   // schnell hoch, weich zurück
  return Math.min(1, hit(t) + 0.6 * hit(t - 0.3));
}

export function createOrb(canvas, getLevel, isPaused) {
  const ctx = canvas.getContext("2d");
  const tones = { hot: color("--orb-hot"), mid: color("--orb-mid"), deep: color("--orb-deep"), core: color("--orb-core"), milk: color("--orb-milk"), shade: color("--orb-dark") };
  const lights = Object.fromEntries(Object.entries(tones).map(([name, rgb]) => [name, glow(rgb)]));
  const grain = makeGrain();
  const glass = document.createElement("canvas");
  glass.width = glass.height = GLASS;
  const g = glass.getContext("2d");
  const dust = Array.from({ length: 16 }, () => ({
    a: rand(0, TAU), r: rand(0.8, 1.5), speed: rand(0.01, 0.04), bob: rand(0, TAU), size: rand(20, 70), light: rand(0.12, 0.35), hot: Math.random() < 0.5,
  }));
  let w = 0, h = 0, unit = 1, cx = 0, cy = 0, scale = 1;
  let voice = 0, clock = 0, last = 0, frame = 0, dim = 1;

  function resize() {
    const ratio = Math.min(devicePixelRatio || 1, 1.5);
    w = canvas.width = Math.max(1, Math.round(canvas.clientWidth * ratio));
    h = canvas.height = Math.max(1, Math.round(canvas.clientHeight * ratio));
    unit = Math.min(w * 0.62, h * 0.5);
    scale = Math.max(0.5, unit / 420);
    cx = w / 2;
    cy = h * 0.42;
    draw();
  }

  const spot = (target, image, x, y, size, light) => {
    target.globalAlpha = Math.max(0, Math.min(1, light));
    target.drawImage(image, x - size / 2, y - size / 2, size, size);
  };

  /** Kugel aus Milchglas im Zwischenbild zeichnen: Farbwolken, Licht von innen, Schatten, heller Rand, weicher Umriss. */
  function drawGlass(pulse) {
    const m = GLASS / 2, r = m;
    const fill = (stops, x = m, y = m, size = r) => {                 // stops: [Stelle, Farbe, Deckkraft] von der Mitte (x, y) nach außen
      const shade = g.createRadialGradient(x, y, 0, x, y, size);
      for (const [at, tone, alpha] of stops) shade.addColorStop(at, `rgba(${tones[tone]},${alpha})`);
      g.globalAlpha = 1;
      g.fillStyle = shade;
      g.fillRect(0, 0, GLASS, GLASS);
    };
    g.globalCompositeOperation = "source-over";
    g.globalAlpha = 1;
    g.fillStyle = `rgb(${tones.milk})`;
    g.fillRect(0, 0, GLASS, GLASS);
    for (const c of CLOUDS) {
      const a = c.from + clock * c.speed;
      spot(g, lights[c.tone], m + Math.cos(a) * c.off * r, m + Math.sin(a * 1.2) * c.off * r, c.size * r, c.light);
    }
    spot(g, lights.core, m, m + r * 0.1, r * (1.3 + 0.4 * pulse), 0.25 + 0.5 * pulse + 0.2 * voice);   // Leuchten von innen
    // Licht von links oben: Mit dem Abstand davon wird das Glas dunkler, erst das macht aus der Scheibe eine Kugel
    fill([[0, "deep", 0], [0.42, "deep", 0], [0.72, "deep", 0.42], [0.9, "shade", 0.72], [1, "shade", 0.85]], m - r * 0.4, m - r * 0.46, r * 1.62);
    spot(g, lights.hot, m + r * 0.6, m + r * 0.66, r * 0.9, 0.42);                  // zurückgeworfenes Licht in der Schattenseite
    spot(g, lights.core, m - r * 0.4, m - r * 0.48, r * 1.05, 0.85);                // matter Glanz, bewusst groß und weich
    fill([[0, "core", 0], [0.86, "core", 0], [0.965, "core", 0.42], [1, "core", 0.5]]);    // am Rand fängt sich das Licht
    g.drawImage(grain, 0, 0);
    // Umriss weich ausblenden, in der Mitte ein wenig durchscheinend
    g.globalCompositeOperation = "destination-in";
    fill([[0, "core", 0.94], [0.75, "core", 0.88], [0.965, "core", 0.8], [1, "core", 0]]);
  }

  function draw() {
    const pulse = heartbeat(clock % BEAT);
    const radius = 0.47 * unit * (1 + (0.14 * pulse + 0.08 * voice) * dim);
    ctx.clearRect(0, 0, w, h);
    // Schein um die Kugel: weitet sich mit jedem Schlag
    spot(ctx, lights.deep, cx, cy, unit * 3, 0.5 * dim);
    spot(ctx, lights.mid, cx, cy, radius * (3.3 + 0.7 * pulse + 0.4 * voice), (0.4 + 0.3 * pulse) * dim);
    spot(ctx, lights.hot, cx - radius * 0.3, cy - radius * 0.2, radius * (2.7 + 0.5 * pulse), (0.3 + 0.2 * pulse) * dim);
    for (const d of dust) {
      const a = d.a + clock * d.speed, r = (d.r + 0.03 * Math.sin(clock * 0.6 + d.bob)) * unit;
      spot(ctx, d.hot ? lights.hot : lights.mid, cx + Math.cos(a) * r * 1.25, cy + Math.sin(a) * r * 0.8, d.size * scale, d.light * dim);
    }
    drawGlass(pulse);
    spot(ctx, glass, cx, cy, radius * 2, 0.45 + 0.55 * dim);
  }

  function step(now) {
    frame = requestAnimationFrame(step);
    if (now - last < 1000 / FPS - 2) return;
    const dt = Math.min(0.1, (now - last) / 1000);
    last = now;
    const paused = isPaused();
    dim += ((paused ? 0.4 : 1) - dim) * 0.1;
    const level = getLevel();
    voice += (level - voice) * (level > voice ? 0.25 : 0.08);        // sanft hoch, langsam zurück
    if (!paused) clock += dt;
    draw();
  }

  /** Ohne Bewegung (Einstellung im Betriebssystem): stilles Bild, nur die Helligkeit folgt langsam der Stimme. */
  function stepStill() {
    dim = isPaused() ? 0.4 : 1;
    voice += (getLevel() - voice) * 0.3;
    draw();
  }

  const observer = new ResizeObserver(resize);
  observer.observe(canvas);
  resize();
  const still = reducedMotion.matches ? setInterval(stepStill, 1000) : null;
  if (!still) frame = requestAnimationFrame(step);
  return { stop() { cancelAnimationFrame(frame); clearInterval(still); observer.disconnect(); } };
}
