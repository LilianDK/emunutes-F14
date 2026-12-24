// Orbit während der Aufnahme: ein weich leuchtender Kern, runde Bahnen und schwebende Lichtpunkte.
// Er atmet ruhig und wird mit der Stimme heller und größer. Farben: css/theme.css (--orb-…).

const FPS = 30;
const BREATH = 4;            // Sekunden je Atemzug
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

// Runde, leicht gewellte Bahnen: Radius (1 = halbe Bildhöhe), Zahl und Höhe der Wellen, Tempo, Deckkraft der Fläche und der Linie
const PETALS = [
  { r: 0.92, waves: 3, height: 0.07, speed: 0.1, fill: 0.09, line: 0.34 },
  { r: 0.76, waves: 4, height: 0.06, speed: -0.13, fill: 0.1, line: 0.42 },
  { r: 0.6, waves: 3, height: 0.08, speed: 0.17, fill: 0.12, line: 0.5 },
  { r: 0.46, waves: 5, height: 0.05, speed: -0.2, fill: 0.14, line: 0.55 },
];

// Farbflecken im Kern: Abstand von der Mitte, Größe, Tempo
const BLOBS = [
  { off: 0.05, size: 0.78, speed: 0.35, tone: "mid" },
  { off: 0.08, size: 0.62, speed: -0.5, tone: "hot" },
  { off: 0.07, size: 0.5, speed: 0.6, tone: "mid" },
  { off: 0.05, size: 0.42, speed: -0.7, tone: "hot" },
];

function makeDots() {
  return Array.from({ length: 90 }, () => ({
    a: rand(0, TAU), r: rand(0.36, 1.15), speed: rand(0.02, 0.07), bob: rand(0, TAU),
    size: Math.random() < 0.18 ? rand(30, 64) : rand(10, 24), light: rand(0.5, 1), hot: Math.random() < 0.5,
  }));
}

export function createOrb(canvas, getLevel, isPaused) {
  const ctx = canvas.getContext("2d");
  const HOT = color("--orb-hot"), MID = color("--orb-mid"), DEEP = color("--orb-deep");
  const lights = { hot: glow(HOT), mid: glow(MID), deep: glow(DEEP), core: glow(color("--orb-core")) };
  const dots = makeDots();
  const ripples = [];
  let w = 0, h = 0, unit = 1, cx = 0, cy = 0, scale = 1;
  let voice = 0, clock = 0, breath = 0, last = 0, frame = 0, dim = 1;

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

  const spot = (image, x, y, size, light) => {
    ctx.globalAlpha = Math.max(0, Math.min(1, light));
    ctx.drawImage(image, x - size / 2, y - size / 2, size, size);
  };

  /** Geschlossene weiche Linie um die Mitte. */
  function petal(p, swell) {
    ctx.beginPath();
    for (let i = 0; i <= 120; i++) {
      const a = (i / 120) * TAU;
      const wave = Math.sin(a * p.waves + clock * p.speed * 5) + 0.5 * Math.sin(a * 2 - clock * p.speed * 3);
      const r = p.r * unit * swell * (1 + p.height * wave * (0.7 + 0.6 * voice));
      const x = cx + Math.cos(a + clock * p.speed) * r * 1.15, y = cy + Math.sin(a + clock * p.speed) * r * 0.92;
      if (i) ctx.lineTo(x, y); else ctx.moveTo(x, y);
    }
    ctx.closePath();
  }

  function draw() {
    const air = 0.5 - 0.5 * Math.cos((clock / BREATH) * TAU);      // 0 = ausgeatmet, 1 = eingeatmet
    const power = (0.72 + 0.28 * air + 0.35 * voice) * dim;
    const swell = 1 + (0.09 * air + 0.14 * voice) * dim;
    // Normal übereinander statt aufaddiert: So bleiben die Farben zart und brennen nicht zu Weiß aus
    ctx.clearRect(0, 0, w, h);
    spot(lights.deep, cx, cy, unit * 3 * swell, 0.5 * power);

    PETALS.forEach((p, i) => {
      petal(p, swell);
      ctx.fillStyle = `rgb(${i % 2 ? HOT : MID})`;
      ctx.globalAlpha = Math.min(1, p.fill * power);
      ctx.fill();
      ctx.strokeStyle = `rgb(${i % 2 ? HOT : MID})`;
      ctx.lineWidth = 6 * scale;                                     // breiter Schein unter der feinen Linie
      ctx.globalAlpha = Math.min(1, p.line * 0.3 * power);
      ctx.stroke();
      ctx.lineWidth = 1.8 * scale;
      ctx.globalAlpha = Math.min(1, p.line * power);
      ctx.stroke();
    });

    // Mit jedem Atemzug läuft ein weicher Ring nach außen
    for (const ripple of ripples) {
      const life = ripple / BREATH;
      ctx.globalAlpha = 0.4 * (1 - life) ** 2 * dim;
      ctx.strokeStyle = `rgb(${HOT})`;
      ctx.lineWidth = (3 + 12 * life) * scale;
      ctx.beginPath();
      ctx.ellipse(cx, cy, (0.3 + 0.75 * life) * unit * 1.08, (0.3 + 0.75 * life) * unit * 0.94, 0, 0, TAU);
      ctx.stroke();
    }

    for (const d of dots) {
      const a = d.a + clock * d.speed, r = (d.r + 0.02 * Math.sin(clock * 0.8 + d.bob)) * unit * swell;
      const twinkle = 0.75 + 0.25 * Math.sin(clock * 1.1 + d.bob);
      spot(d.hot ? lights.hot : lights.mid, cx + Math.cos(a) * r * 1.2, cy + Math.sin(a) * r * 0.9,
        d.size * scale, d.light * twinkle * power * (d.size > 25 ? 0.5 : 1));
    }

    // Kern: langsam wandernde Farbflecken, hell in der Mitte, ohne Rand
    for (const b of BLOBS) {
      const a = clock * b.speed + b.size * 9;
      spot(lights[b.tone], cx + Math.cos(a) * b.off * unit, cy + Math.sin(a) * b.off * unit, b.size * 1.15 * unit * swell, 0.95 * power);
    }
    spot(lights.core, cx, cy, 0.42 * unit * swell, 1.1 * power);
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
    if (!paused) {
      clock += dt;
      if (Math.floor(clock / BREATH) > breath) { breath = Math.floor(clock / BREATH); ripples.push(0); }
      ripples.forEach((age, i) => { ripples[i] = age + dt; });
      while (ripples.length && ripples[0] >= BREATH) ripples.shift();
    }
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
