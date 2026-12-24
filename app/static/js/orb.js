// Orbit während der Aufnahme: drei ähnlich große, durchsichtige Schichten liegen leicht versetzt übereinander. Ist es still,
// atmen sie ruhig wie beim Meditieren, wabern und drehen sich langsam. Spricht jemand, pulsieren sie direkt mit der Lautstärke.
// Farben: css/theme.css, --orb-1 bis --orb-3.

const FPS = 30;
const IN = 4, HOLD = 1, OUT = 6, REST = 1;      // Atemzug in Sekunden: ein, halten, aus, Pause
const DELAY = 0.30;                             // so viele Sekunden später atmet jeweils die nächstgrößere Form
const WOBBLE = 0.115, LAG = 0.65;               // Stärke des Waberns; so viele Sekunden folgt jede Form der vorigen
const RISE = 0.05, FALL = 0.26;                 // Sekunden: so schnell folgt der Puls der Stimme, so weich klingt er aus
const ECHO = 0.045;                             // so viele Sekunden später erreicht der Puls die jeweils nächste Schicht
const QUIET = 0.03;                             // Pegel darunter gilt als Stille (Raumrauschen)
const TURN = 26;                                // Sekunden für eine ganze Drehung des Gebildes
const POINTS = 96;                              // Stützstellen je Umriss

// Farbe, Größe, Abstand von der Mitte, Richtung
const SHAPES = [
  { color: "--orb-1", size: 1.00, away: 0.075, angle: 2.8 },
  { color: "--orb-3", size: 0.97, away: 0.080, angle: 4.9 },
  { color: "--orb-2", size: 0.93, away: 0.080, angle: 0.7 },
];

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
  // Je Form drei Töne: beschienen, eigentliche Farbe, im Schatten
  const tones = SHAPES.map(({ color }) =>
    [`${color}-light`, color, `${color}-shade`].map((name) => theme.getPropertyValue(name).split(",").map(Number)));
  const ink = theme.getPropertyValue("--sky-line").split(",").map(Number);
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

  function draw() {
    const { width, height } = canvas, unit = 0.51 * Math.min(width * 0.62, height * 0.5);
    context.clearRect(0, 0, width, height);
    SHAPES.forEach(({ size, away, angle }, n) => {
      const breath = breathing(clock - (SHAPES.length - 1 - n) * DELAY);
      const spin = (clock / TURN) * 2 * Math.PI, turn = angle + spin;
      const near = 1 + 0.025 * Math.sin(turn);           // beim Drehen kommt jede Form etwas näher und weicht zurück
      const voice = pulse.at(n * ECHO);
      const radius = unit * size * near * (0.68 + 0.20 * breath + 0.24 * voice);
      const x = width / 2 + Math.cos(turn) * away * unit * (0.6 + 0.6 * breath);
      const y = height * 0.42 + Math.sin(turn) * away * unit * (0.6 + 0.6 * breath);
      const [light, base, shade] = tones[n];

      // Gezeichnet statt gerendert: Farbflächen mit weichem Übergang, Licht oben links, Schatten unten rechts
      const wobble = WOBBLE * (1 + 0.5 * voice), ripple = 0.05 * voice, t = clock - n * LAG;
      const area = (dx, dy, size, late = 0) => outline(x + dx * radius, y + dy * radius, radius * size, wobble, ripple, t - late, spin);
      const form = area(0, 0, 1);
      context.save();
      context.fillStyle = paint(shade, 0.62);
      context.shadowColor = `rgba(12, 6, 44, ${0.5 * dim})`;           // weicher Schatten auf die Formen dahinter
      context.shadowBlur = unit * 0.16;
      context.shadowOffsetX = unit * 0.035;
      context.shadowOffsetY = unit * 0.06;
      context.fill(form);
      context.shadowColor = "transparent";
      context.clip(form);
      for (const [tone, alpha, dx, dy, size, late] of [
        [base, 0.5, -0.10, -0.12, 0.97, 0.3], [base, 0.35, -0.17, -0.20, 0.84, 0.6],
        [light, 0.16, -0.22, -0.26, 0.66, 0.8], [light, 0.2, -0.28, -0.33, 0.47, 1.0], [light, 0.34, -0.34, -0.40, 0.27, 1.2],
      ]) {
        context.fillStyle = paint(tone, alpha);
        context.fill(area(dx, dy, size, late));
      }
      context.restore();

      // Tuschekontur: zwei leicht verschobene Umrisse, dazwischen schwillt die Linie an und ab wie bei einer Feder
      const line = new Path2D(form);
      line.addPath(area(-0.006, -0.008, 0.978, 0.05));
      context.fillStyle = paint(ink, 0.85);
      context.fill(line, "evenodd");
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
