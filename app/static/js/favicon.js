// Symbol im Browser-Tab: die Kugel aus img/favicon.svg atmet, solange aufgenommen wird, sonst steht sie still.
import { breathing } from "./orb.js";

const FRAME = 250;      // Millisekunden; verdeckte Tabs bremst der Browser auf etwa ein Bild je Sekunde
const link = document.getElementById("favicon");
const still = link.href;

export function breatheIcon(isPaused) {
  let timer = null, stopped = false;
  const begin = performance.now();
  fetch(still).then((r) => (r.ok ? r.text() : Promise.reject())).then((text) => {
    if (stopped || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const svg = new DOMParser().parseFromString(text, "image/svg+xml");
    const ball = svg.getElementById("ball"), writer = new XMLSerializer();
    let shown = "";
    timer = setInterval(() => {
      const breath = isPaused() ? 0 : breathing((performance.now() - begin) / 1000);
      const size = (0.72 + 0.28 * breath).toFixed(2);
      if (size + isPaused() === shown) return;
      shown = size + isPaused();
      ball.setAttribute("transform", `translate(32 32) scale(${size}) translate(-32 -32)`);
      ball.setAttribute("opacity", isPaused() ? 0.45 : 1);
      link.href = `data:image/svg+xml,${encodeURIComponent(writer.serializeToString(svg))}`;
    }, FRAME);
  }).catch(() => { /* dann bleibt das ruhige Symbol */ });
  return { stop() { stopped = true; clearInterval(timer); link.href = still; } };
}
