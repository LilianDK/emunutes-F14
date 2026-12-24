"""Aufnahme vorbereiten: Tonspur nach WAV (16 kHz, mono) wandeln und an leisen Stellen in Abschnitte teilen.

16 kHz mono ist das Format, mit dem Whisper intern arbeitet. Die Abschnitte bleiben klein genug für die Upload-Grenzen
der Whisper-Server (25 MB sind üblich, 5 Minuten WAV sind knapp 10 MB).
"""
import subprocess
import sys
import wave
from array import array
from pathlib import Path

RATE = 16000
WINDOW = RATE // 5          # 0,2 s: Länge der Pause, die als Schnittstelle gesucht wird
SEARCH_SECONDS = 30         # so weit vor dem spätesten Schnitt wird nach einer Pause gesucht
SILENCE_PEAK = 100          # von 32767: darunter ist ein Abschnitt praktisch stumm
FFMPEG_TIMEOUT = 1800


class AudioError(Exception):
    """Die Datei enthält keine lesbare Tonspur."""


def to_wav(source: Path, target: Path) -> None:
    # Nur lokale Dateien: Playlisten in einer präparierten Datei dürfen keine Adressen im Netz abrufen
    cmd = ["ffmpeg", "-nostdin", "-v", "error", "-y", "-protocol_whitelist", "file,pipe", "-i", str(source),
           "-map", "0:a:0", "-vn", "-ac", "1", "-ar", str(RATE), "-c:a", "pcm_s16le", str(target)]
    try:
        done = subprocess.run(cmd, capture_output=True, text=True, errors="replace", timeout=FFMPEG_TIMEOUT)
    except subprocess.TimeoutExpired:
        raise AudioError("Die Umwandlung hat zu lange gedauert.")
    if done.returncode != 0 or not target.exists():
        if "matches no streams" in done.stderr:
            raise AudioError("Die Datei enthält keine Tonspur.")
        raise AudioError("Die Datei ist keine lesbare Audio- oder Videodatei.")


def _samples(raw: bytes) -> array:
    samples = array("h")
    samples.frombytes(raw)
    if sys.byteorder == "big":
        samples.byteswap()
    return samples


def quietest_cut(samples: array, start: int) -> int:
    """Mitte des leisesten Fensters ab Position start (in Samples)."""
    best, cut = None, len(samples)
    for pos in range(start, len(samples) - WINDOW + 1, WINDOW // 2):
        level = sum(map(abs, samples[pos:pos + WINDOW]))
        if best is None or level < best:
            best, cut = level, pos + WINDOW // 2
    return cut


def split_wav(source: Path, folder: Path, chunk_seconds: int) -> tuple[list[dict], float]:
    """Schreibt die Abschnitte nach folder. Liefert ([{"name", "start", "duration", "silent"}], Gesamtdauer)."""
    chunks = []
    with wave.open(str(source), "rb") as wav:
        total = wav.getnframes()
        position = 0
        while position < total:
            wav.setpos(position)
            samples = _samples(wav.readframes(chunk_seconds * RATE))
            if not samples:
                break
            if position + len(samples) < total:
                search = min(SEARCH_SECONDS * RATE, len(samples) // 2)
                samples = samples[:quietest_cut(samples, len(samples) - search)]
            name = f"{len(chunks):04d}.wav"
            silent = max(max(samples), -min(samples)) < SILENCE_PEAK
            if not silent:
                _write(folder / name, samples)
            chunks.append({"name": name, "start": position / RATE, "duration": len(samples) / RATE, "silent": silent})
            position += len(samples)
    return chunks, total / RATE


def _write(path: Path, samples: array) -> None:
    if sys.byteorder == "big":
        samples = array("h", samples)
        samples.byteswap()
    with wave.open(str(path), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(RATE)
        out.writeframes(samples.tobytes())
