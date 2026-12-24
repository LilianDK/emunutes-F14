"""Transkription eines Abschnitts über die OpenAI-kompatible Schnittstelle /v1/audio/transcriptions."""
import re

import config
import gate
from connection import Connection

# Sätze, die Whisper bei Stille oder Musik gern erfindet (aus Untertiteln in den Trainingsdaten)
_INVENTED = re.compile(
    r"^\W*(untertitel(ung)?\b.*(amara\.org|zdf|ard|swr|wdr|funk|br\b|ndr|orf|stephanie geiges).*"
    r"|vielen dank für'?s? ?(das )?zuschauen\W*|thanks for watching\W*|subtitles by .*|copyright wdr.*)$", re.I)
MAX_REPEATS = 2  # so oft darf derselbe Satz direkt hintereinander stehen, mehr ist eine Whisper-Schleife


async def transcribe(client, c: Connection, audio: bytes, start: float, duration: float, language: str,
                     prompt: str) -> tuple[list[dict], str | None]:
    """Liefert ([{"start", "end", "text"}], Erkennungsqualität). Zeiten in Sekunden ab Beginn der ganzen Aufnahme."""
    data = {"model": c.model, "response_format": "verbose_json", "temperature": "0"}
    if language:
        data["language"] = language
    if prompt:
        data["prompt"] = prompt

    async def post():
        async with gate.whisper:
            return await client.post(f"{c.base_url}/audio/transcriptions", headers=c.headers(), data=data,
                                     files={"file": ("abschnitt.wav", audio, "audio/wav")}, timeout=config.WHISPER_TIMEOUT)

    r = await post()
    if r.status_code in (400, 422):
        # Server ohne verbose_json: nur Text, die Zeitmarken gelten dann für den ganzen Abschnitt
        data["response_format"] = "json"
        r = await post()
    r.raise_for_status()
    segments = _segments(r.json(), duration)
    return clean(segments, start), quality(segments)


def quality(segments: list[dict]) -> str | None:
    """Wie sicher sich Whisper beim Text war, aus der mittleren logarithmischen Wahrscheinlichkeit. Die Grenzen sind
    Erfahrungswerte; unter -1 verwirft Whisper seinen Text selbst. None: Der Server liefert den Wert nicht."""
    values = [s["avg_logprob"] for s in segments if s.get("avg_logprob") is not None and (s.get("text") or "").strip()]
    if not values:
        return None
    mean = sum(values) / len(values)
    return "gut" if mean > -0.4 else "mittel" if mean > -0.8 else "schwach"


def _segments(body: dict, duration: float) -> list[dict]:
    if not isinstance(body, dict) or not ("text" in body or "segments" in body):
        raise ValueError("kein Transkript in der Antwort")
    return body.get("segments") or [{"start": 0, "end": duration, "text": body.get("text") or ""}]


def clean(segments: list[dict], offset: float) -> list[dict]:
    """Leere, erfundene und in Schleife wiederholte Segmente entfernen, Zeiten auf die ganze Aufnahme beziehen."""
    result, repeats = [], 0
    for s in segments:
        text = (s.get("text") or "").strip()
        if not text or _INVENTED.match(text) or _is_silence(s):
            continue
        repeats = repeats + 1 if result and result[-1]["text"] == text else 1
        if repeats > MAX_REPEATS:
            continue
        result.append({"start": round(offset + float(s.get("start") or 0), 2),
                       "end": round(offset + float(s.get("end") or 0), 2), "text": text})
    return result


def _is_silence(s: dict) -> bool:
    """Gleiche Grenzwerte wie in Whisper selbst: wahrscheinlich keine Sprache und zugleich unsicherer Text."""
    no_speech, logprob = s.get("no_speech_prob"), s.get("avg_logprob")
    return no_speech is not None and logprob is not None and no_speech > 0.6 and logprob < -1.0
