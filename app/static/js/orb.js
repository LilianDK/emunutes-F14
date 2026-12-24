// Orbit während der Aufnahme: mehrere ähnlich große, durchsichtige Formen liegen versetzt übereinander und atmen
// ruhig wie beim Meditieren. Die Umrisse wabern, mit der Stimme etwas stärker. Farben: css/theme.css, --orb-1 bis --orb-5.

const FPS = 30;
const IN = 4, HOLD = 1, OUT = 6, REST = 1;      // Atemzug in Sekunden: ein, halten, aus, Pause
const DELAY = 0.45;                             // so viele Sekunden später atmet jeweils die nächstgrößere Form
const POINTS = 96;                              // Stützstellen je Umriss

// Farbe, Größe, Abstand von der Mitte, Richtung, wie stark und wie schnell sie wabert
const SHAPES = [
  { color: "--orb-1", size: 1.00, away: 0.13, angle: 2.8, wobble: 0.110, pace: 1 },
  { color: "--orb-5", size: 0.96, away: 0.16, angle: 5.3, wobble: 0.120, pace: -0.85 },
  { color: "--orb-3", size: 0.92, away: 0.17, angle: 1.5, wobble: 0.115, pace: 1.2 },
  { color: "--orb-2", size: 0.87, away: 0.18, angle: 4.1, wobble: 0.130, pace: -1.1 },
  { color: "--orb-4", size: 0.82, away: 0.17, angle: 0.2, wobble: 0.125, pace: 0.9 },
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

export function createOrb(canvas, getLevel, isPaused) {
  const context = canvas.getContext("2d");
  const theme = getComputedStyle(document.documentElement);
  // Je Form drei Töne: beschienen, eigentliche Farbe, im Schatten
  const tones = SHAPES.map((shape) => {
    const base = theme.getPropertyValue(shape.color).split(",").map(Number);
    return [base.map((v) => v + (255 - v) * 0.32), base, base.map((v) => v * 0.52)];
  });
  const paint = ([red, green, blue], alpha) => `rgba(${red}, ${green}, ${blue}, ${alpha * dim})`;
  let voice = 0, clock = 0, last = 0, frame = 0, dim = 1;

  function resize() {
    const ratio = Math.min(devicePixelRatio || 1, 2);
    canvas.width = Math.max(1, Math.round(canvas.clientWidth * ratio));
    canvas.height = Math.max(1, Math.round(canvas.clientHeight * ratio));
    draw();
  }

  /** Umriss, der wabert wie in einer Lavalampe: runde Ausbuchtungen wandern um den Rand, werden größer und wieder kleiner. */
  function outline(x, y, radius, wobble, pace, seed) {
    const t = clock * pace;
    const two = 0.60 + 0.25 * Math.sin(t * 0.43 + seed * 1.9);
    const three = 0.42 + 0.22 * Math.sin(t * 0.57 + seed * 4.1);
    const four = 0.12 + 0.08 * Math.sin(t * 0.71 + seed * 2.7);
    context.beginPath();
    for (let i = 0; i < POINTS; i++) {
      const a = (i / POINTS) * 2 * Math.PI;
      const bump = two * Math.sin(2 * a + t * 0.80 + seed * 2.1) + three * Math.sin(3 * a - t * 1.05 + seed * 3.7)
        + four * Math.sin(4 * a + t * 0.90 + seed);
      const r = radius * (1 + wobble * bump);
      context.lineTo(x + Math.cos(a) * r, y + Math.sin(a) * r);
    }
    context.closePath();
  }

  function draw() {
    const { width, height } = canvas, unit = 0.47 * Math.min(width * 0.62, height * 0.5);
    context.clearRect(0, 0, width, height);
    SHAPES.forEach(({ size, away, angle, wobble, pace }, n) => {
      const breath = breathing(clock - (SHAPES.length - 1 - n) * DELAY);
      const turn = angle + clock * 0.05;
      const near = 1 + 0.05 * Math.sin(turn * 2 + n * 1.3);           // beim Drehen kommt jede Form etwas näher und weicht zurück
      const radius = unit * size * near * (0.70 + 0.27 * breath + 0.05 * voice);
      const x = width / 2 + Math.cos(turn) * away * unit * (0.6 + 0.6 * breath);
      const y = height * 0.42 + Math.sin(turn) * away * unit * (0.6 + 0.6 * breath);
      const [light, base, shade] = tones[n];

      // Körper: Licht von oben links, unten rechts im Schatten
      const body = context.createRadialGradient(x - radius * 0.42, y - radius * 0.48, radius * 0.05, x - radius * 0.12, y - radius * 0.14, radius * 1.22);
      body.addColorStop(0, paint(light, 0.42));
      body.addColorStop(0.5, paint(base, 0.32));
      body.addColorStop(0.8, paint(base, 0.36));
      body.addColorStop(1, paint(shade, 0.48));
      outline(x, y, radius, wobble * (1 + 0.7 * voice), pace, n + 1);
      context.fillStyle = body;
      context.shadowColor = `rgba(12, 6, 44, ${0.5 * dim})`;           // weicher Schatten auf die Formen dahinter
      context.shadowBlur = unit * 0.16;
      context.shadowOffsetX = unit * 0.035;
      context.shadowOffsetY = unit * 0.06;
      context.fill();
      context.shadowColor = "transparent";

      // Zarter heller Rand auf der Lichtseite
      const rim = context.createLinearGradient(x - radius * 0.7, y - radius * 0.75, x + radius * 0.5, y + radius * 0.55);
      rim.addColorStop(0, paint(light, 0.5));
      rim.addColorStop(0.55, paint(light, 0.12));
      rim.addColorStop(1, paint(light, 0));
      context.strokeStyle = rim;
      context.lineWidth = Math.max(1, unit * 0.007);
      context.stroke();
    });
  }

  function step(now) {
    frame = requestAnimationFrame(step);
    if (now - last < 1000 / FPS - 2) return;
    const dt = Math.min(0.1, (now - last) / 1000);
    last = now;
    const paused = isPaused();
    dim += ((paused ? 0.45 : 1) - dim) * 0.1;
    const level = getLevel();
    voice += (level - voice) * (level > voice ? 0.08 : 0.03);        // die Stimme schwingt nur sanft mit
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
