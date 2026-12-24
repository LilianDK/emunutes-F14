// Orbit während der Aufnahme: eine leuchtende 3D-Kugel, die sich dreht und wie ein Herz schlägt, umkreist von zwei Bahnen.
// Sie wird mit der Stimme heller und größer. Farben: css/theme.css (--orb-…).

const FPS = 30;
const BEAT = 1.25;           // Sekunden je Herzschlag, knapp 50 in der Minute: ruhig
const RIPPLE = 2.2;          // so lange läuft ein Ring nach außen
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

// Zwei Bahnen um die Kugel: Radius (1 = Kugel), Kippung nach vorn und zur Seite, Tempo der Lichtpunkte darauf
const RINGS = [
  { r: 1.42, tilt: 1.22, roll: -0.32, speed: 0.5, tone: "hot", moons: 3 },
  { r: 1.78, tilt: 1.3, roll: 0.26, speed: -0.32, tone: "mid", moons: 4 },
];
const SURFACE = 520;         // Lichtpunkte auf der Kugel

/** Punkte gleichmäßig auf einer Kugel verteilt (Fibonacci-Spirale). */
function makeSurface() {
  return Array.from({ length: SURFACE }, (_, i) => {
    const y = 1 - (2 * (i + 0.5)) / SURFACE, ring = Math.sqrt(1 - y * y), a = i * 2.39996;
    return { x: Math.cos(a) * ring, y, z: Math.sin(a) * ring, hot: Math.sin(a * 0.5 + y * 5) > 0 };
  });
}

function makeDust() {
  return Array.from({ length: 60 }, () => ({
    a: rand(0, TAU), r: rand(0.75, 1.5), speed: rand(0.02, 0.06), bob: rand(0, TAU),
    size: Math.random() < 0.2 ? rand(28, 56) : rand(9, 20), light: rand(0.35, 0.8), hot: Math.random() < 0.5,
  }));
}

/** Herzschlag: kräftiger erster und leiserer zweiter Schlag, danach Ruhe. t = Sekunden seit Beginn des Schlags, Ergebnis 0 bis 1. */
function heartbeat(t) {
  const hit = (s) => (s <= 0 ? 0 : (s / 0.09) * Math.exp(1 - s / 0.09));   // schnell hoch, weich zurück
  return Math.min(1, hit(t) + 0.6 * hit(t - 0.3));
}

export function createOrb(canvas, getLevel, isPaused) {
  const ctx = canvas.getContext("2d");
  const tones = { hot: color("--orb-hot"), mid: color("--orb-mid"), deep: color("--orb-deep"), core: color("--orb-core"), dark: color("--orb-dark") };
  const lights = Object.fromEntries(Object.entries(tones).map(([name, rgb]) => [name, glow(rgb)]));
  const surface = makeSurface(), dust = makeDust();
  const ripples = [];
  let w = 0, h = 0, unit = 1, cx = 0, cy = 0, scale = 1;
  let voice = 0, clock = 0, beats = 0, last = 0, frame = 0, dim = 1;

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

  /** Punkt auf einer gekippten Bahn; z > 0 liegt vor der Kugel. */
  function onRing(ring, a, radius) {
    const x = Math.cos(a) * ring.r, flat = Math.sin(a) * ring.r;
    const y = flat * Math.cos(ring.tilt), z = flat * Math.sin(ring.tilt);
    const near = 1 + z * 0.12;                                       // vorn etwas größer
    return { x: cx + (x * Math.cos(ring.roll) - y * Math.sin(ring.roll)) * radius * near,
      y: cy + (x * Math.sin(ring.roll) + y * Math.cos(ring.roll)) * radius * near, z, near };
  }

  /** Hälfte der Bahnen hinter (front = false) oder vor der Kugel. */
  function drawRings(front, radius, power) {
    for (const ring of RINGS) {
      ctx.beginPath();
      for (let i = 0; i <= 60; i++) {
        const p = onRing(ring, (front ? 0 : Math.PI) + (i / 60) * Math.PI, radius);
        if (i) ctx.lineTo(p.x, p.y); else ctx.moveTo(p.x, p.y);
      }
      ctx.strokeStyle = `rgb(${tones[ring.tone]})`;
      for (const [width, light] of [[9, 0.12], [2.2, front ? 0.7 : 0.3]]) {   // breiter Schein unter der feinen Linie
        ctx.lineWidth = width * scale;
        ctx.globalAlpha = Math.min(1, light * power);
        ctx.stroke();
      }
      for (let m = 0; m < ring.moons; m++) {
        const p = onRing(ring, clock * ring.speed + (m * TAU) / ring.moons, radius);
        if (p.z > 0 !== front) continue;
        spot(lights[ring.tone], p.x, p.y, 46 * scale * p.near, (front ? 0.8 : 0.4) * power);
        spot(lights.core, p.x, p.y, 18 * scale * p.near, (front ? 1 : 0.5) * power);
      }
    }
  }

  function drawBall(radius, power, pulse) {
    // Körper: Licht von links oben, Schatten nach rechts unten. Das macht aus der Scheibe eine Kugel.
    const body = ctx.createRadialGradient(cx - radius * 0.38, cy - radius * 0.42, radius * 0.05, cx, cy, radius);
    for (const [at, tone] of [[0, "core"], [0.24, "hot"], [0.55, "mid"], [0.83, "deep"], [1, "dark"]]) body.addColorStop(at, `rgb(${tones[tone]})`);
    ctx.save();
    ctx.beginPath();
    ctx.arc(cx, cy, radius, 0, TAU);
    ctx.globalAlpha = 0.45 + 0.5 * dim;
    ctx.fillStyle = body;
    ctx.fill();
    ctx.clip();                                                      // alles Weitere bleibt auf der Kugel
    spot(lights.hot, cx + radius * 0.55, cy + radius * 0.75, radius * 1.3, 0.45 * power);   // Gegenlicht am unteren Rand
    spot(lights.core, cx - radius * 0.1, cy - radius * 0.05, radius * 2, 0.4 * pulse * power);   // von innen heller beim Schlag

    // Lichtpunkte drehen sich mit der Oberfläche; zum Rand hin werden sie kleiner und verschwinden dahinter
    const turn = clock * 0.35, lean = 0.35;
    for (const p of surface) {
      const x = p.x * Math.cos(turn) + p.z * Math.sin(turn), z0 = p.z * Math.cos(turn) - p.x * Math.sin(turn);
      const y = p.y * Math.cos(lean) - z0 * Math.sin(lean), z = p.y * Math.sin(lean) + z0 * Math.cos(lean);
      if (z < 0.02) continue;
      const wave = 0.6 + 0.4 * Math.sin(p.y * 6 + p.x * 4 - clock * 2);
      spot(p.hot ? lights.core : lights.hot, cx + x * radius * 0.985, cy + y * radius * 0.985, (4 + 9 * z) * scale * (1 + 0.5 * voice),
        (0.25 + 0.65 * z) * wave * power);
    }
    ctx.restore();
    spot(lights.core, cx - radius * 0.4, cy - radius * 0.46, radius * 0.62, 0.7 * power);    // weicher Glanz
  }

  function draw() {
    const pulse = heartbeat(clock % BEAT);
    const power = (0.8 + 0.2 * pulse + 0.25 * voice) * dim;
    const radius = 0.46 * unit * (1 + (0.15 * pulse + 0.08 * voice) * dim);
    // Normal übereinander statt aufaddiert: So bleiben die Farben zart und brennen nicht zu Weiß aus
    ctx.clearRect(0, 0, w, h);
    spot(lights.deep, cx, cy, unit * 2.8 + radius, 0.55 * power);
    spot(lights.mid, cx, cy, radius * (3.1 + 0.5 * pulse), (0.35 + 0.3 * pulse) * power);

    for (const d of dust) {
      const a = d.a + clock * d.speed, r = (d.r + 0.02 * Math.sin(clock * 0.8 + d.bob)) * unit;
      spot(d.hot ? lights.hot : lights.mid, cx + Math.cos(a) * r * 1.2, cy + Math.sin(a) * r * 0.85,
        d.size * scale, d.light * (0.75 + 0.25 * Math.sin(clock * 1.1 + d.bob)) * power * (d.size > 25 ? 0.5 : 1));
    }

    // Mit jedem Herzschlag löst sich ein weicher Ring von der Kugel
    for (const age of ripples) {
      const life = age / RIPPLE;
      ctx.globalAlpha = 0.4 * (1 - life) ** 2 * dim;
      ctx.strokeStyle = `rgb(${tones.hot})`;
      ctx.lineWidth = (3 + 14 * life) * scale;
      ctx.beginPath();
      ctx.arc(cx, cy, (0.48 + 0.6 * life) * unit, 0, TAU);
      ctx.stroke();
    }

    drawRings(false, radius, power);
    drawBall(radius, power, pulse);
    drawRings(true, radius, power);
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
      if (Math.floor(clock / BEAT) > beats) { beats = Math.floor(clock / BEAT); ripples.push(0); }
      ripples.forEach((age, i) => { ripples[i] = age + dt; });
      while (ripples.length && ripples[0] >= RIPPLE) ripples.shift();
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
