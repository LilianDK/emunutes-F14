"""Kategoriensystem der strukturierenden Inhaltsanalyse nach Mayring.

Jede Kategorie hat Definition, Ankerbeispiel und Kodierregel. Der Standardsatz lässt sich in der Oberfläche anpassen. Die
Form legt fest, wie die Kategorie im Protokoll erscheint. Themen sind keine feste Kategorie: Sie entstehen bei der Reduktion
induktiv aus den Kategorien mit der Form "themen".
"""
import re
from typing import Literal

from pydantic import BaseModel, Field, field_validator

FORMS = {"liste": "Liste", "aufgaben": "Tabelle mit Zuständigkeit und Frist", "themen": "Nach Themen gebündelt"}
QUESTION = "offene_frage"   # nur diese Kategorie kann durch eine spätere Aussage erledigt sein
_PLURAL = {"Beschluss": "Beschlüsse", "Aufgabe": "Aufgaben", "Offene Frage": "Offene Fragen"}

DEFAULT = [
    {"key": "beschluss", "name": "Beschluss", "form": "liste",
     "definition": "Festlegung, der die Runde zugestimmt hat oder die von einer befugten Person getroffen wurde.",
     "example": "Dann ziehen wir am zwölften Januar um. Ja, so machen wir das.",
     "rule": "Nur wenn die Entscheidung im Text erkennbar gefallen ist. Im Zweifel „Information“."},
    {"key": "aufgabe", "name": "Aufgabe", "form": "aufgaben",
     "definition": "Handlung, die eine Person oder Gruppe nach der Besprechung ausführen soll.",
     "example": "Jana, schreibst du bitte bis Freitag die Ankündigung?",
     "rule": "Zuständige Person und Frist nur, wenn sie genannt sind. Bloße Ideen ohne Auftrag sind „Information“."},
    {"key": QUESTION, "name": "Offene Frage", "form": "liste",
     "definition": "Punkt, der in der Besprechung ungeklärt geblieben ist oder vertagt wurde.",
     "example": "Offen ist noch, wer am Wochenende in Bereitschaft ist.",
     "rule": "Fragen, die gleich danach beantwortet werden, nicht kodieren."},
    {"key": "information", "name": "Information", "form": "themen",
     "definition": "Sachstand, Ergebnis, Begründung oder Einschätzung, die für das Verständnis der Besprechung nötig ist.",
     "example": "Der neue Server ist geliefert, die Installation dauert zwei Tage.",
     "rule": "Auch Vorschläge und Meinungen, solange nichts entschieden ist. Smalltalk und Wiederholungen nicht kodieren."},
]


class Category(BaseModel):
    key: str = Field("", pattern=r"^[a-z0-9_]{0,40}$")   # bleibt beim Umbenennen gleich, leer = neu
    name: str = Field(min_length=1, max_length=40)  # Name der Kategorie
    form: Literal["liste", "aufgaben", "themen"] = "liste"  # wie die Kategorie im Protokoll erscheint, siehe FORMS
    definition: str = Field(min_length=1, max_length=1000)  # was unter die Kategorie fällt, Übersetzungen sind oft länger als die 500 Zeichen des Formulars
    example: str = Field("", max_length=1000)  # Ankerbeispiel: typische Aussage
    rule: str = Field("", max_length=1000)  # Kodierregel: Abgrenzung zu anderen Kategorien

    @field_validator("name", "definition", "example", "rule", mode="before")
    @classmethod
    def one_line(cls, value):
        return " ".join(value.split()) if isinstance(value, str) else value


def slug(name: str) -> str:
    text = name.lower()
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        text = text.replace(a, b)
    return re.sub(r"[^a-z0-9]+", "_", text).strip("_")[:36] or "kategorie"


def with_keys(categories: list[Category]) -> list[dict]:
    """Neuen Kategorien einen eindeutigen Schlüssel geben."""
    used, result = {c.key for c in categories if c.key}, []
    for c in categories:
        key = c.key
        if not key:
            base = key = slug(c.name)
            n = 2
            while key in used:
                key, n = f"{base}_{n}", n + 1
            used.add(key)
        result.append({**c.model_dump(), "key": key})
    return result


def heading(category: dict) -> str:
    return _PLURAL.get(category["name"], category["name"])


def as_text(categories: list[dict]) -> str:
    lines = []
    for c in categories:
        lines.append(f'- "{c["key"]}" ({c["name"]}): {c["definition"]}')
        if c["example"]:
            lines.append(f"  Ankerbeispiel: „{c['example']}“")
        if c["rule"]:
            lines.append(f"  Kodierregel: {c['rule']}")
    return "\n".join(lines)
