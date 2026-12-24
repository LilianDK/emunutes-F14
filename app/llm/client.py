"""Aufruf des LLM über die OpenAI-kompatible Schnittstelle /v1/chat/completions."""
import httpx

import config
import gate
import timecode
import tracing
from connection import Connection
from transcript import as_text

from .answer import join, parse_json, read_codings, read_overview, read_reduction, read_summaries
from .prompts import (coding_format, coding_messages, overview_format, overview_messages, reduction_format, reduction_messages,
                      response_schema, summary_format, summary_messages, theme_format, theme_messages)
from .themes import read_themes

CONTEXT_CHARS = 1500   # so viel Text davor bekommt das LLM als Kontexteinheit mit
THEME_TOKENS = 4000    # Grenze der Antwort beim Mitschnitt: Manche Modelle hören im JSON-Modus sonst nicht auf (nur noch Leerzeichen)

# Antwortformat, das ein Server versteht: vom strengsten zum einfachsten. Was funktioniert hat, bleibt gemerkt.
_FORMATS = ("json_schema", "json_object", None)
_works: dict[tuple[str, str], int] = {}


class BadAnswer(ValueError):
    """Das Modell hat auch auf Nachfrage nicht im verlangten Format geantwortet."""


async def find_themes(c: Connection, it: dict, meeting: dict, paragraphs: list[dict], context: list[dict],
                      notes: list[str]) -> tuple[list[dict], list[dict]]:
    """Erste Iteration: einen Abschnitt kodieren und die Themen fortschreiben. Kodierung und Zusammenfassung kommen in einer
    Antwort, damit der Mitschnitt Schritt hält. Liefert Themen und Kodierungen im neuen Stand."""
    schema, rule = theme_format()
    messages = theme_messages(it["profile"]["system_prompt"], rule, meeting, as_text(paragraphs),
                              as_text(context)[-CONTEXT_CHARS:], it["themes"])
    async with c.client(config.LLM_TIMEOUT) as client:
        return await _ask(client, c, "themen", messages, schema, rule,
                          lambda data: read_themes(data, paragraphs, it["themes"], it["codings"]), notes, THEME_TOKENS)


async def code(c: Connection, profile: dict, meeting: dict, paragraphs: list[dict], context: list[dict],
               notes: list[str], first: list[dict], names: dict[str, str]) -> list[dict]:
    """Zweite Iteration: einen Abschnitt nach dem Kategoriensystem kodieren. first: Ergebnis der ersten Iteration für diesen
    Abschnitt, names: Namen ihrer Themen."""
    categories, system_prompt = profile["categories"], profile["system_prompt"]
    schema, rule = coding_format(categories)
    earlier = "\n".join(_line({**k, "kategorie": names.get(k["kategorie"], k["kategorie"])}) for k in first)
    async with c.client(config.LLM_TIMEOUT) as client:
        return await _ask(client, c, "kodierung-2",
                          coding_messages(system_prompt, rule, meeting, as_text(paragraphs), as_text(context)[-CONTEXT_CHARS:], earlier),
                          schema, rule, lambda data: read_codings(data, paragraphs, categories), notes)


async def summarize(c: Connection, it: dict, meeting: dict, notes: list[str]) -> list[dict]:
    """Zusammenfassung je Kategorie: [{"kategorie", "text", "anzahl"}], anzahl = so viele Kodierungen stecken darin.
    An das LLM gehen nur neue Kodierungen und der bisherige Text, so bleibt die Anfrage auch bei langen Terminen klein."""
    categories, state = it["profile"]["categories"], {s["kategorie"]: dict(s) for s in it.get("summaries", [])}
    new = []
    for category in categories:
        key = category["key"]
        own = [k for k in it["codings"] if k["kategorie"] == key]
        done = state.get(key, {"anzahl": 0})["anzahl"]
        if not done and len(own) == 1:   # eine einzelne Aussage braucht keine Zusammenfassung
            state[key] = {"kategorie": key, "text": _sentence(own[0]), "anzahl": 1}
        else:
            new += own[done:]
    async with c.client(config.LLM_TIMEOUT) as client:
        for numbers, _ in _batches(new) if new else []:
            batch = [new[n - 1] for n in numbers]
            wanted = [category for category in categories if any(k["kategorie"] == category["key"] for k in batch)]
            keys = [category["key"] for category in wanted]
            schema, rule = summary_format(wanted)
            before = "\n".join(f"{key}: {state[key]['text']}" for key in keys if key in state)
            texts = await _ask(client, c, "je-kategorie",
                               summary_messages(it["profile"]["system_prompt"], rule, meeting, before, "\n".join(map(_line, batch))),
                               schema, rule, lambda data, keys=keys: read_summaries(data, keys), notes)
            for key in keys:
                own, old = [k for k in batch if k["kategorie"] == key], state.get(key, {"text": "", "anzahl": 0})
                # Hat das LLM eine Kategorie ausgelassen, stehen die Aussagen selbst da
                text = texts[key] or " ".join(filter(None, (old["text"], *map(_sentence, own))))
                state[key] = {"kategorie": key, "text": text, "anzahl": old["anzahl"] + len(own)}
    return [state[category["key"]] for category in categories if category["key"] in state]


def _sentence(k: dict) -> str:
    extra = ", ".join(filter(None, (k["verantwortlich"], k["frist"])))
    text = f"{k['paraphrase'].rstrip('.')} ({extra})" if extra else k["paraphrase"]
    return text if text.endswith((".", "!", "?")) else f"{text}."


async def reduce(c: Connection, profile: dict, meeting: dict, codings: list[dict], notes: list[str], themes: list[str] = ()) -> dict:
    """Protokoll aus den Kodierungen der zweiten Iteration. themes: Namen der Themen aus der ersten."""
    if not codings:
        empty = {"titel": "", "zusammenfassung": "In der Aufnahme wurden keine Aussagen gefunden, die zu den Kategorien passen."}
        return {**empty, "themen": [], "listen": []}
    categories, system_prompt = profile["categories"], profile["system_prompt"]
    schema, rule = reduction_format(categories)
    async with c.client(config.LLM_TIMEOUT) as client:
        reduced = [await _ask(client, c, "reduktion", reduction_messages(system_prompt, rule, meeting, "\n".join(lines), themes), schema, rule,
                              lambda data, numbers=numbers: read_reduction(data, codings, numbers, categories), notes)
                   for numbers, lines in _batches(codings)]
        if len(reduced) == 1:
            return reduced[0]
        summaries = "\n\n".join(f"{i}. {r['titel']}: {r['zusammenfassung']}" for i, r in enumerate(reduced, 1))
        schema, rule = overview_format()
        overview = await _ask(client, c, "reduktion", overview_messages(system_prompt, rule, meeting, summaries), schema, rule,
                              read_overview, notes)
    return join(reduced, overview)


def _line(k: dict) -> str:
    extra = "".join(f" | {name}: {k[key]}" for name, key in (("Wer", "verantwortlich"), ("Frist", "frist")) if k[key])
    time = "–" if k["zeit"] is None else timecode.label(k["zeit"])
    return f"{time} | {k['kategorie']} | {k['paraphrase']}{extra}"


def _batches(codings: list[dict]) -> list[tuple[list[int], list[str]]]:
    """Nummerierte Kodierungen in Portionen, die ins Kontextfenster passen."""
    batches, size = [([], [])], 0
    for n, k in enumerate(codings, 1):
        line = f"{n} | {_line(k)}"
        if batches[-1][0] and size + len(line) > config.LLM_MAX_CHARS:
            batches.append(([], []))
            size = 0
        batches[-1][0].append(n)
        batches[-1][1].append(line)
        size += len(line) + 1
    return batches


async def _ask(client: httpx.AsyncClient, c: Connection, name: str, messages: list[dict], schema: dict, rule: str, read,
               notes: list[str], max_tokens: int | None = None):
    payload = {"model": c.model, "messages": messages, "temperature": config.LLM_TEMPERATURE}
    if max_tokens:
        payload["max_tokens"] = max_tokens
    with tracing.observe(f"llm-{name}", as_type="generation", model=c.model, input=tracing.content(messages),
                         model_parameters={"temperature": config.LLM_TEMPERATURE},
                         metadata={"chars": sum(len(m["content"]) for m in messages)}) as gen:
        data = await _complete(client, c, payload, schema)
        try:
            result = read(parse_json(_content(data)))
        except ValueError:
            endless = _cut_off(data)
            if endless:   # im JSON-Modus nicht zum Ende gekommen: dieselbe Frage ohne response_format
                data = await _complete(client, c, payload, None)
            else:         # Modell hat ein eigenes Format erfunden: einmal mit klarer Korrektur nachfragen
                payload["messages"] = messages + [
                    {"role": "assistant", "content": _content(data)},
                    {"role": "user", "content": "Diese Antwort hat das falsche Format. " + rule}]
                data = await _complete(client, c, payload, schema)
            try:
                result = read(parse_json(_content(data)))
            except ValueError as exc:
                if _cut_off(data):
                    raise BadAnswer("abgeschnitten, das Kontextfenster des Modells ist zu klein. LLM_MAX_CHARS verkleinern "
                                    "oder den Kontext am Server vergrößern")
                raise BadAnswer(str(exc))
            if endless:
                _works[c.base_url, c.model] = len(_FORMATS) - 1
        usage = data.get("usage") or {}
        gen.update(output=tracing.content(_content(data)), usage_details=_usage(usage))
    _check_truncation(usage, messages, notes)
    return result


def _cut_off(data: dict) -> bool:
    return data["choices"][0].get("finish_reason") == "length"


def _check_truncation(usage: dict, messages: list[dict], notes: list[str]) -> None:
    """Ollama kürzt zu lange Prompts ohne Fehler. Ein Token sind im Deutschen etwa 3 bis 4 Zeichen, über 8 ist verdächtig."""
    tokens, chars = usage.get("prompt_tokens"), sum(len(m["content"]) for m in messages)
    note = ("Das LLM hat vermutlich nur einen Teil des Transkripts gelesen, sein Kontextfenster ist zu klein. "
            "Kontext am Server vergrößern (Ollama: OLLAMA_CONTEXT_LENGTH) oder LLM_MAX_CHARS verkleinern.")
    if isinstance(tokens, int) and 0 < tokens < chars / 8 and note not in notes:
        notes.append(note)


def _content(data: dict) -> str:
    try:
        return data["choices"][0]["message"].get("content") or ""
    except (KeyError, IndexError, TypeError, AttributeError):
        raise ValueError("keine OpenAI-kompatible Antwort")


def _usage(usage: dict) -> dict | None:
    pairs = {"input": usage.get("prompt_tokens"), "output": usage.get("completion_tokens"), "total": usage.get("total_tokens")}
    return {k: v for k, v in pairs.items() if isinstance(v, int)} or None


async def _complete(client: httpx.AsyncClient, c: Connection, payload: dict, schema: dict | None) -> dict:
    """schema: None = ohne response_format fragen."""
    server = c.base_url, c.model
    plain = len(_FORMATS) - 1
    start = _works.get(server, 0) if config.LLM_JSON_MODE and schema else plain
    for i in range(start, plain + 1):
        body = dict(payload)
        if _FORMATS[i]:
            body["response_format"] = response_schema(schema) if _FORMATS[i] == "json_schema" else {"type": _FORMATS[i]}
        async with gate.llm:
            r = await client.post(f"{c.base_url}/chat/completions", json=body, headers=c.headers())
        # Unbekanntes response_format melden Server verschieden, manche auch mit 500: dann das einfachere versuchen
        if r.status_code not in (400, 422, 500, 501) or i == plain:
            break
    r.raise_for_status()
    if i > start:
        _works[server] = i
    return r.json()
