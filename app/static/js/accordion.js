// Aufklappbare Abschnitte (Aufnahme, Kodierprofile). Der Zustand wird im Browser gemerkt.
import { settings } from "./dom.js";

const openHandlers = {};
const item = (name) => document.querySelector(`.acc-item[data-acc="${name}"]`);

/** Funktion registrieren, die beim Aufklappen eines Abschnitts läuft. */
export function onOpen(name, fn) { openHandlers[name] = fn; }

export function setOpen(name, open) {
  const el = item(name);
  if (!el) return;
  el.querySelector(".acc-head").setAttribute("aria-expanded", String(open));
  el.querySelector(".acc-body").hidden = !open;
  if (open) openHandlers[name]?.();
  settings.set("acc", { ...settings.get("acc", {}), [name]: open });
}

export function initAccordion() {
  document.querySelectorAll(".acc-item").forEach((el) => {
    const name = el.dataset.acc;
    el.querySelector(".acc-head").addEventListener("click", () => setOpen(name, el.querySelector(".acc-body").hidden));
  });
  Object.entries(settings.get("acc", {})).forEach(([name, open]) => setOpen(name, open));
}
