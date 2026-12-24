"""Was vom LLM zurückkommt: JSON lösen, Zitate am Transkript prüfen, Belege zuordnen, nichts Wichtiges verlieren."""
import json
import re

import timecode
from categories import QUESTION, heading


def parse_json(content: str) -> dict:
    """JSON-Objekt aus der Antwort lösen, auch mit Denk-Text, Code-Block oder Text drumherum."""
    content = re.sub(r"<think>.*?</think>", "", content or "", flags=re.S).strip()
    content = re.sub(r"^```(?:json)?\s*|\s*```$", "", content)
    try:
        data = json.loads(content)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", content, re.S)
        if not match:
            raise ValueError("kein JSON-Objekt")
        data = json.loads(match.group(0))
    if not isinstance(data, dict):
        raise ValueError("kein JSON-Objekt")
    return data


def _text(value) -> str:
    """Freitext; Modelle schreiben statt null gern "null", "unbekannt" oder "-"."""
    text = " ".join(str(value).split()) if isinstance(value, (str, int, float)) else ""
    return "" if text.lower() in {"null", "none", "unbekannt", "nicht genannt", "n/a", "-", "–"} else text


def read_overview(data: dict) -> dict:
    result = {"titel": _text(data.get("titel")), "zusammenfassung": _text(data.get("zusammenfassung"))}
    if not result["zusammenfassung"]:
        raise ValueError("die Zusammenfassung fehlt")
    return result


def _dicts(value, text_key: str) -> list[dict]:
    """Liste von Objekten; kleine Modelle liefern gern nur eine Liste von Texten."""
    entries = value if isinstance(value, list) else []
    return [{text_key: e} if isinstance(e, str) else e for e in entries if isinstance(e, (str, dict))]


# ---------- Kodierung ----------
def read_codings(data: dict, transcript: list[dict], categories: list[dict]) -> list[dict]:
    if not isinstance(data.get("kodierungen"), list):
        raise ValueError("die Liste der Kodierungen fehlt")
    keys = {_key(name): c["key"] for c in categories for name in (c["name"], c["key"])}
    fallback = next((c for c in categories if c["form"] == "themen"), categories[0])["key"]
    result = []
    for raw in _dicts(data["kodierungen"], "paraphrase"):
        quote, text = _text(raw.get("zitat")), _text(raw.get("paraphrase"))
        if not (text or quote):
            continue
        found = find_quote(quote, transcript)
        result.append({
            "kategorie": keys.get(_key(_text(raw.get("kategorie"))), fallback), "zitat": quote,
            "paraphrase": text or quote, "generalisierung": _text(raw.get("generalisierung")),
            "verantwortlich": _text(raw.get("verantwortlich")), "frist": _text(raw.get("frist")),
            "zeit": locate(raw.get("zeit"), transcript) if found is None else found,
            "belegt": found is not None,   # false: Das Zitat steht so nicht im Transkript
        })
    return result


def _key(name: str) -> str:
    return re.sub(r"[\s_\-]+", "", name).lower()


def _words(text: str) -> str:
    return " ".join(re.findall(r"\w+", text.lower()))


def find_quote(quote: str, transcript: list[dict]) -> int | None:
    """Beginn des Absatzes, in dem das Zitat wörtlich steht (auch über eine Absatzgrenze hinweg)."""
    wanted = _words(quote)
    if not wanted:
        return None
    for i, p in enumerate(transcript):
        own = _words(p["text"])
        if f" {wanted} " in f" {own} ":
            return int(p["start"])
        following = _words(transcript[i + 1]["text"]) if i + 1 < len(transcript) else ""
        if following and f" {wanted} " not in f" {following} " and f" {wanted} " in f" {own} {following} ":
            return int(p["start"])
    return None


def locate(value, transcript: list[dict]) -> int | None:
    """Zeitmarke der Antwort auf den Beginn des Absatzes setzen, in dem sie liegt. Erfundene Marken werden zu null."""
    seconds = timecode.parse(value)
    if seconds is None:
        return None
    for p in transcript:
        if int(p["start"]) <= seconds <= p["end"]:
            return int(p["start"])
    return None


# ---------- Zusammenfassung je Kategorie ----------
def read_summaries(data: dict, keys: list[str]) -> dict[str, str]:
    given = data.get("zusammenfassungen")
    texts = {k: _text(given.get(k)) for k in keys} if isinstance(given, dict) else {}
    if not any(texts.values()):
        raise ValueError("die Zusammenfassungen je Kategorie fehlen")
    return texts


# ---------- Reduktion ----------
def read_reduction(data: dict, codings: list[dict], numbers: list[int], categories: list[dict]) -> dict:
    """numbers: Nummern (ab 1) der Kodierungen, die in dieser Anfrage standen."""
    result = read_overview(data)

    def entry(raw: dict) -> dict | None:
        text = _text(raw.get("text"))
        given = raw.get("belege") if isinstance(raw.get("belege"), list) else []
        belege = sorted({n for n in given if type(n) is int and n in numbers})
        times = [t for n in belege if (t := codings[n - 1]["zeit"]) is not None]
        return {"text": text, "verantwortlich": _text(raw.get("verantwortlich")), "frist": _text(raw.get("frist")),
                "belege": belege, "zeit": min(times, default=None)} if text else None

    def entries(value) -> list[dict]:
        return [e for raw in _dicts(value, "text") if (e := entry(raw))]

    result["themen"] = []
    for raw in _dicts(data.get("themen"), "titel"):
        points = entries(raw.get("punkte"))
        if points or _text(raw.get("titel")):
            result["themen"].append({"titel": _text(raw.get("titel")) or "Weiteres", "punkte": points})
    given = data.get("eintraege") if isinstance(data.get("eintraege"), dict) else {}
    result["listen"] = [{"key": c["key"], "titel": heading(c), "form": c["form"], "eintraege": entries(given.get(c["key"]))}
                        for c in categories if c["form"] != "themen"]
    solved = data.get("geklaert") if isinstance(data.get("geklaert"), list) else []
    _add_missing(result, codings, numbers, solved)
    return result


def _add_missing(result: dict, codings: list[dict], numbers: list[int], solved: list) -> None:
    """Einträge, die das LLM bei der Reduktion vergessen hat, wieder aufnehmen. Bei Themen ist Kürzen dagegen erwünscht."""
    items = [e for part in result["listen"] for e in part["eintraege"]] + [p for t in result["themen"] for p in t["punkte"]]
    used = {n for i in items for n in i["belege"]}
    lists = {part["key"]: part["eintraege"] for part in result["listen"]}
    for n in numbers:
        c = codings[n - 1]
        if n in used or c["kategorie"] not in lists or (c["kategorie"] == QUESTION and n in solved):
            continue
        lists[c["kategorie"]].append({"text": c["paraphrase"], "verantwortlich": c["verantwortlich"], "frist": c["frist"],
                                      "belege": [n], "zeit": c["zeit"]})


def join(parts: list[dict], overview: dict) -> dict:
    """Mehrere Reduktionen (sehr lange Besprechungen) hintereinanderhängen."""
    lists = [{**first, "eintraege": [e for part in parts for e in part["listen"][i]["eintraege"]]}
             for i, first in enumerate(parts[0]["listen"])]
    return {**overview, "themen": [t for part in parts for t in part["themen"]], "listen": lists}
