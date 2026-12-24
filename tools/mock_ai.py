"""Fake-Server für Whisper und LLM zum Testen ohne echte Modelle.

Start: uvicorn tools.mock_ai:app --port 11434
Dann WHISPER_BASE_URL=http://localhost:11434/v1, WHISPER_MODEL=mock-whisper,
     LLM_BASE_URL=http://localhost:11434/v1, LLM_MODEL=mock-llm.
MOCK_DELAY=3 verzögert jede Antwort um 3 Sekunden. Whisper liefert reihum feste Sätze, das LLM kodiert sie nach Stichwörtern.
MOCK_LLM=kaputt lässt das LLM mit einem Fehler antworten, um die Meldung im Mitschnitt zu sehen.
"""
import asyncio
import json
import os
import re

from fastapi import FastAPI, File, Form, Request, UploadFile
from fastapi.responses import JSONResponse

app = FastAPI()
DELAY = float(os.getenv("MOCK_DELAY", "0"))
_calls = 0

# (Satz, Kategorie, Paraphrase, Generalisierung)
SENTENCES = [
    ("Guten Morgen zusammen, heute geht es um den Umzug auf den neuen Server.", "information", "Thema ist der Umzug auf den neuen Server", "Serverumzug"),
    ("Der Server ist gestern geliefert worden, die Installation dauert etwa zwei Tage.", "information", "Der Server ist da, die Installation dauert zwei Tage", "Stand der Lieferung"),
    ("Dann ziehen wir am zwölften Januar um. Ja, so machen wir das.", "beschluss", "Der Umzug findet am 12. Januar statt", "Termin festgelegt"),
    ("Jana, schreibst du bitte bis Freitag die Ankündigung an alle Abteilungen?", "aufgabe", "Ankündigung an alle Abteilungen schreiben", "Information der Belegschaft"),
    ("Offen ist noch, wer an dem Wochenende in Bereitschaft ist.", "offene_frage", "Wer hat am Umzugswochenende Bereitschaft?", "Bereitschaft ungeklärt"),
    ("Die alten Festplatten werden zertifiziert vernichtet, das ist schon beauftragt.", "information", "Die Vernichtung der alten Festplatten ist beauftragt", "Entsorgung"),
]


@app.get("/v1/models")
def models():
    return {"data": [{"id": "mock-whisper"}, {"id": "mock-llm"}]}


@app.post("/v1/audio/transcriptions")
async def transcriptions(file: UploadFile = File(...), model: str = Form(...), response_format: str = Form("json")):
    global _calls
    await asyncio.sleep(DELAY)
    seconds = max(1.0, (file.size or 0) / 32000)
    count = max(1, round(seconds / 10))
    texts = [SENTENCES[(_calls + i) % len(SENTENCES)][0] for i in range(count)]
    _calls += count
    if response_format != "verbose_json":
        return {"text": " ".join(texts)}
    step = seconds / count
    return {"text": " ".join(texts), "segments": [
        {"start": i * step, "end": (i + 1) * step - 0.1, "text": " " + t, "avg_logprob": (-0.2, -0.25, -0.6)[(_calls + i) % 3], "no_speech_prob": 0.01}
        for i, t in enumerate(texts)]}


THEMES = ["Umzug auf den neuen Server", "Umzug auf den neuen Server", "Termin", "Ankündigung", "Bereitschaft am Wochenende", "Alte Festplatten"]


def _themes(user: str) -> dict:
    """Sätze nach fester Zuordnung zu Themen; „Termin“ geht im Umzug auf, sobald es „Ankündigung“ gibt."""
    known = {name: number for number, name in re.findall(r"^(T\d+) \| ([^|]+) \|", user, re.M)}
    old = {name: text for name, text in re.findall(r"^T\d+ \| ([^|]+) \| (.*)$", user, re.M)}
    codings, texts = [], {}
    for time, text in re.findall(r"\[(\d+:\d\d:\d\d)\] (.*)", user.split("ABSCHNITT:", 1)[1]):
        for (sentence, _, paraphrase, _), theme in zip(SENTENCES, THEMES):
            if sentence in text:
                theme = theme if theme in known or theme != "Termin" or "Ankündigung" not in known else THEMES[0]
                codings.append({"zeit": time, "zitat": sentence, "paraphrase": paraphrase, "thema": known.get(theme, theme)})
                before = texts.get(theme, old.get(theme, ""))
                texts[theme] = before if paraphrase in before else f"{before} {paraphrase.rstrip('?.')}.".strip()
    merge = {"Termin", "Ankündigung", THEMES[0]} <= set(known)
    return {"kodierungen": codings, "zusammenfassungen": [{"thema": known.get(t, t), "text": s} for t, s in texts.items()],
            "zusammenlegen": [{"themen": [known[THEMES[0]], known["Termin"]], "name": THEMES[0],
                               "text": f"{texts.get(THEMES[0], old[THEMES[0]])} {old['Termin']}"}] if merge else []}


def _codings(user: str, allowed: list[str]) -> list[dict]:
    section = user.split("ABSCHNITT:", 1)[1].split("ERSTE KODIERUNG", 1)[0]
    result = []
    for time, text in re.findall(r"\[(\d+:\d\d:\d\d)\] (.*)", section):
        for sentence, category, paraphrase, general in SENTENCES:
            if sentence in text:
                result.append({"zeit": time, "kategorie": category if category in allowed else allowed[-1], "zitat": sentence,
                               "paraphrase": paraphrase, "generalisierung": general,
                               "verantwortlich": "Jana" if "Jana" in sentence else None, "frist": "bis Freitag" if "Freitag" in sentence else None})
    return result


def _summaries(user: str, keys: list[str]) -> dict:
    """Bisheriger Text plus neue Paraphrasen, ohne Wiederholungen."""
    before, new = user.split("NEUE KODIERUNGEN", 1)
    result = {}
    for key in keys:
        old = re.search(rf"^{key}: (.*)$", before, re.M)
        texts = re.split(r"(?<=[.?]) (?=[A-ZÄÖÜ])", old[1]) if old else []
        texts += [row.split(" | ")[2].rstrip(".?") + "." for row in new.splitlines() if f" | {key} | " in row]
        result[key] = " ".join(dict.fromkeys(texts))
    return result


def _reduction(user: str, properties: dict) -> dict:
    rows = [line.split(" | ") for line in user.splitlines() if re.match(r"\d+ \| ", line)]
    groups: dict[tuple, dict] = {}
    for row in rows:
        entry = groups.setdefault((row[2], row[3]), {"text": row[3], "belege": [], "verantwortlich": None, "frist": None})
        entry["belege"].append(int(row[0]))
        for extra in row[4:]:
            name, value = extra.split(": ", 1)
            entry["verantwortlich" if name == "Wer" else "frist"] = value
    lists = properties.get("eintraege", {}).get("properties", {})
    topics = [e for (category, _), e in groups.items() if category not in lists]
    return {"titel": "Umzug des Servers", "zusammenfassung": "Die Runde hat den Umzug auf den neuen Server geplant. Der Server ist geliefert, "
            "der Umzug findet am 12. Januar statt. Offen ist die Bereitschaft am Wochenende.",
            "themen": [{"titel": "Neuer Server", "punkte": topics}] if topics else [],
            "eintraege": {key: [e for (category, _), e in groups.items() if category == key] for key in lists}, "geklaert": []}


@app.post("/v1/chat/completions")
async def chat(req: Request):
    await asyncio.sleep(DELAY)
    if os.getenv("MOCK_LLM") == "kaputt":
        return JSONResponse({"error": {"message": "Modell nicht geladen"}}, 503)
    body = await req.json()
    properties = body.get("response_format", {}).get("json_schema", {}).get("schema", {}).get("properties", {})
    user = body["messages"][-1]["content"]
    if "zusammenlegen" in properties:
        out = _themes(user)
    elif "kodierungen" in properties:
        out = {"kodierungen": _codings(user, properties["kodierungen"]["items"]["properties"]["kategorie"]["enum"])}
    elif "zusammenfassungen" in properties:
        out = {"zusammenfassungen": _summaries(user, list(properties["zusammenfassungen"]["properties"]))}
    else:
        out = _reduction(user, properties)
    tokens = sum(len(m["content"]) for m in body["messages"]) // 4
    return {"choices": [{"message": {"content": "```json\n" + json.dumps(out, ensure_ascii=False) + "\n```"}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": tokens, "completion_tokens": 200, "total_tokens": tokens + 200}}
