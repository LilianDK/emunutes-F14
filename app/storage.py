"""Ablage im Datenordner: Besprechungen je Browser unter workspaces/<Kennung>/.

Die Kennung erzeugt die Oberfläche. Sie trennt die Daten der Browser, ersetzt aber keine Anmeldung.
"""
import json
import os
import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path

import config

WORKSPACES_DIR = Path(config.DATA_DIR) / "workspaces"
RUNNING = ("wartet", "audio", "transkription", "kodierung1", "kodierung2", "reduktion")


def write_text(path: Path, text: str) -> None:
    """Erst daneben schreiben, dann austauschen: Bei einem Abbruch bleibt die alte Datei ganz."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(f"{path.name}.{uuid.uuid4().hex}.tmp")
    temp.write_text(text, encoding="utf-8")
    os.replace(temp, path)


# ---------- Besprechungen ----------
def _meeting_file(workspace: str, meeting_id: str) -> Path:
    return WORKSPACES_DIR / workspace / "meetings" / f"{meeting_id}.json"


def audio_folder(workspace: str, meeting_id: str) -> Path:
    """Abschnitte der Aufnahme, bis das Transkript vollständig ist."""
    return WORKSPACES_DIR / workspace / "audio" / meeting_id


def audio_file(workspace: str, meeting_id: str, index: int) -> Path:
    return audio_folder(workspace, meeting_id) / f"{index:05d}.wav"


def delete_audio(workspace: str, meeting_id: str) -> None:
    shutil.rmtree(audio_folder(workspace, meeting_id), ignore_errors=True)


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def new_meeting(**fields) -> dict:
    return {
        "id": uuid.uuid4().hex,  # Kennung der Besprechung
        "created": now(),       # Zeitpunkt, zu dem sie angelegt wurde
        "updated": now(),       # Zeitpunkt der letzten Änderung
        "title": "",            # Titel der Besprechung
        "date": "",             # Datum der Besprechung
        "participants": "",     # Teilnehmende
        "terms": "",            # Fachbegriffe und Namen, die richtig geschrieben werden sollen
        "language": "de",       # gesprochene Sprache
        "filename": None,       # Name der hochgeladenen Aufnahme
        "profile": "",          # Kennung des Kodierprofils
        "status": "wartet",     # Stand der Verarbeitung
        "progress": None,       # Fortschritt des laufenden Schritts
        "error": None,          # Fehlermeldung, wenn die Verarbeitung abgebrochen ist
        "notes": [],            # Hinweise zur Verarbeitung
        "parts": [],            # Abschnitte der Aufnahme: {"start", "duration", "silent"}
        "parts_done": 0,        # so viele davon sind transkribiert
        "complete": False,      # alle Abschnitte sind da
        "live_error": None,     # Störung der Transkription während der Aufnahme
        "coding_error": None,   # warum die erste Iteration gerade nicht weiterkommt
        "empty": False,         # im zuletzt kodierten Abschnitt gab es keine inhaltliche Aussage
        "whisper_model": None,  # Modell, mit dem transkribiert wurde
        "transcript": [],       # Rohfassung in Absätzen: {"start", "end", "text", "quality"}
        "coded": 0,             # so viele Absätze hat die erste Iteration schon kodiert
        "iterations": [],       # Kodierungen: [erste, zweite], siehe iteration()
        "minutes": None,        # fertiges Protokoll
        **fields,
    }


def iteration(number: int, profile: dict, model: str, codings: list[dict]) -> dict:
    """Jede Iteration behält das Kodierprofil, mit dem sie entstanden ist, auch wenn es später geändert wird."""
    kept = {k: profile[k] for k in ("id", "name", "categories", "system_prompt")}
    return {"number": number,    # 1 = erste Iteration, 2 = zweite
            "created": now(),    # Zeitpunkt, zu dem die Kodierung entstand
            "llm_model": model,  # Sprachmodell, das kodiert hat
            "profile": kept,     # Kodierprofil in der Fassung, die dafür galt
            "codings": codings,  # Aussagen mit Kategorie und Stelle im Transkript
            # Die erste Iteration bildet Themen (siehe llm/themes.py), die zweite fasst je Kategorie zusammen (llm.summarize())
            **({"themes": []} if number == 1 else {"summaries": []})}


def categories(it: dict) -> list[dict]:
    """Kategorien einer Iteration: Themen oder, bei der zweiten und bei Besprechungen vor Version 0.3.0, die des Profils."""
    return it["themes"] if "themes" in it else it["profile"]["categories"]


def create_meeting(workspace: str, meeting: dict) -> None:
    write_text(_meeting_file(workspace, meeting["id"]), json.dumps(meeting, ensure_ascii=False))


def load_meeting(workspace: str, meeting_id: str) -> dict | None:
    path = _meeting_file(workspace, meeting_id)
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def update_meeting(workspace: str, meeting_id: str, **changes) -> dict | None:
    """Liefert den neuen Stand, None wenn die Besprechung inzwischen gelöscht wurde."""
    meeting = load_meeting(workspace, meeting_id)
    if meeting is not None:
        meeting.update(changes, updated=now())
        create_meeting(workspace, meeting)
    return meeting


def list_meetings(workspace: str) -> list[dict]:
    """Neueste zuerst, ohne Inhalte."""
    folder = WORKSPACES_DIR / workspace / "meetings"
    meetings = [json.loads(p.read_text(encoding="utf-8")) for p in folder.glob("*.json")]
    meetings.sort(key=lambda m: m["created"], reverse=True)
    return [summary(m) for m in meetings]


def summary(meeting: dict) -> dict:
    hidden = ("transcript", "iterations", "coded", "minutes", "live_error", "coding_error", "empty", "parts", "parts_done", "complete", "updated")
    idle = (datetime.now(timezone.utc) - datetime.fromisoformat(meeting["updated"])).total_seconds()
    return {**{k: v for k, v in meeting.items() if k not in hidden}, **facts(meeting),
            # Aufnahme ohne Lebenszeichen: Browser geschlossen oder abgestürzt (Abschnitte kommen sonst alle 30 Sekunden)
            "interrupted": meeting["status"] == "aufnahme" and idle > 90}


def facts(meeting: dict) -> dict:
    last = meeting["parts"][-1] if meeting["parts"] else None
    return {"duration": last["start"] + last["duration"] if last else 0, "has_minutes": bool(meeting["minutes"]),
            "can_process": meeting["complete"]}


def delete_meeting(workspace: str, meeting_id: str) -> bool:
    delete_audio(workspace, meeting_id)
    path = _meeting_file(workspace, meeting_id)
    if not path.exists():
        return False
    path.unlink()
    return True


def running_meetings() -> list[tuple[str, dict]]:
    """Alle Besprechungen, die beim letzten Beenden der App noch in Arbeit waren."""
    found = []
    for path in WORKSPACES_DIR.glob("*/meetings/*.json"):
        meeting = json.loads(path.read_text(encoding="utf-8"))
        if meeting["status"] in RUNNING:
            found.append((path.parents[1].name, meeting))
    return found
