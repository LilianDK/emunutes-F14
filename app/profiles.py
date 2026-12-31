"""Kodierprofile: benannte Sätze aus Kategorien und System-Prompt, z. B. für Besprechungen oder Auditgespräche.

Zwei Vorlagen sind immer da. Sie lassen sich anpassen und wieder zurücksetzen, eigene Profile kommen dazu. Profile gelten
je Browser und liegen unter workspaces/<Kennung>/profiles.json; dort steht nur, was von den Vorlagen abweicht.
"""
import json
import threading
import uuid
from typing import Callable

from pydantic import BaseModel, Field

import storage
from categories import DEFAULT, QUESTION, Category, with_keys
from llm import DEFAULT_SYSTEM_PROMPT

STANDARD = "standard"

_AUDIT = [
    {"key": "abweichung", "name": "Abweichung", "form": "liste",
     "definition": "Anforderung aus Norm, Gesetz oder eigener Vorgabe, die nach dem Gesagten nicht oder nicht vollständig erfüllt ist.",
     "example": "Die Zugriffsrechte haben wir dieses Jahr noch nicht überprüft.",
     "rule": "Nur wenn die Nichterfüllung ausgesprochen wird. Vermutungen sind „Risiko“. Nicht selbst als Haupt- oder Nebenabweichung einstufen."},
    {"key": "nachweis", "name": "Nachweis", "form": "liste",
     "definition": "Dokument, Aufzeichnung oder Vorführung, die als Beleg genannt oder gezeigt wurde.",
     "example": "Hier sehen Sie das Protokoll der Notfallübung vom März.",
     "rule": "Bezeichnung, Stand und Ablageort übernehmen, soweit genannt. Nur angekündigte Unterlagen sind „Maßnahme“."},
    {"key": "massnahme", "name": "Maßnahme", "form": "aufgaben",
     "definition": "Vereinbarte Handlung, z. B. eine Korrektur oder das Nachreichen einer Unterlage.",
     "example": "Die Liste reichen wir Ihnen bis Ende des Monats nach.",
     "rule": "Zuständige Person und Frist nur, wenn sie genannt sind."},
    {"key": "risiko", "name": "Risiko", "form": "liste",
     "definition": "Mögliche Schwachstelle oder Gefahr, die angesprochen wurde, ohne dass eine Anforderung verletzt ist.",
     "example": "Wenn Herr Muster ausfällt, kennt sich mit dem System niemand aus.",
     "rule": "Auch Verbesserungsvorschläge der auditierenden Person."},
    {"key": QUESTION, "name": "Offene Frage", "form": "liste",
     "definition": "Frage der auditierenden Person, die nicht oder nur teilweise beantwortet wurde.",
     "example": "Das müsste ich nachsehen, das weiß ich gerade nicht.",
     "rule": "Fragen, die gleich danach beantwortet werden, nicht kodieren."},
    {"key": "umsetzung", "name": "Umsetzung", "form": "themen",
     "definition": "Beschreibung, wie ein Prozess oder eine Vorgabe tatsächlich gelebt wird.",
     "example": "Neue Mitarbeitende bekommen am ersten Tag eine Sicherheitsunterweisung.",
     "rule": "Auch erfüllte Anforderungen und positive Feststellungen. Smalltalk und Organisatorisches nicht kodieren."},
]
_AUDIT_PROMPT = DEFAULT_SYSTEM_PROMPT.replace("Transkripte von Besprechungen", "Transkripte von Auditgesprächen") + (
    "\n- Bewerte nicht selbst, ob eine Anforderung erfüllt ist. Halte fest, was gesagt und was als Nachweis genannt wurde."
    "\n- Bezeichnungen von Normen, Kapiteln und Dokumenten genau übernehmen.")

TEMPLATES = {
    STANDARD: {"id": STANDARD, "name": "Besprechung", "description": "Beschlüsse, Aufgaben und offene Fragen",
               "categories": DEFAULT, "system_prompt": DEFAULT_SYSTEM_PROMPT},
    "audit": {"id": "audit", "name": "Auditgespräch", "description": "Abweichungen, Nachweise, Maßnahmen und Risiken",
              "categories": _AUDIT, "system_prompt": _AUDIT_PROMPT},
}
MAX_PROFILES = 50
_lock = threading.RLock()   # Oberfläche und Übersetzung schreiben in dieselbe Datei


class Profile(BaseModel):
    name: str = Field(min_length=1, max_length=60)  # Name des Kodierprofils
    description: str = Field("", max_length=400)  # Kurzbeschreibung, Übersetzungen sind oft länger als die 200 Zeichen des Formulars
    categories: list[Category] = Field(min_length=1, max_length=20)  # Kategorien, nach denen kodiert wird
    system_prompt: str = Field("", max_length=20000)   # leer = Standard der Vorlage


class ProfileError(Exception):
    pass


def _file(workspace: str):
    return storage.WORKSPACES_DIR / workspace / "profiles.json"


def _own(workspace: str) -> dict:
    path = _file(workspace)
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def _write(workspace: str, own: dict) -> None:
    storage.write_text(_file(workspace), json.dumps(own, ensure_ascii=False, indent=2))


def load_all(workspace: str) -> list[dict]:
    """Vorlagen zuerst, dann eigene. state: "template", "changed" (angepasste Vorlage) oder "own"."""
    own = _own(workspace)
    result = [{**own.get(i, t), "state": "changed" if i in own else "template"} for i, t in TEMPLATES.items()]
    return result + [{**p, "state": "own"} for i, p in own.items() if i not in TEMPLATES]


def get(workspace: str, profile_id: str) -> dict | None:
    return next((p for p in load_all(workspace) if p["id"] == profile_id), None)


def save(workspace: str, profile: Profile, profile_id: str | None = None, adapt: Callable[[dict], dict] = lambda p: p) -> dict:
    """Ohne profile_id entsteht ein neues Profil. ``adapt`` bekommt das fertige Profil vor dem Schreiben (siehe translations.accept)."""
    with _lock:
        return _save(workspace, profile, profile_id, adapt)


def rewrite(workspace: str, profile_id: str, new: Callable[[dict], dict]) -> None:
    """Ein gespeichertes Profil umschreiben, wenn es noch da ist."""
    with _lock:
        own = _own(workspace)
        if profile_id in own:
            own[profile_id] = new(own[profile_id])
            _write(workspace, own)


def _save(workspace: str, profile: Profile, profile_id: str | None, adapt: Callable[[dict], dict]) -> dict:
    names = [c.name.lower() for c in profile.categories]
    keys = [c.key for c in profile.categories if c.key]
    if len(set(names)) < len(names) or len(set(keys)) < len(keys):
        raise ProfileError("Die Namen der Kategorien müssen eindeutig sein.")
    others = [p for p in load_all(workspace) if p["id"] != profile_id]
    if profile.name.strip().lower() in [p["name"].lower() for p in others]:
        raise ProfileError("Ein Profil mit diesem Namen gibt es schon.")
    if not profile_id and len(others) >= MAX_PROFILES:
        raise ProfileError(f"Mehr als {MAX_PROFILES} Profile sind nicht möglich.")
    own = _own(workspace)
    profile_id = profile_id or uuid.uuid4().hex
    default = TEMPLATES.get(profile_id, TEMPLATES[STANDARD])["system_prompt"]
    own[profile_id] = adapt({"id": profile_id, "name": profile.name.strip(), "description": profile.description.strip(),
                       "categories": with_keys(profile.categories), "system_prompt": profile.system_prompt.strip() or default})
    _write(workspace, own)
    return get(workspace, profile_id)


def remove(workspace: str, profile_id: str) -> bool:
    """Eigenes Profil löschen oder angepasste Vorlage zurücksetzen."""
    with _lock:
        own = _own(workspace)
        if profile_id not in own:
            return False
        del own[profile_id]
        _write(workspace, own)
        return True
