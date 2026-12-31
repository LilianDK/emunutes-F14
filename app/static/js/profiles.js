// Kodierprofile: auswählen, Kategorien und System-Prompt anpassen, eigene Profile anlegen
import { $, errorHtml, esc, settings } from "./dom.js";
import { api } from "./api.js";
import { showTranslations } from "./translations.js";

let profiles = [];
let forms = {};
let edited = "standard";   // Profil im Bearbeitungsbereich
let categories = [];       // Kategorien im Formular
let dirty = false;
let language = "de";       // Sprache der Texte im Formular: Umschalten ändert ungespeicherte Eingaben nicht

const byId = (id) => profiles.find((p) => p.id === id);
export const allProfiles = () => profiles;

export const profileOptions = (current) => profiles.map((p) =>
  `<option value="${p.id}" ${p.id === current ? "selected" : ""}>${esc(p.name)}</option>`).join("");

const FIELDS = [
  ["name", "Name", "input", 40, "z. B. Risiko"],
  ["definition", "Definition", "textarea", 500, "Welche Aussagen gehören dazu?"],
  ["example", "Ankerbeispiel", "textarea", 500, "Typische Textstelle"],
  ["rule", "Kodierregel", "textarea", 500, "Wann zählt eine Stelle dazu, wann nicht?"],
];

function categoryHtml(c, i) {
  const control = ([key, label, kind, max, hint]) => {
    const attributes = `class="input" data-field="${key}" maxlength="${max}" placeholder="${hint}"`;
    const field = kind === "input" ? `<input ${attributes} value="${esc(c[key])}">` : `<textarea ${attributes} rows="2">${esc(c[key])}</textarea>`;
    return `<label class="cat-${key}"><span class="field-name">${label}</span>${field}</label>`;
  };
  const form = `<label class="cat-form"><span class="field-name">Im Protokoll</span><select class="input" data-field="form">${Object.entries(forms).map(([k, v]) =>
    `<option value="${k}" ${k === c.form ? "selected" : ""}>${esc(v)}</option>`).join("")}</select></label>`;
  const [name, ...rest] = FIELDS.map(control);
  return `<fieldset class="category" data-index="${i}"><legend class="sr">Kategorie ${i + 1}</legend>${name}${form}
    <button class="icon" type="button" data-remove="${i}" title="Kategorie entfernen" aria-label="Kategorie ${esc(c.name) || i + 1} entfernen">✕</button>${rest.join("")}</fieldset>`;
}

const message = (html) => { $("profile-msg").innerHTML = html; };

function renderCategories() { $("category-list").innerHTML = categories.map(categoryHtml).join(""); }

function renderForm() {
  const p = byId(edited);
  dirty = false;
  $("p-select").innerHTML = profileOptions(edited);
  $("p-name").value = p.name;
  $("p-description").value = p.description;
  $("p-prompt").value = p.system_prompt;
  categories = structuredClone(p.categories);
  renderCategories();
  $("p-remove").hidden = p.state === "template";
  $("p-remove").textContent = p.state === "own" ? "Profil löschen" : "Auf Vorlage zurücksetzen";
  $("p-language").textContent = language === "en"
    ? "Die Texte dieses Formulars sind englisch. Was Sie ändern, wird ins Deutsche übersetzt und ersetzt dort die bisherige Fassung."
    : "Die Texte dieses Formulars sind deutsch. Was Sie ändern, wird ins Englische übersetzt und ersetzt dort die bisherige Fassung.";
  showTranslations($("p-translations"), () => api.getTranslations(p.id));
}

function renderSelect(wanted) {
  const id = byId(wanted) ? wanted : "standard";
  $("m-profile").innerHTML = profileOptions(id);
  $("profile-current").textContent = byId(id).name;
  $("profile-hint").textContent = byId(id).description;
}

async function reload(selected = $("m-profile").value) {
  language = Lang.current;
  ({ profiles, forms } = await api.getProfiles(language));
  if (!byId(edited)) edited = "standard";
  renderSelect(selected);
  renderForm();
}

function read() {
  return { name: $("p-name").value, description: $("p-description").value, system_prompt: $("p-prompt").value, categories };
}

function invalid(p) {
  if (!p.name.trim()) return "Bitte dem Profil einen Namen geben.";
  if (!p.categories.length) return "Ein Profil braucht mindestens eine Kategorie.";
  if (p.categories.some((c) => !c.name.trim() || !c.definition.trim())) return "Jede Kategorie braucht einen Namen und eine Definition.";
  return "";
}

async function save(asNew) {
  const p = read();
  const problem = invalid(p);
  if (problem) { message(errorHtml(problem)); return; }
  try {
    if (asNew) p.categories = p.categories.map((c) => ({ ...c }));
    const saved = asNew ? await api.createProfile(p, language) : await api.updateProfile(edited, p, language);
    edited = saved.id;
    await reload(asNew ? saved.id : undefined);
    if (asNew) settings.set("profile", saved.id);
    message(`<span class="status-ok">${asNew ? "Profil angelegt und für neue Besprechungen ausgewählt." : "Gespeichert."}</span>`);
  } catch (err) { message(errorHtml(err.message)); }
}

async function remove(e) {
  const button = e.currentTarget;
  if (!button.dataset.sure) {   // zweiter Klick bestätigt
    const text = Lang.source(button);   // deutsch, auch wenn gerade der englische Text dasteht
    button.dataset.sure = "1";
    button.textContent = "Wirklich?";
    setTimeout(() => { delete button.dataset.sure; if (Lang.source(button) === "Wirklich?") button.textContent = text; }, 4000);
    return;
  }
  delete button.dataset.sure;
  try {
    await api.deleteProfile(edited);
    await reload();
    message('<span class="status-ok">Erledigt.</span>');
  } catch (err) { message(errorHtml(err.message)); }
}

export async function initProfiles() {
  $("m-profile").addEventListener("change", (e) => {
    settings.set("profile", e.target.value);
    renderSelect(e.target.value);
    if (!dirty) { edited = e.target.value; renderForm(); message(""); }
  });
  $("p-select").addEventListener("change", (e) => {
    if (dirty) {   // nichts stillschweigend verwerfen
      e.target.value = edited;
      message(errorHtml("Es gibt ungespeicherte Änderungen. Bitte erst speichern oder verwerfen."));
      return;
    }
    edited = e.target.value;
    renderForm();
    message("");
  });
  $("profile-form").addEventListener("input", (e) => {
    if (e.target === $("p-select")) return;
    dirty = true;
    message("");
    const box = e.target.closest("[data-index]");
    if (box) categories[box.dataset.index][e.target.dataset.field] = e.target.value;
  });
  $("category-list").addEventListener("click", (e) => {
    const index = e.target.dataset.remove;
    if (index === undefined) return;
    categories.splice(index, 1);
    dirty = true;
    renderCategories();
  });
  $("category-add").addEventListener("click", () => {
    categories.push({ key: "", name: "", form: "liste", definition: "", example: "", rule: "" });
    dirty = true;
    renderCategories();
    $("category-list").lastElementChild.querySelector("input").focus();
  });
  $("p-save").addEventListener("click", () => save(false));
  $("p-save-new").addEventListener("click", () => save(true));
  $("p-cancel").addEventListener("click", () => { renderForm(); message(""); });
  $("p-remove").addEventListener("click", remove);
  document.addEventListener("lang:change", () => { if (!dirty) reload().catch((err) => message(errorHtml(err.message))); });
  try {
    edited = settings.get("profile") || "standard";
    await reload(edited);
  } catch (err) { message(errorHtml(err.message)); }
}
