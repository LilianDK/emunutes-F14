"""API-Schlüssel für Whisper und LLM: bereinigen, prüfen und Probleme beschreiben.

Der Schlüssel selbst (auch Teile davon) darf nie in Meldungen, Logs oder im Tracing landen.
"""
import base64
import binascii
import os
import re

RESTART = "Nach einer Änderung am Secret muss der Pod der App neu starten."
KNOWN = ("LLM_API_KEY", "WHISPER_API_KEY")
_PLACEHOLDER = re.compile(r"^(\$|<|\{\{|ENC\[|vault:|ref\+)|^(changeme|change_me|todo|\.{3}|…)$", re.I)


class ApiKeyError(Exception):
    """Der Schlüssel enthält Zeichen, die sich nicht senden lassen."""


def clean(raw: str) -> str:
    """Was nie zum Schlüssel gehört, entfernen: Leerraum und Anführungszeichen am Rand, vorangestelltes "Bearer "."""
    return _clean(raw)[0]


def _clean(raw: str) -> tuple[str, list[str]]:
    key, removed = raw, []
    while True:
        if key != key.strip():
            key = key.strip()
            step = "Leerzeichen oder Zeilenumbruch am Rand"
        elif len(key) >= 2 and key[0] == key[-1] and key[0] in "\"'":
            key = key[1:-1]
            step = "Anführungszeichen"
        elif key.lower().startswith("bearer "):
            key = key[7:]
            step = "vorangestelltes „Bearer“"
        else:
            return key, removed
        if step not in removed:
            removed.append(step)


def headers(raw: str, name: str) -> dict:
    key = clean(raw)
    if not key:
        return {}
    if not _sendable(key):
        # httpx würde hier einen Fehler werfen, dessen Text den Schlüssel enthält
        raise ApiKeyError(f"API-Schlüssel nicht verwendbar. {describe(raw, name)}")
    return {"Authorization": f"Bearer {key}"}


def _sendable(key: str) -> bool:
    return key.isascii() and key.isprintable()


def describe(raw: str, name: str) -> str:
    """Woran es liegen kann, wenn der Server den Zugriff ablehnt. name: Umgebungsvariable. Ohne Inhalt des Schlüssels."""
    key, removed = _clean(raw)
    if not key:
        return _describe_missing(bool(raw), name)
    parts = [f"Angekommen ist ein {name} mit {len(key)} Zeichen."]
    if removed:
        parts.append(f"Automatisch entfernt: {', '.join(removed)}.")
    if not _sendable(key):
        parts.append("Er enthält Sonder- oder Steuerzeichen. Im Secret gehört Klartext unter stringData, unter data nur Base64.")
    elif _PLACEHOLDER.search(key):
        parts.append("Er sieht aus wie ein nicht ersetzter Platzhalter.")
    elif " " in key:
        parts.append("Er enthält Leerzeichen.")
    elif _looks_base64(key):
        parts.append("Er sieht aus, als wäre er noch Base64-kodiert. Im Secret gehört Klartext unter stringData, "
                     "unter data nur einmal kodiertes Base64.")
    else:
        parts.append("Die Form ist unauffällig, vermutlich ist er für diesen Server falsch, abgelaufen oder gesperrt.")
    return " ".join([*parts, RESTART])


def _describe_missing(was_set: bool, name: str) -> str:
    if was_set:
        return f"{name} ist gesetzt, aber leer. {RESTART}"
    similar = sorted(n for n in os.environ
                     if n not in KNOWN and re.search(r"api[-_.]?key|(llm|whisper).*(key|token)", n, re.I))
    if similar:
        hint = f"Gefunden wurde stattdessen {', '.join(similar)}, der Name muss genau {name} lauten."
    elif os.getenv("LANGFUSE_PUBLIC_KEY") or os.getenv("LANGFUSE_SECRET_KEY"):
        hint = f"Andere Werte wie die Langfuse-Keys sind da, im Secret fehlt also nur der Eintrag {name}."
    else:
        hint = (f"Im Cluster muss das Secret aus existingSecret im selben Namespace liegen und den Eintrag {name} haben, "
                "lokal steht er in der .env.")
    return f"In der App ist kein {name} angekommen. {hint} {RESTART}"


def _looks_base64(key: str) -> bool:
    """Lesbarer Text nach dem Dekodieren: bei einem zufälligen Schlüssel praktisch ausgeschlossen."""
    try:
        decoded = base64.b64decode(key, validate=True)
    except (binascii.Error, ValueError):
        return False
    return len(decoded) >= 8 and all(32 <= b < 127 or b in b"\r\n" for b in decoded)


def redact(text: str, raw: str) -> str:
    """Manche Server wiederholen den Schlüssel (auch gekürzt) in der Fehlermeldung: solche Wörter ausblenden."""
    key = clean(raw)
    if not key:
        return text
    text = text.replace(key, "[ausgeblendet]")
    if len(key) < 8:
        return text
    return " ".join("[ausgeblendet]" if key[:4] in word or key[-4:] in word else word for word in text.split())
