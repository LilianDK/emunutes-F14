"""Export in offenen Formaten: HTML (lesbar, druckbar) und JSON (vollständiger Datensatz).

Ein weiteres Format braucht nur eine Funktion und einen Eintrag in FORMATS; Endpunkt und Dateiname ergeben sich daraus.
"""
import json
from datetime import date
from html import escape

import categories
import storage
import timecode

DISCLAIMER = "Automatisch aus einer Aufnahme erstellt. Bitte vor der Weitergabe prüfen."


class NotReady(Exception):
    pass


def filename(meeting: dict, ending: str) -> str:
    """Nur ASCII, damit der Name in jedem Header und Dateisystem funktioniert."""
    title = categories.slug(meeting["title"] or "Besprechung").replace("_", "-")
    return f"{meeting['date']}_{title}.{ending}"


# ---------- JSON ----------
def _portable(it: dict) -> dict:
    """Bei der ersten Iteration das Kategoriensystem des Profils weglassen, es wurde dort nicht verwendet."""
    if "themes" not in it:
        return it
    codings = [{k: v for k, v in c.items() if k not in ("generalisierung", "verantwortlich", "frist")} for c in it["codings"]]
    return {"number": it["number"], "created": it["created"], "llm_model": it["llm_model"], "method": "induktiv",
            "themes": it["themes"], "codings": codings}


def build_json(meeting: dict) -> str:
    """Alles, was die App zur Besprechung weiß. Zeiten in Sekunden, "belege" sind Nummern (ab 1) in der letzten Iteration.
    Die erste Iteration enthält "themes": induktiv gebildete Themen, auf deren "key" sich "kategorie" ihrer Kodierungen bezieht."""
    if not meeting["transcript"]:
        raise NotReady("Zu dieser Besprechung gibt es noch keine Rohfassung.")
    keys = ("title", "date", "participants", "terms", "language", "filename", "status", "whisper_model", "notes")
    data = {"format": "emunutes-F14", "format_version": 2, "exported": storage.now(),
            "meeting": {**{k: meeting[k] for k in keys}, "duration": storage.facts(meeting)["duration"]},
            "transcript": meeting["transcript"], "iterations": [_portable(it) for it in meeting["iterations"]], "minutes": meeting["minutes"]}
    return json.dumps(data, ensure_ascii=False, indent=2)


# ---------- HTML ----------
_STYLE = """
body { max-width: 60rem; margin: 2rem auto; padding: 0 1.25rem; font: 16px/1.55 system-ui, "Segoe UI", sans-serif; color: #0f1f38; }
h1 { margin-bottom: .25rem; line-height: 1.2; } h2 { margin-top: 2rem; border-bottom: 1px solid #dde4ee; padding-bottom: .25rem; }
h3 { margin-bottom: .25rem; } .facts, .note { color: #5b6b82; } .note { border-left: 3px solid #c58a00; padding-left: .75rem; }
ul { margin-top: .25rem; } a.t { font: .8em ui-monospace, Consolas, monospace; color: #1f5fbf; text-decoration: none; white-space: nowrap; }
table { width: 100%; border-collapse: collapse; font-size: .9rem; } th, td { text-align: left; vertical-align: top; padding: .45rem .5rem; border-bottom: 1px solid #dde4ee; }
th { color: #5b6b82; } q { color: #5b6b82; } .p { display: grid; grid-template-columns: 4.5rem 1fr; gap: .5rem; margin: .3rem 0; }
details { margin-top: 2rem; } summary { font-size: 1.3rem; font-weight: 600; cursor: pointer; } :target { background: #fff0cf; }
@media print { body { margin: 0; max-width: none; font-size: 11pt; } a.t { color: inherit; } tr, li { break-inside: avoid; } }
"""
# Zugeklappte Anhänge kämen nicht mit auf den Ausdruck
_SCRIPT = "addEventListener('beforeprint',()=>document.querySelectorAll('details').forEach(d=>{d.open=true}));" \
          "addEventListener('hashchange',()=>{const t=document.querySelector(location.hash);if(t){const d=t.closest('details');if(d)d.open=true;t.scrollIntoView()}})"


def _link(seconds: int | None) -> str:
    return "" if seconds is None else f' <a class="t" href="#t{int(seconds)}">{timecode.label(seconds)}</a>'


def _list(entries: list[dict]) -> str:
    return "<ul>" + "".join(f"<li>{escape(e['text'])}{_link(e['zeit'])}</li>" for e in entries) + "</ul>"


def _table(head: tuple, rows: list[tuple]) -> str:
    """Zellen sind fertiges HTML."""
    return ("<table><thead><tr>" + "".join(f"<th>{h}</th>" for h in head) + "</tr></thead><tbody>"
            + "".join("<tr>" + "".join(f"<td>{c}</td>" for c in row) + "</tr>" for row in rows) + "</tbody></table>")


def _minutes(m: dict) -> str:
    out = [f"<h2>Zusammenfassung</h2><p>{escape(m['zusammenfassung'])}</p>"]
    for part in m["listen"]:
        if not part["eintraege"]:
            continue
        out.append(f"<h2>{escape(part['titel'])}</h2>")
        if part["form"] == "aufgaben":
            out.append(_table(("Was", "Wer", "Bis wann"), [
                (escape(e["text"]) + _link(e["zeit"]), escape(e["verantwortlich"]) or "offen", escape(e["frist"]) or "offen")
                for e in part["eintraege"]]))
        else:
            out.append(_list(part["eintraege"]))
    if m["themen"]:
        out.append("<h2>Themen</h2>" + "".join(f"<h3>{escape(t['titel'])}</h3>{_list(t['punkte'])}" for t in m["themen"]))
    return "".join(out)


_UNPROVEN = " (nicht wörtlich in der Rohfassung)"


def _by_category(it: dict) -> str:
    """Zusammenfassung je Kategorie; Besprechungen aus Version 0.1.0 haben noch keine."""
    names = {c["key"]: c["name"] for c in it["profile"]["categories"]}
    return "".join(f"<h3>{escape(names.get(s['kategorie'], s['kategorie']))}</h3><p>{escape(s['text'])}</p>" for s in it.get("summaries", []))


def _themes(it: dict) -> str:
    """Induktiv gebildete Themen mit Zusammenfassung und allen Textstellen, aus denen sie entstanden sind."""
    out = []
    for t in it["themes"]:
        own = [k for k in it["codings"] if k["kategorie"] == t["key"]]
        out.append(f"<h3>{escape(t['name'])}</h3><p>{escape(t['text'])}</p><ul>" + "".join(
            f"<li>{escape(k['paraphrase'])}{_link(k['zeit'])}"
            + (f"<br><q>{escape(k['zitat'])}</q>" + ("" if k["belegt"] else _UNPROVEN) if k["zitat"] else "") + "</li>" for k in own) + "</ul>")
    return "".join(out)


def _iteration(it: dict) -> str:
    if "themes" in it:
        return (f"<details><summary>Themen, erste Iteration ({len(it['themes'])})</summary><p class='facts'>Induktiv aus dem Gespräch "
                f"gebildet, {len(it['codings'])} Textstellen · LLM: {escape(it['llm_model'])}</p>{_themes(it)}</details>")
    names = {c["key"]: c["name"] for c in it["profile"]["categories"]}
    rows = [(str(n), _link(k["zeit"]), escape(names.get(k["kategorie"], k["kategorie"])),
             f"<q>{escape(k['zitat'])}</q>" + ("" if k["belegt"] else _UNPROVEN),
             escape(k["paraphrase"]), escape(k["generalisierung"])) for n, k in enumerate(it["codings"], 1)]
    label = "erste Iteration" if it["number"] == 1 else "zweite Iteration"
    return (f"<details><summary>Kodierung, {label} ({len(rows)})</summary><p class='facts'>Kodierprofil: {escape(it['profile']['name'])} · "
            f"LLM: {escape(it['llm_model'])}</p>" + (_by_category(it) if it["number"] == 1 else "")
            + _table(("Nr.", "Stelle", "Kategorie", "Zitat", "Paraphrase", "Generalisierung"), rows) + "</details>")


def build_html(meeting: dict) -> str:
    """Eine einzelne Datei ohne Verweise nach außen; über den Browser als PDF druckbar."""
    if not meeting["minutes"]:
        raise NotReady("Zu dieser Besprechung gibt es noch kein Protokoll.")
    title = escape(meeting["title"] or "Besprechung")
    facts = [("Datum", date.fromisoformat(meeting["date"]).strftime("%d.%m.%Y")), ("Teilnehmende", meeting["participants"]),
             ("Dauer", timecode.label(storage.facts(meeting)["duration"]))]
    raw = "".join(f'<div class="p" id="t{int(p["start"])}"><span class="facts">{timecode.label(p["start"])}</span>'
                  f'<span>{escape(p["text"])}</span></div>' for p in meeting["transcript"])
    system = "".join(f"<li><strong>{escape(c['name'])}:</strong> {escape(c['definition'])}</li>"
                     for c in meeting["iterations"][-1]["profile"]["categories"])
    by_category = _by_category(meeting["iterations"][-1])
    return (f'<!doctype html>\n<html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
            f"<title>{title}</title><style>{_STYLE}</style></head><body><h1>{title}</h1>"
            f'<p class="facts">{" · ".join(f"{k}: {escape(v)}" for k, v in facts if v)}</p>'
            f'<p class="note">{DISCLAIMER}</p>' + "".join(f'<p class="note">{escape(n)}</p>' for n in meeting["notes"])
            + _minutes(meeting["minutes"]) + (f"<h2>Je Kategorie</h2>{by_category}" if by_category else "")
            + f"<details><summary>Kategoriensystem</summary><ul>{system}</ul></details>"
            + "".join(_iteration(it) for it in reversed(meeting["iterations"]))
            + f"<details><summary>Rohfassung</summary><p class='facts'>Whisper-Modell: {escape(meeting['whisper_model'] or '')}</p>{raw}</details>"
            + f"<script>{_SCRIPT}</script></body></html>\n")


FORMATS = {"html": (build_html, "text/html; charset=utf-8"), "json": (build_json, "application/json")}
