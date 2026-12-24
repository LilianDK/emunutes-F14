"""Aufrufe an den Audio-Microservice (umwandeln und in Abschnitte teilen)."""
import json
import shutil
import zipfile
from pathlib import Path

import httpx

import config

TIMEOUT = 1900  # etwas mehr als die Grenze im Audio-Dienst


class AudioError(Exception):
    pass


async def check() -> str:
    try:
        async with httpx.AsyncClient(timeout=5) as client:
            r = await client.get(f"{config.AUDIO_URL}/health")
    except httpx.HTTPError as exc:
        return f"nicht erreichbar ({exc.__class__.__name__})"
    return "ok" if r.status_code == 200 else f"Fehler {r.status_code}"


async def split(source: Path, target: Path) -> list[dict]:
    """Aufnahme zerlegen, die Abschnitte liegen danach als 00000.wav … in target. Liefert [{"start", "duration", "silent"}]."""
    archive = source.with_name("parts.zip")
    try:
        with source.open("rb") as f:
            async with httpx.AsyncClient(timeout=TIMEOUT) as client:
                async with client.stream("POST", f"{config.AUDIO_URL}/split", files={"file": ("aufnahme", f)},
                                         data={"chunk_seconds": str(config.WHISPER_CHUNK_SECONDS)}) as r:
                    if r.status_code != 200:
                        await r.aread()
                        raise AudioError(_detail(r))
                    with archive.open("wb") as out:
                        async for block in r.aiter_bytes():
                            out.write(block)
    except httpx.HTTPError as exc:
        raise AudioError(f"Audio-Dienst nicht erreichbar: {exc or exc.__class__.__name__}")
    with zipfile.ZipFile(archive) as z:
        chunks = json.loads(z.read("manifest.json"))["chunks"]
        target.mkdir(parents=True, exist_ok=True)
        for i, chunk in enumerate(chunks):
            if not chunk["silent"]:
                with z.open(chunk.pop("name")) as packed, (target / f"{i:05d}.wav").open("wb") as out:
                    shutil.copyfileobj(packed, out)
    return [{k: c[k] for k in ("start", "duration", "silent")} for c in chunks]


def _detail(r: httpx.Response) -> str:
    try:
        return str(r.json().get("detail") or f"Audio-Dienst: Fehler {r.status_code}")
    except (ValueError, AttributeError):
        return f"Audio-Dienst: Fehler {r.status_code}"
