"""Besprechungen verarbeiten: Abschnitte der Aufnahme -> Whisper -> Rohfassung -> Kodierung nach Mayring -> Protokoll.

Eine Aufnahme aus dem Browser kommt laufend in kurzen Abschnitten an (add_part). Whisper schreibt sofort mit, und die erste
Iteration der Kodierung läuft nebenher. Mit „Meeting beenden“ folgt als Batch die zweite Iteration und daraus das Protokoll.
Eine hochgeladene Datei zerlegt der Audio-Dienst (start_upload), danach ist der Ablauf derselbe.

Je Besprechung gibt es einen Arbeiter für Whisper (_process) und einen für die erste Iteration (_code_first). Beide arbeiten
ab, was noch fehlt, und können deshalb nach einem Fehler oder Neustart einfach weitermachen.

Die Abschnitte liegen im Datenordner, bis das Transkript vollständig ist, und werden dann gelöscht.
"""
import asyncio
import logging
import shutil
from array import array
from pathlib import Path

import httpx

import audio_client
import config
import connection
import gate
import llm
import profiles
import storage
import tracing
import transcript as tr
import whisper

log = logging.getLogger("emunutes")
MAX_WHISPER_PROMPT = 600   # Whisper wertet nur rund 220 Tokens aus
SILENCE_PEAK = 100         # wie im Audio-Dienst: darunter ist ein Abschnitt praktisch stumm

_tasks: dict[tuple[str, str, str], asyncio.Task] = {}   # (Art, Browser, Besprechung) -> laufender Arbeiter
_again: set[tuple[str, str, str]] = set()               # während des Laufs kam neue Arbeit dazu


class Deleted(Exception):
    """Die Besprechung wurde während der Verarbeitung gelöscht."""


class Failed(Exception):
    """Abbruch mit lesbarer Meldung."""


# ---------- Start und Ende ----------
def startup() -> None:
    """Nach einem Neustart weitermachen. Laufende Aufnahmen bleiben offen, der Browser liefert weiter."""
    gate.reset()
    for workspace, meeting in storage.running_meetings():
        if meeting["complete"]:
            _kick("process", workspace, meeting["id"], _process)
        else:
            storage.update_meeting(workspace, meeting["id"], status="fehler", progress=None,
                                   error="Die App wurde während des Hochladens neu gestartet. Bitte die Aufnahme erneut hochladen.")


async def shutdown() -> None:
    tasks = list(_tasks.values())
    for task in tasks:
        task.cancel()
    await asyncio.gather(*tasks, return_exceptions=True)
    _tasks.clear()
    _again.clear()


def _kick(kind: str, workspace: str, meeting_id: str, work) -> None:
    """Arbeiter starten; läuft er schon, sieht er danach noch einmal nach."""
    key = (kind, workspace, meeting_id)
    if key in _tasks:
        _again.add(key)
        return

    async def run():
        try:
            while True:
                _again.discard(key)
                await _guarded(workspace, meeting_id, work)
                if key not in _again:
                    return
        finally:
            _tasks.pop(key, None)
    _tasks[key] = asyncio.create_task(run())


async def _guarded(workspace: str, meeting_id: str, work) -> None:
    def update(**changes) -> dict:
        meeting = storage.update_meeting(workspace, meeting_id, **changes)
        if meeting is None:
            raise Deleted
        return meeting

    try:
        await work(workspace, meeting_id, update)
    except Deleted:
        storage.delete_audio(workspace, meeting_id)
    except Exception as exc:
        if not isinstance(exc, Failed):
            log.exception("Verarbeitung fehlgeschlagen")
        text = str(exc) if isinstance(exc, Failed) else "Unerwarteter Fehler, Einzelheiten stehen im Log der App."
        meeting = storage.load_meeting(workspace, meeting_id)
        if meeting and meeting["status"] == "aufnahme":
            storage.update_meeting(workspace, meeting_id, live_error=text)   # die Aufnahme selbst läuft weiter
        elif meeting:
            storage.update_meeting(workspace, meeting_id, status="fehler", error=text, progress=None)


# ---------- Eingang ----------
def start_upload(workspace: str, meeting_id: str, source: Path) -> None:
    """source liegt allein in einem eigenen Temp-Ordner, der danach gelöscht wird."""
    async def split(ws: str, mid: str, update) -> None:
        try:
            update(status="audio")
            async with gate.audio:
                parts = await audio_client.split(source, storage.audio_folder(ws, mid))
            update(parts=parts, complete=True)
        except audio_client.AudioError as exc:
            raise Failed(str(exc))
        finally:
            shutil.rmtree(source.parent, ignore_errors=True)
        _kick("process", ws, mid, _process)
    _kick("upload", workspace, meeting_id, split)


def add_part(workspace: str, meeting: dict, index: int, start: float, wav: bytes) -> None:
    """Abschnitt einer laufenden Aufnahme sichern und transkribieren. Doppelt gesendete Abschnitte schaden nicht."""
    if index < len(meeting["parts"]):
        return
    samples = array("h", wav[44:len(wav) - len(wav) % 2])
    silent = not samples or max(max(samples), -min(samples)) < SILENCE_PEAK
    path = storage.audio_file(workspace, meeting["id"], index)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(wav)
    part = {"start": start, "duration": len(samples) / 16000, "silent": silent}
    storage.update_meeting(workspace, meeting["id"], parts=[*meeting["parts"], part])
    _kick("process", workspace, meeting["id"], _process)


def process(workspace: str, meeting: dict, **changes) -> dict:
    """Alles nachholen, was noch fehlt, und zweite Iteration und Protokoll (neu) erstellen. Mit einem anderen Profil beginnt
    auch die erste Iteration von vorn, weil ihre Kategorien nicht mehr passen."""
    meeting_id = meeting["id"]
    if changes.get("profile", meeting["profile"]) != meeting["profile"]:
        changes.update(coded=0, iterations=[])
    meeting = storage.update_meeting(workspace, meeting_id, status="wartet", error=None, progress=None, **changes)
    _kick("process", workspace, meeting_id, _process)
    return meeting


# ---------- Transkription ----------
async def _process(workspace: str, meeting_id: str, update) -> None:
    with tracing.observe("process-meeting") as span:
        try:
            await _transcribe(workspace, meeting_id, update)
            meeting = update()
            if meeting["complete"] and meeting["parts_done"] == len(meeting["parts"]):
                await _finish_first_iteration(workspace, meeting_id, update)
                await _second_iteration(workspace, update)
        except Failed as exc:
            span.update(level="ERROR", status_message=str(exc))
            raise


async def _transcribe(workspace: str, meeting_id: str, update) -> None:
    c = connection.whisper()
    async with c.client(config.WHISPER_TIMEOUT) as client:
        while True:
            meeting = update()
            index, parts = meeting["parts_done"], meeting["parts"]
            if index >= len(parts):
                break
            recording = meeting["status"] == "aufnahme"
            if not recording:
                update(status="transkription", progress=[index + 1, len(parts)])
            segments, quality = [], None
            if not parts[index]["silent"]:
                audio = await asyncio.to_thread(storage.audio_file(workspace, meeting_id, index).read_bytes)
                segments, quality = await _with_retry(client, c, audio, parts[index], meeting)
            # Stand neu lesen: Während Whisper lief, können Abschnitte dazugekommen sein
            meeting = update()
            text = [{**p, "quality": quality} for p in tr.paragraphs(segments)]
            update(transcript=[*meeting["transcript"], *text], parts_done=index + 1, whisper_model=c.model, live_error=None)
            if text:
                _kick("code", workspace, meeting_id, _code_alongside)
    if meeting["complete"]:
        storage.delete_audio(workspace, meeting_id)
        if not meeting["transcript"]:
            raise Failed("In der Aufnahme wurde keine Sprache erkannt.")


async def _with_retry(client, c, audio: bytes, part: dict, meeting: dict) -> tuple[list[dict], str | None]:
    """Ein kurzer Aussetzer des Servers soll keine lange Aufnahme aufhalten: einmal wiederholen."""
    prompt = ", ".join(filter(None, (meeting["participants"], meeting["terms"])))[:MAX_WHISPER_PROMPT]
    for attempt in (1, 2):
        try:
            with tracing.observe("whisper-transcribe", metadata={"model": c.model, "duration": part["duration"]}) as span:
                result = await whisper.transcribe(client, c, audio, part["start"], part["duration"], meeting["language"], prompt)
                span.update(output=tracing.content(result[0]))
                return result
        except Exception as exc:
            temporary = isinstance(exc, httpx.TransportError) or (
                isinstance(exc, httpx.HTTPStatusError) and exc.response.status_code >= 500)
            if attempt == 2 or not temporary:
                raise Failed(connection.error_text(exc, c)) from exc
            await asyncio.sleep(2)


# ---------- Kodierung ----------
def _profile(workspace: str, meeting: dict) -> dict:
    """Profil der Besprechung. Wurde es inzwischen gelöscht, gilt der Stand aus der ersten Iteration."""
    kept = meeting["iterations"][0]["profile"] if meeting["iterations"] else None
    return profiles.get(workspace, meeting["profile"]) or kept or profiles.get(workspace, profiles.STANDARD)


def _model_error(exc: Exception, c) -> Failed:
    return Failed(connection.error_text(exc, c))


async def _code_alongside(workspace: str, meeting_id: str, update) -> None:
    """Erste Iteration neben der Transkription. Eine Störung erscheint im Mitschnitt, beim nächsten Abschnitt folgt ein neuer
    Versuch. Nach der Aufnahme holt _finish_first_iteration Fehlendes nach und meldet den Fehler."""
    try:
        await _code_first(workspace, meeting_id, update)
    except Failed:
        if update()["status"] == "aufnahme":
            raise


async def _code_first(workspace: str, meeting_id: str, update) -> None:
    """Erste Iteration: kodieren, was seit dem letzten Mal dazugekommen ist. Kommt das LLM nicht hinterher, wird der
    nächste Abschnitt einfach länger."""
    c = connection.llm()
    while True:
        meeting = update()
        done, transcript = meeting["coded"], meeting["transcript"]
        if done >= len(transcript):
            await _summarize_first(update, c)
            return
        if not meeting["iterations"]:
            meeting = update(iterations=[storage.iteration(1, _profile(workspace, meeting), c.model, [])])
        profile = meeting["iterations"][0]["profile"]
        # höchstens ein Abschnitt, aber immer ganze Absätze, damit "coded" stimmt
        count, size = 0, 0
        for p in transcript[done:]:
            if count and size + len(p["text"]) > config.LLM_MAX_CHARS:
                break
            count, size = count + 1, size + len(p["text"])
        notes, codings = list(meeting["notes"]), []
        try:
            for section in tr.sections(transcript[done:done + count], config.LLM_MAX_CHARS):
                codings += await llm.code(c, profile, meeting, section, transcript[max(0, done - 20):done], notes)
        except Exception as exc:
            raise _model_error(exc, c) from exc
        first = update()["iterations"][0]
        first["codings"] = [*first["codings"], *codings]
        update(iterations=[first], coded=done + count, notes=notes, live_error=None)
        if meeting["status"] == "aufnahme":
            await _summarize_first(update, c)


async def _summarize_first(update, c) -> None:
    """Zusammenfassung je Kategorie an die erste Iteration anpassen. Läuft im selben Arbeiter, damit niemand sonst schreibt."""
    meeting = update()
    if not meeting["iterations"] or not llm.outdated(meeting["iterations"][0]):
        return
    first, notes = meeting["iterations"][0], list(meeting["notes"])
    try:
        first["summaries"] = await llm.summarize(c, first, meeting, notes)
    except Exception as exc:
        raise _model_error(exc, c) from exc
    update(iterations=[first, *meeting["iterations"][1:]], notes=notes, live_error=None)


async def _finish_first_iteration(workspace: str, meeting_id: str, update) -> None:
    running = _tasks.get(("code", workspace, meeting_id))
    if running:
        update(status="kodierung1", progress=None)
        await asyncio.wait({running})
    meeting = update()
    if meeting["coded"] < len(meeting["transcript"]) or llm.outdated(meeting["iterations"][0]):
        update(status="kodierung1", progress=None)
        await _code_first(workspace, meeting_id, update)


async def _second_iteration(workspace: str, update) -> None:
    """Zweite Iteration über das ganze Material, danach die Reduktion zum Protokoll."""
    c = connection.llm()
    meeting = update(status="kodierung2", progress=None, notes=[], live_error=None)
    first, notes, codings = meeting["iterations"][0], [], []
    profile = _profile(workspace, meeting)   # neu laden: vielleicht wurde es während der Aufnahme verfeinert
    sections = tr.sections(meeting["transcript"], config.LLM_MAX_CHARS)
    try:
        for i, section in enumerate(sections):
            update(progress=[i + 1, len(sections)])
            start, end = int(section[0]["start"]), section[-1]["end"]
            earlier = [k for k in first["codings"] if k["zeit"] is not None and start <= k["zeit"] <= end]
            codings += await llm.code(c, profile, meeting, section, sections[i - 1] if i else [], notes, earlier)
        second = storage.iteration(2, profile, c.model, codings)
        update(iterations=[first, second], status="reduktion", progress=None)
        second["summaries"] = await llm.summarize(c, second, meeting, notes)
        update(iterations=[first, second])
        minutes = await llm.reduce(c, profile, meeting, codings, notes)
    except Deleted:
        raise
    except Exception as exc:
        raise _model_error(exc, c) from exc
    update(status="fertig", error=None, notes=notes, minutes=minutes, title=meeting["title"] or minutes["titel"])
