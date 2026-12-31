"""Englische Oberfläche: Zu jedem Text der Seite und zu jeder Meldung des Servers gibt es eine Übersetzung mit denselben Platzhaltern."""
import ast
import json
import re
from html.parser import HTMLParser
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
STATIC = APP / "static"
DICTIONARY = STATIC / "js/lang-en.js"
PAGES = ["index.html"]
# In beiden Sprachen gleich: Namen und Fachwörter
SAME = {"Release Notes", "Status", "emunutes-F14"}
# Meldungen, die nicht in der Oberfläche erscheinen
INTERNAL = set()


def english() -> dict[str, str]:
    pairs = re.findall(r'^\s*("(?:[^"\\]|\\.)*"): ("(?:[^"\\]|\\.)*"),?$', DICTIONARY.read_text(encoding="utf-8"), re.M)
    return {json.loads(german): json.loads(text) for german, text in pairs}


def shape(text: str) -> str:
    return re.sub(r"\{\w*\}", "{}", re.sub(r"\s+", " ", text)).strip()


class PageTexts(HTMLParser):
    """Sichtbare Texte und Beschriftungen einer Seite, ohne translate="no"."""
    VOID = {"meta", "link", "input", "br", "img", "hr", "source", "path", "circle", "rect", "line", "use", "ellipse", "polyline", "polygon", "stop"}

    def __init__(self):
        super().__init__()
        self.skipped, self.found = [], set()

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        skip = tag in ("script", "style") or attrs.get("translate") == "no"
        if not skip and not any(self.skipped):
            self.found |= {attrs[name] for name in ("title", "aria-label", "placeholder", "alt") if attrs.get(name)}
        if tag not in self.VOID:
            self.skipped.append(skip)

    def handle_startendtag(self, tag, attrs):
        pass

    def handle_endtag(self, tag):
        if tag not in self.VOID:
            self.skipped.pop()

    def handle_data(self, data):
        if not any(self.skipped):
            self.found.add(data)


def page_texts() -> set[str]:
    found = set()
    for page in PAGES:
        parser = PageTexts()
        parser.feed((STATIC / page).read_text(encoding="utf-8"))
        found |= {shape(text) for text in parser.found if re.search(r"[A-Za-zÄÖÜäöü]{2}", text)}
    return found


def _sentence(node) -> str | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        return "".join(part.value if isinstance(part, ast.Constant) else "{}" for part in node.values)
    return None


def server_messages() -> dict[str, str]:
    """Sätze aus „raise …("…")“: Text mit {} -> Datei."""
    found = {}
    for file in APP.rglob("*.py"):
        if "tests" in file.parts:
            continue
        for node in ast.walk(ast.parse(file.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Raise) and isinstance(node.exc, ast.Call):
                for arg in [*node.exc.args, *(k.value for k in node.exc.keywords)]:
                    text = _sentence(arg)
                    if text and " " in text and re.search(r"[.?!]$", text):
                        found[shape(text)] = file.name
    return found


def test_every_text_of_the_page_has_an_english_one():
    known = {shape(text) for text in english()}
    assert len(known) > 100
    assert not page_texts() - known - SAME


def test_placeholders_stand_on_both_sides():
    wrong = [german for german, text in english().items() if set(re.findall(r"\{\w+\}", german)) != set(re.findall(r"\{\w+\}", text)) or not text.strip()]
    assert not wrong


def test_messages_of_the_server_have_an_english_one():
    known = {shape(text) for text in english()}
    assert server_messages()
    assert not {text: file for text, file in server_messages().items() if text not in known and text not in INTERNAL}


def test_release_notes_have_the_same_versions():
    versions = [re.findall(r"^### (\d\S*)", (APP / name).read_text(encoding="utf-8"), re.M) for name in ("RELEASE_NOTES.md", "RELEASE_NOTES.en.md")]
    assert versions[0] == versions[1]
    assert versions[0][0] == (APP / "VERSION").read_text(encoding="utf-8").strip()
