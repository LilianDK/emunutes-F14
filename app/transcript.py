"""Transkript: kurze Whisper-Segmente zu Absätzen verbinden und für das LLM in Abschnitte teilen."""
import re

import timecode

PAUSE = 2.0            # Sekunden Stille, die einen neuen Absatz beginnen
TARGET_SECONDS = 25    # ab dieser Länge endet der Absatz am nächsten Satzende
MAX_SECONDS = 60


def paragraphs(segments: list[dict]) -> list[dict]:
    result: list[dict] = []
    for s in segments:
        last = result[-1] if result else None
        if last and s["start"] - last["end"] < PAUSE and not _full(last):
            last["text"] += " " + s["text"]
            last["end"] = max(last["end"], s["end"])
        else:
            result.append(dict(s))
    return result


def _full(p: dict) -> bool:
    length = p["end"] - p["start"]
    return length >= MAX_SECONDS or (length >= TARGET_SECONDS and re.search(r"[.!?…]$", p["text"]) is not None)


def as_text(transcript: list[dict]) -> str:
    return "\n".join(f"[{timecode.label(p['start'])}] {p['text']}" for p in transcript)


def sections(transcript: list[dict], max_chars: int) -> list[list[dict]]:
    """Abschnitte mit höchstens max_chars Zeichen, geschnitten zwischen Absätzen. Überlange Absätze werden geteilt (Whisper-Server
    ohne Zeitmarken liefern nur einen Absatz je Abschnitt der Aufnahme)."""
    result, size = [], 0
    for p in transcript:
        room = max(max_chars - 12, 1)   # Platz für die Zeitmarke
        for i in range(0, len(p["text"]), room):
            piece = {**p, "text": p["text"][i:i + room]}
            length = len(piece["text"]) + 12
            if not result or size + length > max_chars:
                result.append([])
                size = 0
            result[-1].append(piece)
            size += length
    return result
