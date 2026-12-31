"""Both languages of the texts in an application that keeps its data as JSON documents. The rules are in bilingual.py.

The documents of the app keep the German wording. The English wording and the lineage are beside them in one SQLite file. A translation
belongs to a wording, not to a position. Lists can therefore be sorted, extended and shortened without mixing up translations.
As long as there is no German version of an English entry, the document holds the English original.

Which fields are texts is said with patterns such as "categories.*.definition", where * stands for every element of a list.
"""
from __future__ import annotations

import copy
import sqlite3
import threading
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Iterable, Sequence

if __package__:
    from . import bilingual
else:
    import bilingual

Document = tuple[str, dict, Sequence[str]]   # place ("kind/id"), content, patterns of its texts
FIELDS = "place, hash, source, de, en, state, model, prompt_version, user, at"
KEEP = timedelta(hours=1)   # a wording that is in no document is only forgotten after this time, its document may still be being saved
SCHEMA = f"""
CREATE TABLE IF NOT EXISTS wordings (
  place TEXT NOT NULL, hash TEXT NOT NULL, source TEXT NOT NULL, de TEXT NOT NULL, en TEXT NOT NULL, state TEXT NOT NULL,
  model TEXT NOT NULL, prompt_version TEXT NOT NULL, user TEXT NOT NULL, at TEXT NOT NULL, PRIMARY KEY (place, source, hash));
CREATE TABLE IF NOT EXISTS log (id INTEGER PRIMARY KEY AUTOINCREMENT, {FIELDS});
CREATE INDEX IF NOT EXISTS log_place ON log (place);
"""


def change(content: Any, patterns: Iterable[str], new: Callable[[str], str]) -> Any:
    """A copy of the content in which every text that matches a pattern went through `new`."""
    result = copy.deepcopy(content)
    for pattern in patterns:
        _walk(result, pattern.split("."), new)
    return result


def _walk(node: Any, path: list[str], new: Callable[[str], str]) -> None:
    head, rest = path[0], path[1:]
    if head == "*":
        keys = range(len(node)) if isinstance(node, list) else list(node) if isinstance(node, dict) else []
    else:
        keys = [head] if isinstance(node, dict) and head in node else []
    for key in keys:
        if rest:
            _walk(node[key], rest, new)
        elif isinstance(node[key], str) and node[key].strip():
            node[key] = new(node[key])


def texts(content: Any, patterns: Iterable[str]) -> list[str]:
    found: list[str] = []
    change(content, patterns, lambda text: found.append(text) or text)
    return found


class Texts:
    """`documents` lists everything that is stored now. `replace(place, new)` runs `new` over the texts of one stored document."""

    def __init__(self, path: Callable[[], Path], documents: Callable[[], Iterable[Document]],
                 replace: Callable[[str, Callable[[str], str]], None]):
        self.path, self.documents, self.replace = path, documents, replace
        self.lock = threading.RLock()

    def _db(self) -> sqlite3.Connection:
        path = self.path()
        path.parent.mkdir(parents=True, exist_ok=True)
        con = sqlite3.connect(path, timeout=10)
        con.row_factory = sqlite3.Row
        con.executescript(SCHEMA)
        return con

    def _rows(self, place: str) -> list[dict]:
        with self.lock, closing(self._db()) as con:
            return [dict(row) for row in con.execute(f"SELECT {FIELDS} FROM wordings WHERE place = ? ORDER BY at", (place,))]

    # ---------- For the endpoints of the app ----------
    def shown(self, place: str, content: Any, patterns: Sequence[str], lang: str) -> Any:
        """The content in the language of the reader. What is not translated yet stays in the original."""
        if lang != "en":
            return content
        english = {row["de"]: row["en"] for row in self._rows(place) if row["de"] and row["en"]}
        return change(content, patterns, lambda text: english.get(text, text))

    def accept(self, place: str, new: Any, old: Any, patterns: Sequence[str], lang: str, user: str = "",
               copied_from: Iterable[str] = ()) -> Any:
        """What the app has to store after someone saved `new` in the language `lang`. `old` is the stored content or None.

        Only wordings that are new count as input. A form that shows a text in either language can be saved again without any effect.
        `copied_from` names places the content may come from, for example a template. Their translations are taken over."""
        rows = {row["en"]: row for other in (*copied_from, place) for row in self._rows(other) if row["de"] and row["en"]}
        rows.update({row["de"]: row for row in list(rows.values())})
        known = {text: row["de"] for text, row in rows.items()}
        before = texts(old, patterns) if old is not None else []
        known.update({text: text for text in before})
        fresh: list[dict] = []

        def stored(text: str) -> str:
            if text in rows and rows[text]["place"] != place:
                fresh.append(rows[text])
            if text in known:
                return known[text]
            if bilingual.needs_translation(text):
                fresh.append(bilingual.changed({"source": lang, "de": "", "en": ""}, "", text, lang, user))
            return text

        result = change(new, patterns, stored)
        with self.lock, closing(self._db()) as con, con:
            for entry in fresh:
                self._put(con, place, entry)
        return result

    def log(self, place: str) -> list[dict]:
        """Lineage of the translations of one document, newest first."""
        with self.lock, closing(self._db()) as con:
            return [dict(row) for row in con.execute(f"SELECT {FIELDS} FROM log WHERE place = ? ORDER BY id DESC", (place,))]

    def waiting(self, place: str, content: Any, patterns: Sequence[str]) -> int:
        """How many texts of the document have no other version yet."""
        done = {row["de"] for row in self._rows(place) if row["de"] and row["en"]}
        return len({text for text in texts(content, patterns) if bilingual.needs_translation(text)} - done)

    # ---------- For the background run, see bilingual.Store ----------
    @staticmethod
    def _put(con: sqlite3.Connection, place: str, entry: dict) -> None:
        names = FIELDS.split(", ")
        con.execute(f"INSERT OR REPLACE INTO wordings ({FIELDS}) VALUES ({', '.join('?' * len(names))})",
                    [place if name == "place" else entry[name] for name in names])

    def pending(self) -> list[tuple[str, dict]]:
        stored = {place: set(texts(content, patterns)) for place, content, patterns in self.documents()}
        old = (datetime.now(timezone.utc) - KEEP).isoformat(timespec="seconds")
        result = []
        with self.lock, closing(self._db()) as con, con:
            rows: dict[str, list[dict]] = {}
            for row in con.execute(f"SELECT {FIELDS} FROM wordings ORDER BY at"):
                rows.setdefault(row["place"], []).append(dict(row))
            for place, entries in rows.items():
                for entry in entries:
                    if entry["at"] < old and not {entry["de"], entry["en"]} & stored.get(place, set()):
                        con.execute("DELETE FROM wordings WHERE place = ? AND source = ? AND hash = ?", (place, entry["source"], entry["hash"]))
            for (place,) in con.execute("SELECT DISTINCT place FROM log").fetchall():
                if place not in stored:   # the document was deleted, its texts must not live on in the log
                    con.execute("DELETE FROM log WHERE place = ?", (place,))
                    con.execute("DELETE FROM wordings WHERE place = ?", (place,))
            for place, wordings in stored.items():
                entries = rows.get(place, [])
                known = {entry[lang] for entry in entries for lang in ("de", "en")}
                for text in wordings - known:   # from before this function, or changed past it: counts as German
                    if bilingual.needs_translation(text):
                        entry = bilingual.adopted(text)
                        self._put(con, place, entry)
                        entries = [*entries, {**entry, "place": place}]
                result += [entry for entry in entries if entry["state"] == bilingual.PENDING and entry[entry["source"]] in wordings]
        result.sort(key=lambda entry: entry["at"])
        # The name for the server log is only the kind of document: an id can say something about people
        return [(f"{entry['place'].split('/')[0]}", entry) for entry in result]

    def finish(self, _kind: str, entry: dict) -> bool:
        place, source = entry["place"], entry["source"]
        found = False

        def new(text: str) -> str:
            nonlocal found
            found = found or text == entry[source]
            return entry["de"] if text == entry[source] else text

        with self.lock:
            if source == "en":
                self.replace(place, new)
            else:
                found = any(entry["de"] in texts(content, patterns) for key, content, patterns in self.documents() if key == place)
            if not found:
                return False
            with closing(self._db()) as con, con:
                self._put(con, place, entry)
                names = FIELDS.split(", ")
                con.execute(f"INSERT INTO log ({FIELDS}) VALUES ({', '.join('?' * len(names))})", [entry[name] for name in names])
        return True
