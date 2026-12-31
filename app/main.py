"""emunutes-F14 · Haupt-API: Web-Oberfläche, Besprechungen, Protokolle und Export.

Aufbau:
  pipeline.py      Ablauf im Hintergrund (Abschnitte -> Whisper -> LLM), Mitschnitt
  audio_client.py  Aufrufe an den Audio-Microservice
  whisper.py       Transkription, erfundene Sätze aussortieren
  transcript.py    Absätze bilden, für das LLM in Abschnitte teilen
  llm/             Inhaltsanalyse nach Mayring (Prompt, Antwort, HTTP)
  gate.py          je Dienst nur eine Anfrage zur Zeit
  connection.py    Verbindung zu Whisper und LLM aus der .env, Verbindungstest, Fehlertexte
  storage.py       Besprechungen je Browser
  profiles.py      Kodierprofile (Kategorien und System-Prompt)
  translations.py  Kodierprofile in zwei Sprachen (bilingual.py, bilingual_texts.py)
  categories.py    Kategorien: Standardsatz, Prüfung
  export.py        HTML und JSON
  static/          Oberfläche (Aussehen: static/css/theme.css)
"""
import asyncio
import os
import shutil
import tempfile
from contextlib import asynccontextmanager
from datetime import date
from pathlib import Path
from typing import Annotated, Literal

from fastapi import FastAPI, Form, Header, HTTPException, Query, Request, UploadFile
from fastapi import Path as PathParam
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

import audio_client
import config
import connection
import export
import llm
import pipeline
import profiles
import storage
import tracing
import translations
from bilingual import language
from categories import FORMS

HERE = Path(__file__).parent
# Versionsnummer steht in app/VERSION (bei jeder Änderung hochzählen), Release Notes in app/RELEASE_NOTES.md
VERSION = (HERE / "VERSION").read_text(encoding="utf-8").strip()
NOTES = {"de": "RELEASE_NOTES.md", "en": "RELEASE_NOTES.en.md"}
BUILD = os.getenv("APP_BUILD", "").strip()  # im Cluster der Image-Tag (sha-…), nur in /api/health
MAX_BYTES = config.MAX_UPLOAD_MB * 1024 * 1024
PART_MAX_BYTES = 4 * 1024 * 1024   # eine Minute WAV sind knapp 2 MB


@asynccontextmanager
async def lifespan(_app: FastAPI):
    pipeline.startup()
    translations.start()
    yield
    translations.worker.stop()
    await pipeline.shutdown()
    tracing.flush()


# FastAPIs eigenes Tracing bleibt aus: Es würde sich an Langfuse hängen und jeden Aufruf der App dort eintragen.
app = FastAPI(title="emunutes-F14", version=VERSION, lifespan=lifespan, telemetry={"tracing": False})

# Kennung des Browsers (von der Oberfläche erzeugt). Keine Anmeldung: Sie trennt nur die Daten der Browser.
Workspace = Annotated[str, Header(alias="X-Workspace", pattern=r"^[0-9a-f]{32}$")]
# Sprache der Texte in Anfrage und Antwort: de oder en, ohne Angabe Deutsch
Language = Annotated[str | None, Header(alias="X-Language")]
MeetingId = Annotated[str, PathParam(pattern=r"^[0-9a-f]{32}$")]


# ---------- Status ----------
@app.get("/healthz")
def healthz():
    """Leichter Lebenszeichen-Check für Kubernetes (prüft weder Audio-Dienst noch KI)."""
    return {"status": "ok"}


@app.get("/api/health")
async def health():
    audio, whisper, language_model = await asyncio.gather(
        audio_client.check(), connection.check(connection.whisper()), connection.check(connection.llm()))
    return {"app": "ok", "version": VERSION, "build": BUILD, "tracing": tracing.enabled(),
            "tracing_content": config.LANGFUSE_LOG_CONTENT, "max_upload_mb": config.MAX_UPLOAD_MB,
            "audio": audio, "whisper": whisper, "llm": language_model}


@app.get("/api/release-notes")
def release_notes(lang: Literal["de", "en"] = "de"):
    return {"version": VERSION, "markdown": (HERE / NOTES[lang]).read_text(encoding="utf-8")}


# ---------- Kodierprofile ----------
@app.exception_handler(profiles.ProfileError)
async def profile_error(_request, exc):
    return JSONResponse({"detail": str(exc)}, status_code=400)


@app.get("/api/profiles")
def get_profiles(workspace: Workspace, lang: Language = None):
    return {"profiles": [translations.shown(workspace, p, language(lang)) for p in profiles.load_all(workspace)], "forms": FORMS}


def _save_profile(workspace: str, body: profiles.Profile, lang: str, before: dict | None = None) -> dict:
    saved = profiles.save(workspace, body, before and before["id"], lambda new: translations.accept(workspace, new, before, lang))
    translations.worker.wake()
    return translations.shown(workspace, saved, lang)


@app.post("/api/profiles", status_code=201)
def create_profile(body: profiles.Profile, workspace: Workspace, lang: Language = None):
    return _save_profile(workspace, body, language(lang))


ProfileId = Annotated[str, PathParam(pattern=r"^[a-z0-9]{1,32}$")]


def _profile(workspace: str, profile_id: str) -> dict:
    profile = profiles.get(workspace, profile_id)
    if not profile:
        raise HTTPException(404, "Profil nicht gefunden.")
    return profile


@app.put("/api/profiles/{profile_id}")
def update_profile(profile_id: ProfileId, body: profiles.Profile, workspace: Workspace, lang: Language = None):
    return _save_profile(workspace, body, language(lang), _profile(workspace, profile_id))


@app.get("/api/profiles/{profile_id}/translations")
def get_translations(profile_id: ProfileId, workspace: Workspace):
    """Herkunft der Übersetzungen: Quelle, Übersetzung, Richtung, Zeit, Modell und Version der Anweisung."""
    return translations.lineage(workspace, _profile(workspace, profile_id))


@app.delete("/api/profiles/{profile_id}", status_code=204)
async def delete_profile(profile_id: ProfileId, workspace: Workspace):
    """Eigenes Profil löschen, eine angepasste Vorlage zurücksetzen."""
    if not profiles.remove(workspace, profile_id):
        raise HTTPException(404, "Profil nicht gefunden.")


# ---------- Besprechungen ----------
def _meeting(workspace: str, meeting_id: str) -> dict:
    meeting = storage.load_meeting(workspace, meeting_id)
    if meeting is None:
        raise HTTPException(404, "Besprechung nicht gefunden.")
    return meeting


@app.get("/api/meetings")
def list_meetings(workspace: Workspace):
    return storage.list_meetings(workspace)


class MeetingFields(BaseModel):
    """Angaben zur Besprechung."""
    title: str = Field("", max_length=200)  # Titel der Besprechung, leer = die KI vergibt einen
    date: str = Field("", pattern=r"^(\d{4}-\d{2}-\d{2})?$")  # Datum als JJJJ-MM-TT, leer = heute
    participants: str = Field("", max_length=1000)  # Teilnehmende
    terms: str = Field("", max_length=1000)  # Namen und Fachbegriffe, die Whisper als Hinweis bekommt
    language: Literal["", "de", "en"] = "de"  # Sprache der Aufnahme, leer = automatisch erkennen
    profile: str = Field(profiles.STANDARD, pattern=r"^[a-z0-9]{1,32}$")  # Kennung des Kodierprofils

    def values(self) -> dict:
        values = {k: getattr(self, k).strip() for k in MeetingFields.model_fields}
        try:
            values["date"] = (date.fromisoformat(values["date"]) if values["date"] else date.today()).isoformat()
        except ValueError:
            raise HTTPException(422, "Das Datum gibt es nicht.")
        return values


class Upload(MeetingFields):
    file: UploadFile  # hochgeladene Aufnahme


# Alle ändernden Endpunkte sind async: Sie laufen dann nacheinander mit der Verarbeitung statt gleichzeitig in Threads.
@app.post("/api/meetings", status_code=202)
async def create_meeting(workspace: Workspace, body: Annotated[Upload, Form(media_type="multipart/form-data")]):
    """Aufnahme-Datei annehmen und im Hintergrund verarbeiten. Den Stand liefert GET /api/meetings/{id}."""
    if (body.file.size or 0) > MAX_BYTES:
        raise HTTPException(413, f"Datei größer als {config.MAX_UPLOAD_MB} MB.")
    fields = MeetingFields(**body.model_dump(exclude={"file"})).values()
    source = Path(tempfile.mkdtemp(prefix="emunutes-")) / "source"
    try:
        with source.open("wb") as out:
            await asyncio.to_thread(shutil.copyfileobj, body.file.file, out)
        meeting = storage.new_meeting(**fields, filename=body.file.filename)
        storage.create_meeting(workspace, meeting)
    except BaseException:
        shutil.rmtree(source.parent, ignore_errors=True)
        raise
    pipeline.start_upload(workspace, meeting["id"], source)
    return storage.summary(meeting)


@app.get("/api/meetings/{meeting_id}")
def get_meeting(meeting_id: MeetingId, workspace: Workspace):
    meeting = _meeting(workspace, meeting_id)
    return {**meeting, **storage.summary(meeting)}


@app.delete("/api/meetings/{meeting_id}", status_code=204)
async def delete_meeting(meeting_id: MeetingId, workspace: Workspace):
    """Aufnahme, Transkript und Protokoll endgültig löschen; eine laufende Verarbeitung bricht beim nächsten Schritt ab."""
    if not storage.delete_meeting(workspace, meeting_id):
        raise HTTPException(404, "Besprechung nicht gefunden.")


class Process(BaseModel):
    profile: str = Field(pattern=r"^[a-z0-9]{1,32}$")  # Kennung des Kodierprofils


@app.post("/api/meetings/{meeting_id}/process", status_code=202)
async def process(meeting_id: MeetingId, workspace: Workspace, body: Process | None = None):
    """Nach einem Fehler weitermachen oder neu auswerten, z. B. mit einem anderen Kodierprofil."""
    meeting = _meeting(workspace, meeting_id)
    if meeting["status"] in storage.RUNNING or meeting["status"] == "aufnahme":
        raise HTTPException(409, "Die Besprechung wird gerade verarbeitet.")
    if not meeting["complete"]:
        raise HTTPException(409, "Zu dieser Besprechung gibt es keine Aufnahme mehr.")
    return storage.summary(pipeline.process(workspace, meeting, **(body.model_dump() if body else {})))


# ---------- Aufnahme im Browser ----------
@app.post("/api/recordings", status_code=201)
async def start_recording(body: MeetingFields, workspace: Workspace):
    """Besprechung anlegen; die Aufnahme folgt laufend in kurzen Abschnitten."""
    meeting = storage.new_meeting(**body.values(), status="aufnahme")
    storage.create_meeting(workspace, meeting)
    return storage.summary(meeting)


def _recording(workspace: str, meeting_id: str) -> dict:
    meeting = _meeting(workspace, meeting_id)
    if meeting["status"] != "aufnahme":
        raise HTTPException(409, "Diese Aufnahme ist bereits beendet.")
    return meeting


@app.put("/api/recordings/{meeting_id}/parts/{index}")
async def add_part(meeting_id: MeetingId, index: int, request: Request, workspace: Workspace,
                   start: float = Query(ge=0, le=360000)):
    """Abschnitt als WAV (16 kHz, mono, 16 Bit). Die Nummern müssen lückenlos sein, Wiederholungen sind erlaubt."""
    wav = bytearray()
    async for block in request.stream():
        wav += block
        if len(wav) > PART_MAX_BYTES:
            raise HTTPException(413, "Der Abschnitt ist zu groß.")
    if wav[:4] != b"RIFF" or wav[8:12] != b"WAVE" or len(wav) < 44:
        raise HTTPException(422, "Der Abschnitt ist keine WAV-Datei.")
    meeting = _recording(workspace, meeting_id)
    if index > len(meeting["parts"]) or index < 0:
        raise HTTPException(409, f"Abschnitt {len(meeting['parts'])} fehlt.")
    pipeline.add_part(workspace, meeting, index, start, bytes(wav))
    return {"saved": index}


@app.get("/api/recordings/{meeting_id}/live")
def live(meeting_id: MeetingId, workspace: Workspace, paragraphs: int = Query(0, ge=0), codings: int = Query(0, ge=0)):
    """Mitschnitt: was seit den schon bekannten Absätzen und Kodierungen dazugekommen ist,
    dazu alle Themen im aktuellen Stand und der Grund, falls gerade nichts kodiert wird."""
    meeting = _meeting(workspace, meeting_id)
    first = meeting["iterations"][0] if meeting["iterations"] else {"codings": [], "themes": []}
    return {"transcript": meeting["transcript"][paragraphs:], "codings": first["codings"][codings:],
            "themes": llm.evidence(first), "error": meeting["live_error"],
            "coding_error": meeting.get("coding_error"), "empty": meeting.get("empty", False),
            "waiting": len(meeting["parts"]) - meeting["parts_done"], "uncoded": len(meeting["transcript"]) - meeting["coded"]}


class Finish(MeetingFields):
    parts: int = Field(ge=0)  # so viele Abschnitte hat der Browser geschickt


@app.post("/api/recordings/{meeting_id}/finish", status_code=202)
async def finish_recording(meeting_id: MeetingId, workspace: Workspace, body: Finish | None = None):
    """Aufnahme beenden und das Protokoll erstellen. Ohne Angaben: eine unterbrochene Aufnahme abschließen."""
    meeting = _recording(workspace, meeting_id)
    if body and body.parts != len(meeting["parts"]):
        raise HTTPException(409, f"Es sind {len(meeting['parts'])} von {body.parts} Abschnitten angekommen.")
    if not meeting["parts"]:
        raise HTTPException(409, "Die Aufnahme ist leer.")
    changes = body.values() if body else {}
    return storage.summary(pipeline.process(workspace, meeting, complete=True, **changes))


# ---------- Export ----------
@app.get("/api/meetings/{meeting_id}/export.{ending}")
def export_meeting(meeting_id: MeetingId, ending: Literal[tuple(export.FORMATS)], workspace: Workspace):
    """HTML: lesbares Protokoll mit Anhang. JSON: vollständiger Datensatz, auch schon vor der zweiten Iteration."""
    meeting = _meeting(workspace, meeting_id)
    build, media_type = export.FORMATS[ending]
    try:
        content = build(meeting)
    except export.NotReady as exc:
        raise HTTPException(409, str(exc))
    name = export.filename(meeting, ending)
    return Response(content, media_type=media_type, headers={"Content-Disposition": f'attachment; filename="{name}"'})


# ---------- Oberfläche ----------
@app.middleware("http")
async def no_stale_static(request, call_next):
    """Oberfläche immer neu prüfen (kein alter Stand nach Updates), Gesprächsinhalte nie im Browser-Cache ablegen."""
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store" if request.url.path.startswith("/api/") else "no-cache"
    return response


app.mount("/", StaticFiles(directory=HERE / "static", html=True), name="static")
