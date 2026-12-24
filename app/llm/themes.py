"""Induktive Themenbildung: Antwort des LLM in den bisherigen Stand der ersten Iteration einarbeiten.

Ein Thema ist {"key", "name", "text", "merged"}: text = kurze Zusammenfassung, merged = Schlüssel der Themen, die darin
aufgegangen sind. Schlüssel werden nie neu vergeben, damit schon angezeigte Kodierungen ihr Thema behalten.
"""
import re

from .answer import _dicts, _key, _text, find_quote, locate

MAX_NAME = 60
MAX_MERGE = 3        # mehr Themen auf einmal legt ein Modell nur aus Versehen zusammen
FALLBACK = "Weiteres"


def read_themes(data: dict, paragraphs: list[dict], themes: list[dict], codings: list[dict]) -> tuple[list[dict], list[dict]]:
    """Liefert Themen und Kodierungen im neuen Stand; die übergebenen Listen bleiben unverändert."""
    if not isinstance(data.get("kodierungen"), list):
        raise ValueError("die Liste der Kodierungen fehlt")
    themes = [{**t, "merged": list(t["merged"])} for t in themes]
    new = []
    for raw in _dicts(data["kodierungen"], "paraphrase"):
        quote, text = _text(raw.get("zitat")), _text(raw.get("paraphrase"))
        if not (text or quote):
            continue
        found = find_quote(quote, paragraphs)
        new.append({
            "kategorie": _theme(raw.get("thema"), themes)["key"], "zitat": quote, "paraphrase": text or quote,
            "generalisierung": "", "verantwortlich": "", "frist": "",
            "zeit": locate(raw.get("zeit"), paragraphs) if found is None else found, "belegt": found is not None,
        })
    codings = [*codings, *new]
    _summarize(data.get("zusammenfassungen"), themes, new)
    for raw in _dicts(data.get("zusammenlegen"), "name"):
        codings = _merge(raw, themes, codings)
    return themes, codings


def evidence(it: dict) -> list[dict]:
    """Themen mit Zahl der Textstellen und der jüngsten Textstelle als Beleg."""
    result = []
    for t in it.get("themes", []):
        own = [k for k in it["codings"] if k["kategorie"] == t["key"]]
        last = next((k for k in reversed(own) if k["belegt"]), {"zitat": "", "zeit": None})
        result.append({**t, "anzahl": len(own), "zitat": last["zitat"], "zeit": last["zeit"]})
    return result


def _find(value, themes: list[dict]) -> dict | None:
    """Thema nach Nummer ("T2", "T2 | Umzug") oder Name."""
    text = _text(value)
    number = re.match(r"[Tt](\d+)\b", text)
    if number:
        key = f"t{int(number[1])}"
        known = next((t for t in themes if key == t["key"] or key in t["merged"]), None)
        if known:
            return known
    name = _key(_name(text))
    return next((t for t in themes if name and _key(t["name"]) == name), None)


def _name(value) -> str:
    """Name ohne vorangestellte Nummer; Modelle schreiben gern "T4: Umzug" oder "neu: Umzug"."""
    text = re.sub(r"^(T\d+|neues thema|neu)\s*([:|–-]\s*|$)", "", _text(value), flags=re.I).strip(" „“\".")
    return text if len(text) <= MAX_NAME else text[:MAX_NAME].rsplit(" ", 1)[0] + " …"


def _theme(value, themes: list[dict]) -> dict:
    """Vorhandenes Thema oder ein neues."""
    known = _find(value, themes) or _find(_name(value) or FALLBACK, themes)
    if known:
        return known
    used = [int(key[1:]) for t in themes for key in (t["key"], *t["merged"])]
    themes.append({"key": f"t{max(used, default=0) + 1}", "name": _name(value) or FALLBACK, "text": "", "merged": []})
    return themes[-1]


def _summarize(given, themes: list[dict], new: list[dict]) -> None:
    texts = {}
    if isinstance(given, dict):   # manche Modelle liefern {"T1": "…"} statt einer Liste
        given = [{"thema": k, "text": v} for k, v in given.items()]
    for raw in _dicts(given, "text"):
        theme, text = _find(raw.get("thema"), themes), _text(raw.get("text"))
        if theme and text:
            texts[theme["key"]] = text
    for t in themes:
        own = [k["paraphrase"] for k in new if k["kategorie"] == t["key"]]
        # Hat das LLM die Zusammenfassung ausgelassen, stehen die Aussagen selbst da
        t["text"] = texts.get(t["key"]) or " ".join(filter(None, (t["text"], *(p if p.endswith((".", "!", "?")) else f"{p}." for p in own))))


def _merge(raw: dict, themes: list[dict], codings: list[dict]) -> list[dict]:
    names = raw.get("themen") if isinstance(raw.get("themen"), list) else []
    found = [t for t in themes if any(_find(n, themes) is t for n in names)]
    if not 2 <= len(found) <= MAX_MERGE:
        return codings
    first, rest = found[0], found[1:]
    first["name"] = _name(raw.get("name")) or first["name"]
    first["text"] = _text(raw.get("text")) or " ".join(filter(None, (t["text"] for t in found)))
    gone = {t["key"] for t in rest}
    for t in rest:
        first["merged"] += [t["key"], *t["merged"]]
        themes.remove(t)
    return [{**k, "kategorie": first["key"]} if k["kategorie"] in gone else k for k in codings]
