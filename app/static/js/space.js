// Himmel hinter der Aufnahme: dezent gemalte Wolken (sky.js) und drei Ebenen Sterne. Alles wird einmal gezeichnet, danach
// bewegt nur noch css/recorder.css die Ebenen. Farben und Stärke der Wolken stehen in css/theme.css.
import { randomizer } from "./brush.js";
import { paintSky } from "./sky.js";

const STARS = [[900, 0.5, 0.5], [130, 0.75, 0.65], [26, 1.1, 0.75]];     // je Ebene: Anzahl bei 1440 × 900, Größe, Helligkeit

/** Vierzackiger Stern. */
function star(context, x, y, size) {
  for (let i = 0; i < 8; i++) {
    const a = (i / 8) * 2 * Math.PI, r = i % 2 ? size * 0.16 : size;
    context.lineTo(x + Math.cos(a) * r, y + Math.sin(a) * r);
  }
  context.closePath();
}

function drawStars(canvas, [count, size, light], random) {
  const ratio = Math.min(devicePixelRatio || 1, 2);
  const w = canvas.width = Math.max(1, Math.round(canvas.clientWidth * ratio));
  const h = canvas.height = Math.max(1, Math.round(canvas.clientHeight * ratio));
  const context = canvas.getContext("2d"), area = (w * h) / (ratio * ratio) / (1440 * 900);
  for (let i = 0; i < count * area; i++) {
    const x = random() * w, y = random() * h, r = size * (0.6 + 0.8 * random() ** 3) * ratio;
    const tone = ["255,255,255", "200,225,255", "226,208,255"][Math.floor(random() * 3)], alpha = light * (0.4 + 0.6 * random());
    context.fillStyle = context.strokeStyle = `rgba(${tone},${alpha})`;
    context.beginPath();
    if (size > 1) star(context, x, y, r * 5);
    else context.arc(x, y, r, 0, 2 * Math.PI);
    context.fill();
    if (size > 1 && i % 4 === 0) {                // einige haben wie gezeichnet einen feinen, unterbrochenen Ring
      context.lineWidth = ratio;
      for (let part = 0; part < 4; part++) {
        context.beginPath();
        context.arc(x, y, r * 8, (part + 0.14) * Math.PI / 2, (part + 0.86) * Math.PI / 2);
        context.stroke();
      }
    }
  }
}

let resized = null;

/** Zeichnet den Himmel beim ersten Aufruf; bei neuer Fenstergröße werden nur die Sterne neu gesetzt. */
export function showSpace(box) {
  if (box.children.length) return;
  const [sky, ...layers] = Array.from({ length: 1 + STARS.length }, () => box.appendChild(document.createElement("canvas")));
  paintSky(sky);
  const stars = () => { if (box.clientWidth) layers.forEach((canvas, n) => drawStars(canvas, STARS[n], randomizer(n + 1))); };
  new ResizeObserver(() => { clearTimeout(resized); resized = setTimeout(stars, 150); }).observe(box);
  stars();
}
