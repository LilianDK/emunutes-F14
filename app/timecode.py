"""Zeitmarken: Sekunden <-> h:mm:ss."""
import re


def label(seconds: float) -> str:
    s = int(seconds)
    return f"{s // 3600}:{s // 60 % 60:02d}:{s % 60:02d}"


def parse(value) -> int | None:
    """Zeitmarke aus der LLM-Antwort: "0:12:05", "[12:05]" -> Sekunden."""
    match = re.search(r"(?:(\d+):)?(\d{1,3}):(\d{2})", str(value or ""))
    if not match:
        return None
    hours, minutes, seconds = (int(g or 0) for g in match.groups())
    return hours * 3600 + minutes * 60 + seconds
