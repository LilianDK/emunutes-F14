"""Warteschlangen: Audio-Dienst, Whisper und LLM bearbeiten jeweils nur eine Anfrage zur Zeit.

Gesperrt wird je Anfrage, nicht je Besprechung. So kommt der Mitschnitt einer laufenden Aufnahme auch dann voran, wenn
gerade eine lange Datei verarbeitet wird.
"""
import asyncio

audio = asyncio.Lock()
whisper = asyncio.Lock()
llm = asyncio.Lock()


def reset() -> None:
    """Beim Start der App aufrufen: Sperren gehören zur laufenden Event-Loop."""
    global audio, whisper, llm
    audio, whisper, llm = asyncio.Lock(), asyncio.Lock(), asyncio.Lock()
