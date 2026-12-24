// Darstellung einer Kodierung: Kategorie als farbige Marke, dazu immer der Name
import { esc } from "./dom.js";

const COLORS = 6;   // --cat-1 … --cat-6 in theme.css

export function categoryTag(profile, key) {
  const index = profile.categories.findIndex((c) => c.key === key);
  const name = profile.categories[index]?.name || key;
  return `<span class="cat" style="--cat: var(--cat-${(Math.max(index, 0) % COLORS) + 1})">${esc(name)}</span>`;
}

/** Zusatz bei Aufgaben: wer und bis wann. */
export const duty = (k) => [k.verantwortlich, k.frist].filter(Boolean).map(esc).join(", ");
