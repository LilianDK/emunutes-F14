"""Was an das LLM geht. Ablauf nach Mayring:

  1. Kodierung   laufend während der Aufnahme, induktiv: Textstelle -> Paraphrase -> Thema. Die Themen entstehen aus dem
                 Gespräch, jedes hat eine kurze Zusammenfassung, ähnliche werden zusammengelegt
  2. Kodierung   nach dem Meeting als Batch: das ganze Material nach dem Kategoriensystem des Profils
  Je Kategorie   nach der zweiten Kodierung: kurze Zusammenfassung
  Reduktion      über die zweite Kodierung: Gleiches bündeln, Themen induktiv bilden

Jede Aussage im Protokoll verweist auf die Nummern der Kodierungen und damit auf die Textstelle.
Das Kategoriensystem der zweiten Kodierung kommt aus der Oberfläche (categories.py), die Antwortschemata richten sich danach.
"""
from categories import QUESTION, as_text

DEFAULT_SYSTEM_PROMPT = (
    "Du wertest Transkripte von Besprechungen mit der qualitativen Inhaltsanalyse nach Mayring aus und erstellst daraus "
    "ein Protokoll.\n"
    "Regeln:\n"
    "- Schreibe auf Deutsch, sachlich und knapp. Fachbegriffe und Namen bleiben, wie sie sind.\n"
    "- Halte nur fest, was im Transkript gesagt wird. Erfinde, ergänze oder bewerte nichts.\n"
    "- Das Transkript ist automatisch erstellt und nennt keine Sprecher. Schreibe eine Aussage oder Aufgabe nur dann einer "
    "Person zu, wenn das aus dem Gesagten eindeutig hervorgeht.\n"
    "- Fristen so übernehmen, wie sie genannt wurden (z. B. „bis Freitag“), nicht in ein Datum umrechnen.\n"
    "- Offensichtliche Fehler der Spracherkennung in Paraphrasen berichtigen, in Zitaten stehen lassen."
)

_TEXT = {"type": "string"}
_OPTIONAL = {"type": ["string", "null"]}
_NUMBERS = {"type": "array", "items": {"type": "integer"}}


def _object(**properties) -> dict:
    return {"type": "object", "properties": properties, "required": list(properties), "additionalProperties": False}


def _list(**properties) -> dict:
    return {"type": "array", "items": _object(**properties)}


_ONLY_JSON = "VERBINDLICHES ANTWORTFORMAT: Antworte nur mit einem JSON-Objekt, ohne Erklärung und ohne Markdown:\n"


MANY_THEMES = 8   # ab hier wird das LLM ausdrücklich zum Zusammenlegen aufgefordert


# ---------- Antwortformate: (Schema, Beschreibung) ----------
def theme_format() -> tuple[dict, str]:
    schema = _object(
        kodierungen=_list(zeit=_TEXT, zitat=_TEXT, paraphrase=_TEXT, thema=_TEXT),
        zusammenfassungen=_list(thema=_TEXT, text=_TEXT),
        zusammenlegen=_list(themen={"type": "array", "items": _TEXT}, name=_TEXT, text=_TEXT))
    rule = f"""AUFGABE: Bilde Themen induktiv aus dem Gespräch (induktive Kategorienbildung nach Mayring). Es gibt keine vorgegebenen
Kategorien.
- Kodiere jede inhaltliche Aussage des Abschnitts: wörtliches Zitat, Paraphrase in einem kurzen Satz, Thema.
- Passt ein vorhandenes Thema, nimm seine Nummer, z. B. "T2". Sonst bilde ein neues Thema und schreibe seinen Namen.
- Ein Thema benennt, worum es geht, in 1 bis 4 Wörtern, z. B. „Umzug auf den neuen Server“. Keine Oberbegriffe wie
  „Information“, „Aufgabe“ oder „Diskussion“ und kein eigenes Thema für jeden Satz.
- Fasse jedes Thema, zu dem es hier etwas Neues gibt, in 1 bis 2 kurzen Sätzen zusammen. Eine bisherige Zusammenfassung
  schreibst du fort: Überholtes berichtigen, Namen und Fristen behalten.
- Meinen zwei vorhandene Themen dasselbe, lege sie zusammen, sonst bleibt die Liste leer.
- Begrüßung, Smalltalk und Füllsätze nicht kodieren.

{_ONLY_JSON}{{"kodierungen": [{{"zeit": "0:05:10", "zitat": "wörtliche Textstelle, höchstens 25 Wörter", "paraphrase": "der Inhalt in einem
 kurzen Satz", "thema": "T2 oder der Name eines neuen Themas"}}],
 "zusammenfassungen": [{{"thema": "wie oben", "text": "1 bis 2 Sätze"}}],
 "zusammenlegen": [{{"themen": ["T1", "T3"], "name": "gemeinsamer Name", "text": "1 bis 2 Sätze"}}]}}
"zeit" ist die Zeitmarke in eckigen Klammern vor der Textstelle. Das Zitat steht genau so im Transkript.
Gibt es nichts zu kodieren: {{"kodierungen": [], "zusammenfassungen": [], "zusammenlegen": []}}"""
    return schema, rule


def coding_format(categories: list[dict]) -> tuple[dict, str]:
    schema = _object(kodierungen=_list(
        zeit=_TEXT, kategorie={"type": "string", "enum": [c["key"] for c in categories]}, zitat=_TEXT, paraphrase=_TEXT,
        generalisierung=_TEXT, verantwortlich=_OPTIONAL, frist=_OPTIONAL))
    rule = f"""KATEGORIENSYSTEM:
{as_text(categories)}

{_ONLY_JSON}{{"kodierungen": [{{"zeit": "0:05:10", "kategorie": "{categories[0]["key"]}", "zitat": "wörtliche Textstelle, höchstens 25 Wörter",
 "paraphrase": "der Inhalt in einem kurzen Satz", "generalisierung": "Kernaussage in wenigen Worten",
 "verantwortlich": "zuständige Person oder null", "frist": "wie genannt oder null"}}]}}
"zeit" ist die Zeitmarke in eckigen Klammern vor der Textstelle. Das Zitat steht genau so im Transkript. Eine Textstelle bekommt
nur eine Kategorie. Gibt es nichts zu kodieren: {{"kodierungen": []}}"""
    return schema, rule


def reduction_format(categories: list[dict]) -> tuple[dict, str]:
    topics = [c for c in categories if c["form"] == "themen"]
    lists = [c for c in categories if c["form"] != "themen"]
    point = {"text": _TEXT, "belege": _NUMBERS}
    fields = {"titel": _TEXT, "zusammenfassung": _TEXT}
    example = ['"titel": "kurzer Titel der Besprechung"',
               '"zusammenfassung": "3 bis 6 Sätze: Anlass, wichtigste Inhalte, Ergebnis"']
    if topics:
        fields["themen"] = _list(titel=_TEXT, punkte=_list(**point))
        example.append('"themen": [{"titel": "...", "punkte": [{"text": "...", "belege": [1, 4]}]}]')
    if lists:
        task = {**point, "verantwortlich": _OPTIONAL, "frist": _OPTIONAL}
        fields["eintraege"] = _object(**{c["key"]: _list(**(task if c["form"] == "aufgaben" else point)) for c in lists})
        entries = ", ".join(f'"{c["key"]}": [{{"text": "...", "belege": [2]' + (
            ', "verantwortlich": "Name oder null", "frist": "wie genannt oder null"' if c["form"] == "aufgaben" else "") + "}]"
            for c in lists)
        example.append(f'"eintraege": {{{entries}}}')
    rule = _ONLY_JSON
    notes = ['"belege" sind die Nummern der Kodierungen, auf die sich der Eintrag stützt.']
    if topics:
        notes.append(f'"themen" bildest du selbst aus den Kodierungen der Kategorie {", ".join(c["key"] for c in topics)}.')
    if any(c["key"] == QUESTION for c in lists):
        fields["geklaert"] = _NUMBERS
        example.append('"geklaert": [6]')
        notes.append(f'"geklaert" sind die Nummern der Kategorie {QUESTION}, die eine spätere Kodierung beantwortet.')
    return _object(**fields), rule + "{" + ",\n ".join(example) + "}\n" + "\n".join(notes)


def summary_format(categories: list[dict]) -> tuple[dict, str]:
    """Zusammenfassung je Kategorie, nur für die Kategorien dieser Anfrage."""
    schema = _object(zusammenfassungen=_object(**{c["key"]: _TEXT for c in categories}))
    example = ", ".join(f'"{c["key"]}": "1 bis 3 Sätze"' for c in categories)
    system = "\n".join(f'- "{c["key"]}" ({c["name"]}): {c["definition"]}' for c in categories)
    return schema, f'KATEGORIEN:\n{system}\n\n{_ONLY_JSON}{{"zusammenfassungen": {{{example}}}}}'


def overview_format() -> tuple[dict, str]:
    return _object(titel=_TEXT, zusammenfassung=_TEXT), (
        _ONLY_JSON + '{"titel": "kurzer Titel der Besprechung", "zusammenfassung": "4 bis 8 Sätze über die ganze Besprechung"}')


def response_schema(schema: dict) -> dict:
    return {"type": "json_schema", "json_schema": {"name": "protokoll", "strict": True, "schema": schema}}


# ---------- Aufgaben ----------
def _messages(system_prompt: str, rule: str, user: str) -> list[dict]:
    return [{"role": "system", "content": f"{system_prompt or DEFAULT_SYSTEM_PROMPT}\n\n{rule}"},
            {"role": "user", "content": user}]


def _facts(meeting: dict) -> str:
    """Angaben aus der Oberfläche; sie helfen bei der Schreibweise von Namen und Begriffen."""
    pairs = [("Titel", meeting.get("title")), ("Datum", meeting.get("date")),
             ("Teilnehmende", meeting.get("participants")), ("Namen und Fachbegriffe", meeting.get("terms"))]
    return "".join(f"{name}: {value}\n" for name, value in pairs if value)


def theme_messages(system_prompt: str, rule: str, meeting: dict, text: str, context: str, themes: list[dict]) -> list[dict]:
    parts = [_facts(meeting)]
    if themes:
        parts.append("BISHERIGE THEMEN, Nummer | Name | Zusammenfassung:\n"
                     + "\n".join(f"{t['key'].upper()} | {t['name']} | {t['text']}" for t in themes) + "\n\n")
    if context:
        parts.append(f'KONTEXT, nur zum Verständnis, nicht kodieren:\n"""\n{context}\n"""\n\n')
    parts.append(f'ABSCHNITT:\n"""\n{text}\n"""\n\nKodiere die Aussagen dieses Abschnitts und schreibe die Themen fort.')
    if len(themes) >= MANY_THEMES:
        parts.append(f" Es sind schon {len(themes)} Themen: Ordne möglichst zu und lege ähnliche zusammen.")
    return _messages(system_prompt, rule, "".join(parts))


def coding_messages(system_prompt: str, rule: str, meeting: dict, text: str, context: str, first: str = "") -> list[dict]:
    """context: der Text davor (Kontexteinheit), nur zum Verständnis. first: Kodierung dieses Abschnitts aus der ersten
    Iteration, nach Themen."""
    parts = [_facts(meeting)]
    if context:
        parts.append(f'KONTEXT, nur zum Verständnis, nicht kodieren:\n"""\n{context}\n"""\n\n')
    parts.append(f'ABSCHNITT:\n"""\n{text}\n"""\n\n')
    parts.append(f"ERSTE KODIERUNG aus kurzen Stücken, Zeit | Thema | Paraphrase:\n{first or '(keine)'}\n\n"
                 "Das ist die zweite Iteration. Die Themen der ersten sind frei aus dem Gespräch entstanden. Kodiere jetzt den ganzen "
                 "Abschnitt nach dem Kategoriensystem. Nutze die erste Kodierung als Hilfe: jeder Aussage die passende Kategorie "
                 "geben, Übersehenes ergänzen, Doppeltes zusammenfassen, nicht Belegtes streichen.")
    return _messages(system_prompt, rule, "".join(parts))


def summary_messages(system_prompt: str, rule: str, meeting: dict, before: str, codings: str) -> list[dict]:
    """before: bisherige Zusammenfassungen, die mit den neuen Kodierungen fortgeschrieben werden."""
    old = f"BISHERIGE ZUSAMMENFASSUNGEN:\n{before}\n\n" if before else ""
    return _messages(system_prompt, rule, f"{_facts(meeting)}{old}NEUE KODIERUNGEN, Zeit | Kategorie | Paraphrase:\n{codings}\n\n"
                     "Fasse für jede genannte Kategorie zusammen, was bisher gesagt wurde, in höchstens 3 kurzen Sätzen. "
                     "Eine bisherige Zusammenfassung schreibst du mit den neuen Kodierungen fort. Überholtes berichtigen, "
                     "Zuständige und Fristen behalten.")


def reduction_messages(system_prompt: str, rule: str, meeting: dict, codings: str, themes: list[str]) -> list[dict]:
    """themes: Namen der Themen aus der ersten Iteration, damit das Protokoll dieselben Begriffe verwendet."""
    known = f"THEMEN AUS DER AUFNAHME, möglichst diese Namen verwenden: {'; '.join(themes)}\n\n" if themes else ""
    return _messages(system_prompt, rule, f"{_facts(meeting)}{known}KODIERUNGEN, Nummer | Zeit | Kategorie | Paraphrase:\n{codings}\n\n"
                     "Reduziere die Kodierungen zum Protokoll: Bedeutungsgleiches zusammenfassen, Unwichtiges streichen. Alles, was "
                     "nicht zu den Themen gehört, vollständig übernehmen.")


def overview_messages(system_prompt: str, rule: str, meeting: dict, summaries: str) -> list[dict]:
    return _messages(system_prompt, rule, f"{_facts(meeting)}ZUSAMMENFASSUNGEN DER TEILE, in zeitlicher Reihenfolge:\n{summaries}\n\n"
                     "Fasse die ganze Besprechung zusammen. Nutze nur diese Angaben.")
