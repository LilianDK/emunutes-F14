/* Sprache der Oberfläche, je Browser gemerkt. Im Code steht Deutsch, die englischen Texte stehen in lang-en.js.
   Ein Beobachter setzt sie ein, sobald ein Text auf der Seite erscheint. Deshalb gilt der Umschalter auch für Meldungen des Servers
   und ohne Neuladen: Wer gerade ein Formular ausfüllt, verliert nichts.
   Platzhalter in lang-en.js: {n}, {n2} nur Zahlen · {t}, {t2} werden selbst übersetzt · alle anderen bleiben, wie sie sind.
   Inhalte der Nutzer mit translate="no" kennzeichnen, dann bleiben sie auch bei zufällig gleichem Wortlaut unverändert.
   Diese Datei ist in allen Anwendungen gleich. Aus dem script-Element kommen der Name des Speichers (data-key) und,
   wenn nur ein Teil der Seite übersetzt wird, dessen Selektor (data-root). */
(() => {
  "use strict";
  const { key: KEY, root: PART } = document.currentScript.dataset, WORDS = window.LANG_EN || {};
  const ATTRIBUTES = ["title", "aria-label", "placeholder", "alt", "label", "data-tip"];
  const SKIP = 'script,style,textarea,[translate="no"],[contenteditable]:not([contenteditable="false"])';
  const LONGEST = 700;   // längere Texte sind Inhalte, dafür lohnt kein Mustervergleich

  let language = "de";
  try { if (localStorage.getItem(KEY) === "en") language = "en"; } catch { /* ohne Speicher gilt Deutsch */ }

  // ---------- Übersetzen ----------
  const escape = s => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const kind = name => /^n\d*$/.test(name) ? "number" : /^t\d*$/.test(name) ? "text" : "as-is";
  const patterns = Object.keys(WORDS).filter(k => /\{\w+\}/.test(k))
    .sort((a, b) => b.replace(/\{\w+\}/g, "").length - a.replace(/\{\w+\}/g, "").length)
    .map(key => ({
      key,
      names: key.match(/\{\w+\}/g).map(x => x.slice(1, -1)),
      re: new RegExp(`^${key.split(/(\{\w+\})/).map(p => /^\{\w+\}$/.test(p) ? (kind(p.slice(1, -1)) === "number" ? "([\\d.,:]+)" : "(.+?)") : escape(p)).join("")}$`),
    }));
  const known = new Map();
  function lookUp(text) {
    if (Object.hasOwn(WORDS, text)) return WORDS[text];
    if (text.length > LONGEST) return null;
    for (const { key, names, re } of patterns) {
      const m = re.exec(text);
      if (m) return WORDS[key].replace(/\{(\w+)\}/g, (_, name) => {
        const value = m[names.indexOf(name) + 1];
        return kind(name) === "text" ? english(value) : value;
      });
    }
    return text.includes(" · ") ? text.split(" · ").map(english).join(" · ") : null;   // Aufzählungen wie „Auftraggeber · Abgabe 1.2.“
  }
  /** Englische Fassung eines deutschen Textes, sonst der Text selbst. Leerraum am Rand bleibt stehen. */
  function english(text) {
    const core = text.trim().replace(/\s+/g, " ");
    if (!core || !/\p{L}/u.test(core)) return text;
    if (!known.has(core)) { if (known.size > 5000) known.clear(); known.set(core, lookUp(core)); }
    const found = known.get(core);
    return found == null ? text : text.match(/^\s*/)[0] + found + text.match(/\s*$/)[0];
  }

  // ---------- Seite ----------
  const root = () => PART ? document.querySelector(PART) : document.documentElement;   // null, solange die Seite noch lädt
  const texts = new WeakMap(), attributes = new WeakMap();   // Knoten -> { de, en }, damit Deutsch wieder herstellbar ist
  function putText(node) {
    const parent = node.parentElement, before = texts.get(node);
    if (!parent || before?.en === node.data) return;
    if (parent.closest(SKIP)) return;
    const de = node.data, en = english(de);
    if (en === de) { texts.delete(node); return; }
    // Eine Auswahl ohne eigenen Wert liefert ihren Text. Der muss deutsch bleiben, der Server kennt nur ihn
    if (parent.nodeName === "OPTION" && !parent.hasAttribute("value")) parent.setAttribute("value", parent.value);
    texts.set(node, { de, en });
    node.data = en;
  }
  function putAttribute(element, name) {
    const de = element.getAttribute(name), all = attributes.get(element) || {};
    if (de == null || all[name]?.en === de || element.closest('[translate="no"]')) return;
    const en = english(de);
    if (en === de) { delete all[name]; return; }
    attributes.set(element, { ...all, [name]: { de, en } });
    element.setAttribute(name, en);
  }
  function each(root, onText, onElement) {
    if (root.nodeType === Node.TEXT_NODE) return onText(root);
    if (root.nodeType !== Node.ELEMENT_NODE) return;
    const walk = document.createTreeWalker(root, NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT);
    for (let n = root; n; n = walk.nextNode()) if (n.nodeType === Node.TEXT_NODE) onText(n); else onElement(n);
  }
  const put = root => each(root, putText, el => { for (const a of ATTRIBUTES) if (el.hasAttribute(a)) putAttribute(el, a); });
  const restore = () => each(root(),
    n => { const t = texts.get(n); if (t?.en === n.data) n.data = t.de; texts.delete(n); },
    el => { for (const [a, t] of Object.entries(attributes.get(el) || {})) if (el.getAttribute(a) === t.en) el.setAttribute(a, t.de); attributes.delete(el); });

  const observer = new MutationObserver(list => {
    for (const m of list) {
      if (m.type === "childList") m.addedNodes.forEach(put);
      else if (m.type === "characterData") putText(m.target);
      else putAttribute(m.target, m.attributeName);
    }
  });
  const watch = () => observer.observe(root(), { subtree: true, childList: true, characterData: true, attributes: true, attributeFilter: ATTRIBUTES });

  function start() { if (root()) { put(root()); watch(); } }

  // Rückfragen des Browsers stehen nicht auf der Seite
  for (const name of ["alert", "confirm", "prompt"]) {
    const ask = window[name].bind(window);
    window[name] = (text, ...rest) => ask(language === "en" ? english(String(text ?? "")) : text, ...rest);
  }

  // ---------- Umschalter: <button data-lang-switch translate="no"> ----------
  function draw() {
    document.documentElement.lang = language;
    if (PART) root().lang = language;
    for (const b of document.querySelectorAll("[data-lang-switch]")) {
      const label = language === "de" ? "Switch to English" : "Auf Deutsch umschalten";
      b.textContent = language === "de" ? "EN" : "DE";
      b.lang = language === "de" ? "en" : "de";
      b.title = label;
      b.setAttribute("aria-label", label);
    }
  }
  function use(next) {
    language = next;
    try { localStorage.setItem(KEY, next); } catch { /* gilt dann nur bis zum Neuladen */ }
    observer.disconnect();
    if (next === "en") start(); else restore();
    draw();
    document.dispatchEvent(new Event("lang:change"));
  }
  document.addEventListener("click", e => { if (e.target.closest?.("[data-lang-switch]")) use(language === "de" ? "en" : "de"); });
  document.addEventListener("DOMContentLoaded", () => { if (PART && language === "en") start(); draw(); });
  if (!PART && language === "en") { document.documentElement.lang = "en"; start(); }

  window.Lang = {
    get current() { return language; },
    /** Umschalten aus dem Code, sonst übernimmt das der Knopf: "de" oder "en" */
    use: next => { if (next !== language) use(next); },
    /** Schreibweise von Zahlen und Zeiten */
    get locale() { return language === "en" ? "en-GB" : "de-DE"; },
    /** Der deutsche Text eines Elements, auch wenn gerade der englische dasteht */
    source: el => [...el.childNodes].map(n => texts.get(n)?.en === n.data ? texts.get(n)?.de ?? n.textContent : n.textContent).join(""),
    t: text => language === "en" ? english(text) : text,
  };
})();
