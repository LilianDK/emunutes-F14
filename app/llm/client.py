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
                      response_schema, summary_format, summary_messages)

CONTEXT_CHARS = 1500   # so viel Text davor bekommt das LLM als Kontexteinheit mit


async def code(c: Connection, profile: dict, meeting: dict, paragraphs: list[dict], context: list[dict],
               notes: list[str], first: list[dict] | None = None) -> list[dict]:
    """Einen Abschnitt kodieren. first: Ergebnis der ersten Iteration für diesen Abschnitt, dann wird es überarbeitet."""
    categories, system_prompt = profile["categories"], profile["system_prompt"]
    schema, rule = coding_format(categories)
    before = as_text(context)[-CONTEXT_CHARS:]
    earlier = None if first is None else "\n".join(_line(k) for k in first)
    async with c.client(config.LLM_TIMEOUT) as client:
        return await _ask(client, c, "kodierung-1" if first is None else "kodierung-2",
                          coding_messages(system_prompt, rule, meeting, as_text(paragraphs), before, earlier), schema, rule,
                          lambda data: read_codings(data, paragraphs, categories), notes)


def outdated(it: dict) -> bool:
    """Fehlen in den Zusammenfassungen je Kategorie noch Kodierungen?"""
    return sum(s["anzahl"] for s in it.get("summaries", [])) < len(it["codings"])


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


async def reduce(c: Connection, profile: dict, meeting: dict, codings: list[dict], notes: list[str]) -> dict:
    """Protokoll aus den Kodierungen der zweiten Iteration."""
    if not codings:
        empty = {"titel": "", "zusammenfassung": "In der Aufnahme wurden keine Aussagen gefunden, die zu den Kategorien passen."}
        return {**empty, "themen": [], "listen": []}
    categories, system_prompt = profile["categories"], profile["system_prompt"]
    schema, rule = reduction_format(categories)
    async with c.client(config.LLM_TIMEOUT) as client:
        reduced = [await _ask(client, c, "reduktion", reduction_messages(system_prompt, rule, meeting, "\n".join(lines)), schema, rule,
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


async def _ask(client: httpx.AsyncClient, c: Connection, name: str, messages: list[dict], schema: dict, rule: str, read, notes: list[str]):
    payload = {"model": c.model, "messages": messages, "temperature": config.LLM_TEMPERATURE}
    if config.LLM_JSON_MODE:
        payload["response_format"] = response_schema(schema)
    with tracing.observe(f"llm-{name}", as_type="generation", model=c.model, input=tracing.content(messages),
                         model_parameters={"temperature": config.LLM_TEMPERATURE},
                         metadata={"chars": sum(len(m["content"]) for m in messages)}) as gen:
        data = await _complete(client, c, payload)
        try:
            result = read(parse_json(_content(data)))
        except ValueError:
            # Modell hat ein eigenes Format erfunden: einmal mit klarer Korrektur nachfragen
            payload["messages"] = messages + [
                {"role": "assistant", "content": _content(data)},
                {"role": "user", "content": "Diese Antwort hat das falsche Format. " + rule}]
            data = await _complete(client, c, payload)
            try:
                result = read(parse_json(_content(data)))
            except ValueError:
                if data["choices"][0].get("finish_reason") == "length":
                    raise ValueError("abgeschnitten, das Kontextfenster des Modells ist zu klein. LLM_MAX_CHARS verkleinern "
                                     "oder den Kontext am Server vergrößern")
                raise
        usage = data.get("usage") or {}
        gen.update(output=tracing.content(_content(data)), usage_details=_usage(usage))
    _check_truncation(usage, messages, notes)
    return result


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


async def _complete(client: httpx.AsyncClient, c: Connection, payload: dict) -> dict:
    async def post():
        async with gate.llm:
            return await client.post(f"{c.base_url}/chat/completions", json=payload, headers=c.headers())

    r = await post()
    if r.status_code in (400, 422) and payload.get("response_format", {}).get("type") == "json_schema":
        payload["response_format"] = {"type": "json_object"}  # Server kennt kein JSON-Schema: einfacher JSON-Modus
        r = await post()
    r.raise_for_status()
    return r.json()
