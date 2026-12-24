// Darstellung einer Kodierung: Kategorie als farbige Marke, dazu immer der Name
import { esc } from "./dom.js";

const COLORS = 6;   // --cat-1 … --cat-6 in theme.css

const tag = (name, index) => `<span class="cat" style="--cat: var(--cat-${(Math.max(index, 0) % COLORS) + 1})">${esc(name)}</span>`;

export function categoryTag(profile, key) {
  const index = profile.categories.findIndex((c) => c.key === key);
  return tag(profile.categories[index]?.name || key, index);
}

/** Induktives Thema. Die Farbe hängt am Schlüssel ("t3") und bleibt, auch wenn andere Themen zusammengelegt werden. */
export const themeTag = (theme) => tag(theme.name, Number(theme.key.slice(1)) - 1);

/** Marke einer Kodierung, je nachdem ob ihre Iteration mit Themen oder mit dem Kodierprofil entstanden ist. */
export function codingTag(iteration, key) {
  if (!iteration.themes) return categoryTag(iteration.profile, key);
  return themeTag(iteration.themes.find((t) => t.key === key) || { key, name: key });
}

/** Zusatz bei Aufgaben: wer und bis wann. */
export const duty = (k) => [k.verantwortlich, k.frist].filter(Boolean).map(esc).join(", ");
