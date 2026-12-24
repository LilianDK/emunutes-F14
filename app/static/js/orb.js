// Orbit während der Aufnahme: drei ähnlich große, durchsichtige Schichten liegen leicht versetzt übereinander. Ist es still,
// atmen sie ruhig wie beim Meditieren, wabern und drehen sich langsam. Spricht jemand, pulsieren sie direkt mit der Lautstärke.
// In jeder Schicht zieht ein gemalter Nachthimmel mit Quellwolken vorbei (sky.js), darüber liegen ein Regenbogenschimmer und
// goldene Funkelsterne. Farben: css/theme.css, --orb-….
import { SKY, paintSky } from "./sky.js";

const FPS = 30;
const IN = 4, HOLD = 1, OUT = 6, REST = 1;      // Atemzug in Sekunden: ein, halten, aus, Pause
const DELAY = 0.30;                             // so viele Sekunden später atmet jeweils die nächstgrößere Form
const WOBBLE = 0.115, LAG = 0.65;               // Stärke des Waberns; so viele Sekunden folgt jede Form der vorigen
const RISE = 0.05, FALL = 0.26;                 // Sekunden: so schnell folgt der Puls der Stimme, so weich klingt er aus
const ECHO = 0.045;                             // so viele Sekunden später erreicht der Puls die jeweils nächste Schicht
const QUIET = 0.03;                             // Pegel darunter gilt als Stille (Raumrauschen)
const TURN = 26;                                // Sekunden für eine ganze Drehung des Gebildes
const GLIDE = 38;                               // Sekunden, in denen der Regenbogenstreif einmal hin und her wandert
const POINTS = 96;                              // Stützstellen je Umriss

// Himmelsfarbe, Größe, Abstand von der Mitte, Richtung, Deckkraft
const SHAPES = [
  { color: "--orb-1", size: 1.00, away: 0.075, angle: 2.8, solid: 0.62 },
  { color: "--orb-3", size: 0.97, away: 0.080, angle: 4.9, solid: 0.62 },
  { color: "--orb-2", size: 0.93, away: 0.080, angle: 0.7, solid: 0.84 },
];
// Regenbogenstreif: Stelle, Farbe, Stärke
const RAINBOW = [
  [0, [30, 60, 255], 0], [0.2, [30, 80, 255], 0.9], [0.36, [0, 190, 255], 0.9], [0.48, [40, 255, 150], 0.85],
  [0.58, [230, 230, 40], 0.85], [0.68, [255, 120, 30], 0.8], [0.8, [255, 50, 110], 0.5], [1, [150, 40, 255], 0],
];
// Funkelsterne: Winkel, Abstand von der Mitte, Größe, Tempo, mit Ring
const SPARKLES = [
  [0.5, 0.62, 0.085, 0.9, true], [2.2, 0.55, 0.06, 1.2, true], [3.9, 0.7, 0.075, 0.7, true], [5.3, 0.4, 0.04, 1.5, false],
  [1.3, 0.3, 0.035, 1.9, false], [3.1, 0.28, 0.03, 1.6, false], [4.6, 1.12, 0.05, 1.1, false], [0.0, 1.16, 0.035, 1.4, false],
  [2.7, 1.14, 0.04, 1.3, false], [1.7, 0.8, 0.03, 2.1, false],
];

const painted = [];                              // Himmel je Schicht, nur einmal gemalt
const reducedMotion = matchMedia("(prefers-reduced-motion: reduce)");
const ease = (x) => 0.5 - 0.5 * Math.cos(Math.PI * x);

/** 0 = ausgeatmet, 1 = eingeatmet; Übergänge ohne Kanten. */
export function breathing(seconds) {
  const t = Math.max(0, seconds) % (IN + HOLD + OUT + REST);
  if (t < IN) return ease(t / IN);
  if (t < IN + HOLD) return 1;
  if (t < IN + HOLD + OUT) return 1 - ease((t - IN - HOLD) / OUT);
  return 0;
}

/** Macht aus dem Pegel den Puls von 0 bis 1. Leise Mikrofone werden angehoben, gemessen am lautesten Ton der letzten Sekunden. */
function createPulse() {
  const past = [];
  let value = 0, loudest = 0.25, time = 0;
  return {
    listen(level, dt) {
      loudest = Math.max(level, 0.12, loudest * Math.exp(-dt / 8));
      const goal = Math.min(1, Math.max(0, level - QUIET) / (loudest - QUIET)) ** 0.8;
      value += (goal - value) * (1 - Math.exp(-dt / (goal > value ? RISE : FALL)));
      time += dt;
      past.unshift([time, value]);
      while (past.length > 1 && past[past.length - 1][0] < time - 0.5) past.pop();
    },
    /** Wert vor so vielen Sekunden */
    at(ago) { return (past.find(([then]) => then <= time - ago) || [0, 0])[1]; },
  };
}

export function createOrb(canvas, getLevel, isPaused) {
  const context = canvas.getContext("2d");
  const theme = getComputedStyle(document.documentElement);
  const color = (name) => theme.getPropertyValue(name).split(",").map(Number);
  const [light, peach, pink, lilac, far] = ["light", "peach", "pink", "lilac", "far"].map((name) => color(`--orb-cloud-${name}`));
  const gold = color("--orb-gold");
  const skies = SHAPES.map((shape, n) =>
    painted[n] ||= paintSky(color(shape.color), [[far, lilac, lilac], [peach, pink, lilac], [light, peach, pink]], 21 + n));
  const paint = ([red, green, blue], alpha) => `rgba(${red}, ${green}, ${blue}, ${alpha * dim})`;
  const pulse = createPulse();
  let clock = 0, last = 0, frame = 0, dim = 1;

  function resize() {
    const ratio = Math.min(devicePixelRatio || 1, 2);
    canvas.width = Math.max(1, Math.round(canvas.clientWidth * ratio));
    canvas.height = Math.max(1, Math.round(canvas.clientHeight * ratio));
    draw();
  }

  /** Umriss, der wabert wie in einer Lavalampe: runde Ausbuchtungen wandern um den Rand, werden größer und wieder kleiner.
      Alle Formen wabern gleich, nur leicht zeitversetzt (t), damit sie wie ein Körper aus Schichten wirken. */
  function outline(x, y, radius, wobble, ripple, t, spin) {
    const two = 0.60 + 0.25 * Math.sin(t * 0.43 + 1.9);
    const three = 0.42 + 0.22 * Math.sin(t * 0.57 + 4.1);
    const four = 0.12 + 0.08 * Math.sin(t * 0.71 + 2.7);
    const path = new Path2D();
    for (let i = 0; i < POINTS; i++) {
      const a = (i / POINTS) * 2 * Math.PI;
      const bump = two * Math.sin(2 * a + t * 0.80 + 2.1) + three * Math.sin(3 * a - t * 1.05 + 3.7)
        + four * Math.sin(4 * a + t * 0.90 + 1);
      const wave = Math.sin(5 * a - t * 3.1) * (0.6 + 0.4 * Math.sin(a + t * 1.3));       // kleine Wellen, nur beim Sprechen
      const r = radius * (1 + wobble * bump + ripple * wave);
      path.lineTo(x + Math.cos(a + spin) * r, y + Math.sin(a + spin) * r);
    }
    path.closePath();
    return path;
  }

  /** Weicher Schatten auf die Formen dahinter. Die Form selbst liegt außerhalb des Bildes, sichtbar ist nur ihr Schatten. */
  function shadow(form, unit, strength) {
    const aside = 2 * canvas.width;
    context.save();
    context.translate(-aside, 0);
    context.fillStyle = "#000";
    context.shadowColor = `rgba(6, 8, 44, ${0.55 * strength * dim})`;
    context.shadowBlur = unit * 0.16;
    context.shadowOffsetX = aside + unit * 0.035;
    context.shadowOffsetY = unit * 0.06;
    context.fill(form);
    context.restore();
  }

  /** Schräger Regenbogenstreif wie auf Glanzfolie. Er wandert langsam über den Himmel und leuchtet mit der Stimme auf. */
  function shimmer(form, x, y, radius, voice) {
    const across = Math.sin((clock / GLIDE) * 2 * Math.PI) * 0.55 * radius;
    const [dx, dy] = [0.62, 0.78];             // quer zum Streifen
    const at = (d) => [x + dx * (across + d * radius), y + dy * (across + d * radius)];
    const band = context.createLinearGradient(...at(-0.42), ...at(0.42));
    const strength = 0.5 + 0.25 * voice;
    RAINBOW.forEach(([place, tone, alpha]) => band.addColorStop(place, paint(tone, alpha * strength)));
    context.globalCompositeOperation = "screen";
    context.fillStyle = band;
    context.fill(form);
    context.globalCompositeOperation = "source-over";
  }

  /** Vierzackiger Stern, die größeren mit feinem unterbrochenem Ring. */
  function sparkle(x, y, size, alpha, ring) {
    const glow = context.createRadialGradient(x, y, 0, x, y, size * 1.5);
    glow.addColorStop(0, paint(gold, 0.55 * alpha));
    glow.addColorStop(1, paint(gold, 0));
    context.fillStyle = glow;
    context.fillRect(x - size * 1.5, y - size * 1.5, size * 3, size * 3);
    context.beginPath();
    for (let i = 0; i < 8; i++) {
      const a = (i / 8) * 2 * Math.PI, r = i % 2 ? size * 0.13 : size;
      context.lineTo(x + Math.cos(a) * r, y + Math.sin(a) * r);
    }
    context.fillStyle = paint([255, 250, 226], alpha);
    context.fill();
    if (!ring) return;
    context.strokeStyle = paint([255, 244, 210], 0.55 * alpha);
    context.lineWidth = Math.max(1, size * 0.05);
    for (let i = 0; i < 4; i++) {
      context.beginPath();
      context.arc(x, y, size * 1.55, (i + 0.14) * Math.PI / 2, (i + 0.86) * Math.PI / 2);
      context.stroke();
    }
  }

  function draw() {
    const { width, height } = canvas, unit = 0.51 * Math.min(width * 0.62, height * 0.5);
    context.clearRect(0, 0, width, height);
    const spin = (clock / TURN) * 2 * Math.PI;
    SHAPES.forEach(({ size, away, angle, solid }, n) => {
      const front = n === SHAPES.length - 1;
      const breath = breathing(clock - (SHAPES.length - 1 - n) * DELAY), turn = angle + spin;
      const near = 1 + 0.025 * Math.sin(turn);           // beim Drehen kommt jede Form etwas näher und weicht zurück
      const voice = pulse.at(n * ECHO);
      const radius = unit * size * near * (0.68 + 0.20 * breath + 0.24 * voice);
      const x = width / 2 + Math.cos(turn) * away * unit * (0.6 + 0.6 * breath);
      const y = height * 0.42 + Math.sin(turn) * away * unit * (0.6 + 0.6 * breath);

      // Himmel: zieht durch die Form wie über einen sich drehenden Planeten, jede Schicht etwas anders schnell
      const scale = (2.8 * radius) / SKY, drift = ((clock / TURN) * 0.5 + n * 0.31) * (1 + 0.12 * n) % 1;
      const form = outline(x, y, radius, WOBBLE * (1 + 0.5 * voice), 0.05 * voice, clock - n * LAG, spin);
      shadow(form, unit, solid);
      context.save();
      context.clip(form);
      context.globalAlpha = solid * dim;
      const wide = 2 * SKY * scale, left = x - drift * wide;
      for (let start = left - wide; start < x + 1.4 * radius; start += wide) {
        if (start + wide > x - 1.4 * radius) context.drawImage(skies[n], start, y - 1.4 * radius, wide, SKY * scale);
      }
      context.restore();
      if (front) shimmer(form, x, y, radius, voice);

      // Rundung: Licht von oben links, unten rechts im Schatten
      const body = context.createRadialGradient(x - radius * 0.42, y - radius * 0.48, radius * 0.05, x - radius * 0.12, y - radius * 0.14, radius * 1.22);
      body.addColorStop(0, paint([255, 246, 224], 0.2));
      body.addColorStop(0.5, paint([255, 246, 224], 0));
      body.addColorStop(0.72, paint([14, 14, 70], 0.06));
      body.addColorStop(1, paint([14, 14, 70], 0.6));
      context.fillStyle = body;
      context.fill(form);

      // Zarter heller Rand auf der Lichtseite
      const rim = context.createLinearGradient(x - radius * 0.7, y - radius * 0.75, x + radius * 0.5, y + radius * 0.55);
      rim.addColorStop(0, paint(light, 0.7));
      rim.addColorStop(0.55, paint(pink, 0.2));
      rim.addColorStop(1, paint(pink, 0));
      context.strokeStyle = rim;
      context.lineWidth = Math.max(1, unit * 0.007);
      context.stroke(form);

      if (!front) return;
      for (const [angle0, distance, big, tempo, ring] of SPARKLES) {
        const a = angle0 + spin * 0.4, blink = 0.5 + 0.5 * Math.sin(clock * tempo + angle0 * 5);
        sparkle(x + Math.cos(a) * distance * radius, y + Math.sin(a) * distance * radius,
          unit * big * (0.75 + 0.25 * blink + 0.35 * voice), 0.25 + 0.75 * blink, ring);
      }
    });
  }

  function step(now) {
    frame = requestAnimationFrame(step);
    if (now - last < 1000 / FPS - 2) return;
    const dt = Math.min(0.1, (now - last) / 1000);
    last = now;
    const paused = isPaused();
    dim += ((paused ? 0.45 : 1) - dim) * 0.1;
    pulse.listen(paused ? 0 : getLevel(), dt);
    if (!paused) clock += dt;
    draw();
  }

  /** Ohne Bewegung (Einstellung im Betriebssystem): stilles Bild, das nur bei Pause blasser wird. */
  function stepStill() {
    dim = isPaused() ? 0.45 : 1;
    draw();
  }

  if (reducedMotion.matches) clock = IN;
  const observer = new ResizeObserver(resize);
  observer.observe(canvas);
  resize();
  const still = reducedMotion.matches ? setInterval(stepStill, 1000) : null;
  if (!still) frame = requestAnimationFrame(step);
  return { stop() { cancelAnimationFrame(frame); clearInterval(still); observer.disconnect(); } };
}
