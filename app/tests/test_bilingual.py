"""Inputs in two languages: rules, lineage and catching up. The model is a function here."""
import logging

import pytest

import bilingual
import bilingual_texts

DE, EN = "Der Server steht im Keller.", "The server is in the basement."
DE2, EN2 = "Der Server steht jetzt im Dachgeschoss.", "The server is now in the attic."
ANSWERS = {DE: EN, EN: DE, DE2: EN2, EN2: DE2}
PATTERNS = ("title", "items.*.text")


def source(prompt):
    return prompt.split("<text>\n", 2)[-1].rsplit("\n</text>", 1)[0]


class App:
    """A tiny application with its documents in memory."""

    def __init__(self, folder):
        self.data = {}
        self.texts = bilingual_texts.Texts(lambda: folder / "translations.db", self.documents, self.replace)

    def documents(self):
        return [(place, content, PATTERNS) for place, content in self.data.items()]

    def replace(self, place, new):
        if place in self.data:
            self.data[place] = bilingual_texts.change(self.data[place], PATTERNS, new)

    def save(self, content, lang, place="note/1", **more):
        self.data[place] = self.texts.accept(place, content, self.data.get(place), PATTERNS, lang, "anna", **more)

    def read(self, lang, place="note/1"):
        return self.texts.shown(place, self.data[place], PATTERNS, lang)

    def run(self, ask=lambda prompt: ANSWERS.get(source(prompt), "")):
        return bilingual.Worker(self.texts, ask, lambda: "testmodel").run_once()


@pytest.fixture
def app(tmp_path):
    return App(tmp_path)


def note(*texts, title="Server"):
    return {"title": title, "items": [{"id": i, "text": text} for i, text in enumerate(texts)]}


def test_both_directions_and_lineage(app):
    app.save(note(DE), "de")
    assert app.read("en") == note(DE) and app.texts.waiting("note/1", app.data["note/1"], PATTERNS) == 1
    assert app.run() == 1 and app.read("en") == note(EN) and app.read("de") == note(DE)

    app.save(note(EN2), "en")
    assert app.read("de") == note(EN2)   # the original until the translation is there
    assert app.run() == 1 and app.read("de") == note(DE2) and app.read("en") == note(EN2)
    assert app.run() == 0                # a translation starts no other one
    assert [(e["source"], e["de"], e["en"], e["model"], e["prompt_version"], e["user"]) for e in app.texts.log("note/1")] == [
        ("en", DE2, EN2, "testmodel", "1", "anna"), ("de", DE, EN, "testmodel", "1", "anna")]


def test_saving_without_a_change(app):
    app.save(note(DE), "de")
    german_form_in_english = app.read("en")   # opened before the translation was there
    app.run()
    for content, lang in ((app.read("en"), "en"), (german_form_in_english, "en"), (app.read("de"), "de")):
        app.save(content, lang)
        assert app.data["note/1"] == note(DE)
    assert app.run() == 0


def test_lists_may_be_sorted_and_shortened(app):
    app.save(note(DE, DE2), "de")
    app.run()
    app.save(note(EN2, EN), "en")
    assert app.data["note/1"] == note(DE2, DE)
    app.save(note(EN), "en")
    assert app.data["note/1"] == note(DE) and app.run() == 0


def test_without_a_model_and_caught_up_later(app):
    app.save(note(EN), "en")
    assert app.run(lambda prompt: None) == 0 and app.read("de") == note(EN)
    assert app.run() == 1 and app.read("de") == note(DE)


def test_changed_during_the_translation(app):
    app.save(note(EN), "en")

    def slow(_prompt):
        app.save(note(EN2), "en")
        return DE

    assert app.run(slow) == 0 and app.data["note/1"] == note(EN2)


def test_texts_from_before_and_short_entries(app):
    app.data["note/1"] = note(DE, "ISO 27001", "")
    assert app.run() == 1 and app.read("en") == note(EN, "ISO 27001", "")


def test_implausible_answer(app):
    app.save(note("Der Umzug dauert 14 Tage im Mai."), "de")
    assert app.run(lambda prompt: "The move takes a while in May.") == 0
    assert app.texts.log("note/1") == []


def test_copy_of_a_template(app):
    app.save(note(DE), "de", "template/1")
    app.run()
    app.save(note(EN), "en", copied_from=["template/1"])
    assert app.data["note/1"] == note(DE) and app.read("en") == note(EN) and app.run() == 0


def test_documents_that_keep_the_original(app):
    app.texts.replace = None
    app.save(note(EN), "en")
    assert app.run() == 1 and app.data["note/1"] == note(EN) and app.read("de") == note(DE)
    app.save(app.read("de"), "de")       # shown in German, saved without a change
    assert app.data["note/1"] == note(EN) and app.run() == 0
    app.save(note(DE2), "de")
    assert app.run() == 1 and app.read("en") == note(EN2)


def test_original_wording(app):
    app.save(note(EN), "en")
    app.run()
    assert [app.texts.original("note/1", text) for text in (DE, EN, DE2)] == [EN, EN, DE2]


def test_copy_with_pending_translations(app):
    app.texts.replace = None
    app.save(note(EN), "en")
    app.data["copy/1"] = app.data["note/1"]
    app.texts.copy("note/1", "copy/1", app.data["note/1"], PATTERNS)
    assert app.run() == 1 and app.read("de", "copy/1") == app.read("de") == note(DE)   # one wording, one translation
    assert [e["source"] for e in app.texts.log("copy/1")] == ["en"]
    app.save(note(EN), "en", "other/1")
    assert app.run(lambda prompt: None) == 0 and app.read("de", "other/1") == note(DE)


def test_deleted_documents_leave_no_texts(app):
    app.save(note(DE), "de")
    app.run()
    del app.data["note/1"]
    app.run()
    assert app.texts.log("note/1") == [] and app.texts._rows("note/1") == []


def test_server_log_without_texts_and_ids(app, caplog):
    app.save(note(DE), "de")
    with caplog.at_level(logging.INFO, "translation"):
        app.run()
    assert "translation note de->en model=testmodel prompt=1" in caplog.text
    assert "Server steht" not in caplog.text and "basement" not in caplog.text and "note/1" not in caplog.text
