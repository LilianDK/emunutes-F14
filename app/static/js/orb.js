// Orbit während der Aufnahme: ein Ensō, der Zen-Kreis aus einem Pinselstrich. Er zeichnet sich beim Start einmal und atmet dann
// ruhig wie beim Meditieren. Mit der Stimme wird er etwas größer und heller. Hier stehen Atem und Ablauf, die Zeichnung steht
// in orb-shader.js.
import { FRAGMENT, VERTEX } from "./orb-shader.js";

const FPS = 30, FEWER = 12;                      // Bilder je Sekunde; weniger auf langsamen Geräten
const IN = 4, HOLD = 1, OUT = 6, REST = 1;      // Atemzug in Sekunden: ein, halten, aus, Pause
const DRAWING = 3.5;                            // Sekunden, in denen sich der Strich beim Start zeichnet
const SLOW = 1 / 18;                            // Sekunden je Bild: darüber wird gröber gezeichnet
const reducedMotion = matchMedia("(prefers-reduced-motion: reduce)");

const color = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).split(",").map((v) => parseFloat(v) / 255);
const ease = (x) => 0.5 - 0.5 * Math.cos(Math.PI * x);

/** 0 = ausgeatmet, 1 = eingeatmet; Übergänge ohne Kanten. */
export function breathing(seconds) {
  const t = seconds % (IN + HOLD + OUT + REST);
  if (t < IN) return ease(t / IN);
  if (t < IN + HOLD) return 1;
  if (t < IN + HOLD + OUT) return 1 - ease((t - IN - HOLD) / OUT);
  return 0;
}

/** Bereitet die Zeichnung auf der Grafikkarte vor; null, wenn der Browser das nicht kann. */
function prepare(canvas) {
  const gl = canvas.getContext("webgl", { alpha: true, premultipliedAlpha: true, antialias: false });
  if (!gl || gl.isContextLost()) return null;
  const program = gl.createProgram();
  for (const [type, source] of [[gl.VERTEX_SHADER, VERTEX], [gl.FRAGMENT_SHADER, FRAGMENT]]) {
    const shader = gl.createShader(type);
    gl.shaderSource(shader, source);
    gl.compileShader(shader);
    gl.attachShader(program, shader);
    gl.deleteShader(shader);
  }
  gl.bindAttribLocation(program, 0, "a");
  gl.linkProgram(program);
  if (!gl.getProgramParameter(program, gl.LINK_STATUS)) return null;
  gl.useProgram(program);
  const buffer = gl.createBuffer();
  gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);   // ein Dreieck deckt alles ab
  gl.enableVertexAttribArray(0);
  gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
  const at = (name) => gl.getUniformLocation(program, name);
  for (const [name, variable] of [["hot", "--orb-hot"], ["mid", "--orb-mid"], ["inkBlue", "--ink-blue"], ["inkViolet", "--ink-violet"],
    ["inkDeep", "--ink-deep"]]) gl.uniform3fv(at(name), color(variable));
  const places = Object.fromEntries(["center", "radius", "breath", "stroke", "voice", "dim", "time"].map((name) => [name, at(name)]));
  return {
    draw(values) {
      gl.viewport(0, 0, canvas.width, canvas.height);
      for (const [name, value] of Object.entries(values)) {
        if (Array.isArray(value)) gl.uniform2fv(places[name], value); else gl.uniform1f(places[name], value);
      }
      gl.drawArrays(gl.TRIANGLES, 0, 3);
    },
    free() { gl.deleteBuffer(buffer); gl.deleteProgram(program); },
  };
}

export function createOrb(canvas, getLevel, isPaused) {
  const painter = prepare(canvas);
  canvas.classList.toggle("plain", !painter);      // Ersatz ohne Grafikkarte: weicher Ring aus recorder.css
  let stroke = reducedMotion.matches ? 1 : 0;
  let voice = 0, clock = 0, last = 0, frame = 0, dim = 1, sharpness = 1, pace = 0, fps = FPS;

  function resize() {
    const ratio = Math.min(devicePixelRatio || 1, 1.5) * sharpness;
    canvas.width = Math.max(1, Math.round(canvas.clientWidth * ratio));
    canvas.height = Math.max(1, Math.round(canvas.clientHeight * ratio));
    draw();
  }

  function draw() {
    const breath = breathing(clock), { width, height } = canvas;
    const size = 0.5 * Math.min(width * 0.62, height * 0.5) * (1 + 0.12 * breath + 0.05 * voice);
    if (painter) painter.draw({ center: [width / 2, height * 0.58], radius: size, breath, stroke, voice, dim, time: clock });
    else canvas.style.opacity = (0.55 + 0.35 * breath + 0.1 * voice) * dim;
  }

  /** Auf langsamen Geräten erst gröber, dann seltener zeichnen, damit die Aufnahme Vorrang behält. */
  function adapt(dt) {
    pace = pace ? pace * 0.95 + dt * 0.05 : 1 / FPS;
    if (pace < SLOW || fps === FEWER) return;
    if (sharpness < 0.7) fps = FEWER;              // gröber würden die Borstenspuren zerfallen
    else sharpness *= 0.8;
    pace = 0;
    resize();
  }

  function step(now) {
    frame = requestAnimationFrame(step);
    if (now - last < 1000 / fps - 2) return;
    const dt = Math.min(0.1, (now - last) / 1000);
    last = now;
    const paused = isPaused();
    dim += ((paused ? 0.4 : 1) - dim) * 0.1;
    const level = getLevel();
    voice += (level - voice) * (level > voice ? 0.08 : 0.03);        // die Stimme schwingt nur sanft mit
    if (!paused) clock += dt;
    stroke = ease(Math.min(1, clock / DRAWING));
    draw();
    adapt(dt);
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
  return { stop() { cancelAnimationFrame(frame); clearInterval(still); observer.disconnect(); painter?.free(); } };
}
