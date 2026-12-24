"""Audio-Microservice: Aufnahmen umwandeln und in Abschnitte für Whisper teilen.

  main.py   HTTP-Schnittstelle (/split, /health)
  split.py  Umwandlung mit ffmpeg, Schnitt an leisen Stellen

Der Dienst speichert nichts dauerhaft: Alle Dateien liegen im Temp-Ordner und werden nach der Antwort gelöscht.
"""
import json
import shutil
import tempfile
import zipfile
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from starlette.background import BackgroundTask

from split import AudioError, split_wav, to_wav

app = FastAPI(title="emunutes-F14 Audio", version="1.0.0")


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/split")
def split(file: UploadFile = File(...), chunk_seconds: int = Form(300, ge=60, le=1800)):
    """Audio oder Video -> ZIP mit WAV-Abschnitten und manifest.json {"duration", "chunks": [...]}.
    Stumme Abschnitte stehen im Manifest, aber nicht im ZIP."""
    work = Path(tempfile.mkdtemp(prefix="emunutes-"))
    try:
        source, wav, parts = work / "source", work / "audio.wav", work / "parts"
        parts.mkdir()
        with source.open("wb") as out:
            shutil.copyfileobj(file.file, out)
        to_wav(source, wav)
        source.unlink()
        chunks, duration = split_wav(wav, parts, chunk_seconds)
        wav.unlink()
        if not chunks:
            raise AudioError("Die Aufnahme ist leer.")
        archive = work / "parts.zip"
        with zipfile.ZipFile(archive, "w", zipfile.ZIP_STORED) as z:
            z.writestr("manifest.json", json.dumps({"duration": duration, "chunks": chunks}))
            for path in sorted(parts.iterdir()):
                z.write(path, path.name)
                path.unlink()
    except AudioError as exc:
        shutil.rmtree(work, ignore_errors=True)
        raise HTTPException(422, str(exc))
    except BaseException:
        shutil.rmtree(work, ignore_errors=True)
        raise
    return FileResponse(archive, media_type="application/zip",
                        background=BackgroundTask(shutil.rmtree, work, ignore_errors=True))
