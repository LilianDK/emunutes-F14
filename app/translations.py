"""Kodierprofile auf Deutsch und Englisch: Wer ein Profil in einer Sprache ändert, überschreibt damit die andere.

Regeln und Prompt stehen in bilingual.py, die Ablage in bilingual_texts.py. Transkripte, Kodierungen und Protokolle geben das Gespräch wieder
und werden nicht übersetzt. Der System-Prompt auch nicht: Das LLM muss genau den Wortlaut bekommen, den jemand geschrieben hat.
"""
import asyncio
import logging

import bilingual
import bilingual_texts
import connection
import gate
import profiles
import storage

PATTERNS = ("description", "categories.*.definition", "categories.*.example", "categories.*.rule")
TIMEOUT = 300   # Sekunden je Text
_loop: asyncio.AbstractEventLoop | None = None
_log = logging.getLogger("translation")


def place(workspace: str, profile: dict) -> str:
    """Unveränderte Vorlagen sind für alle Browser gleich und werden nur einmal übersetzt."""
    return f"template/{profile['id']}" if profile["state"] == "template" else f"profile/{workspace}/{profile['id']}"


def _documents():
    for template in profiles.TEMPLATES.values():
        yield f"template/{template['id']}", template, PATTERNS
    for file in storage.WORKSPACES_DIR.glob("*/profiles.json"):
        workspace = file.parent.name
        for profile in profiles.load_all(workspace):
            if profile["state"] != "template":
                yield place(workspace, profile), profile, PATTERNS


def _replace(where: str, new) -> None:
    kind, *ids = where.split("/")
    if kind == "profile":
        profiles.rewrite(*ids, lambda profile: bilingual_texts.change(profile, PATTERNS, new))


texts = bilingual_texts.Texts(lambda: storage.WORKSPACES_DIR.parent / "translations.db", _documents, _replace)


async def _complete(prompt: str) -> str | None:
    c = connection.llm()
    payload = {"model": c.model, "messages": [{"role": "user", "content": prompt}], "temperature": 0, "stream": False}
    try:
        async with c.client(TIMEOUT) as client, gate.llm:   # Besprechungen und Übersetzungen fragen nacheinander
            r = await client.post(f"{c.base_url}/chat/completions", json=payload, headers=c.headers())
        r.raise_for_status()
        return r.json()["choices"][0]["message"]["content"] or ""
    except Exception as exc:   # noqa: BLE001  egal warum: Die Übersetzung bleibt ausstehend und wird später nachgeholt
        _log.warning("model not usable for translations: %s", type(exc).__name__)
        return None


def _ask(prompt: str) -> str | None:
    try:
        return asyncio.run_coroutine_threadsafe(_complete(prompt), _loop).result(TIMEOUT * 4)
    except Exception:   # noqa: BLE001  Zeit abgelaufen oder die App wird gerade beendet
        return None


worker = bilingual.Worker(texts, _ask, lambda: connection.llm().model)


def start() -> None:
    global _loop
    _loop = asyncio.get_running_loop()
    worker.start()


def shown(workspace: str, profile: dict, lang: str) -> dict:
    return texts.shown(place(workspace, profile), profile, PATTERNS, lang)


def accept(workspace: str, profile: dict, before: dict | None, lang: str) -> dict:
    """Das Profil so, wie es gespeichert wird. Beim Kopieren kommen die Übersetzungen der bisherigen Profile mit."""
    others = [place(workspace, p) for p in profiles.load_all(workspace)] + [f"template/{i}" for i in profiles.TEMPLATES]
    where = f"profile/{workspace}/{profile['id']}"
    return texts.accept(where, profile, before, PATTERNS, lang, copied_from=[o for o in others if o != where])


def lineage(workspace: str, profile: dict) -> dict:
    where = place(workspace, profile)
    return {"waiting": texts.waiting(where, profile, PATTERNS), "log": texts.log(where)}
