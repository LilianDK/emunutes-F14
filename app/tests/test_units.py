import asyncio

import httpx
import pytest

import api_key
import config
import connection
import llm
import timecode
import transcript as tr
import whisper
from categories import DEFAULT
from conftest import CODINGS, OVERVIEW, REDUCTION
from llm.answer import find_quote, parse_json, read_codings, read_reduction
from llm.themes import read_themes
from profiles import TEMPLATES


def seg(start, end, text, **more):
    return {"start": start, "end": end, "text": text, **more}


# ---------- Whisper ----------
def test_invented_and_silent_segments_are_dropped():
    segments = [seg(0, 2, " Hallo"), seg(2, 4, "Untertitel der Amara.org-Community"), seg(4, 5, "Untertitelung des ZDF, 2020"),
                seg(5, 6, "Rauschen", no_speech_prob=0.9, avg_logprob=-1.4), seg(6, 7, "leise", no_speech_prob=0.9, avg_logprob=-0.2),
                seg(7, 8, "Vielen Dank."), seg(8, 9, " ")]
    assert [s["text"] for s in whisper.clean(segments, 0)] == ["Hallo", "leise", "Vielen Dank."]


def test_real_sentences_about_subtitles_stay():
    text = "Die Untertitel für das Video macht Jana."
    assert whisper.clean([seg(0, 1, text)], 0)[0]["text"] == text


def test_loops_are_cut_and_offset_added():
    result = whisper.clean([seg(i, i + 1, "Ja.") for i in range(9)] + [seg(9, 10, "Gut.")], 300)
    assert [s["text"] for s in result] == ["Ja.", "Ja.", "Gut."] and result[-1]["start"] == 309


def test_server_without_verbose_json(servers):
    servers.verbose_json = False

    async def run():
        c = connection.whisper()
        async with c.client(5) as client:
            return await whisper.transcribe(client, c, b"x", 600, 120, "de", "")
    assert asyncio.run(run()) == ([seg(600, 720, "Der Server ist da. Jana schreibt die Ankündigung.")], None)


# ---------- Transkript ----------
def test_paragraphs_break_at_pauses_and_sentence_ends():
    result = tr.paragraphs([seg(0, 20, "a"), seg(20, 28, "b."), seg(28, 30, "c"), seg(40, 41, "d")])
    assert [p["text"] for p in result] == ["a b.", "c", "d"]


def test_sections_lose_nothing():
    transcript = [seg(i * 30, i * 30 + 29, f"Satz {i} " + "x" * 80) for i in range(50)] + [seg(1500, 1800, "y" * 1500)]
    result = tr.sections(transcript, 500)
    assert all(len(tr.as_text(s)) <= 500 for s in result)
    assert "".join(p["text"] for s in result for p in s) == "".join(p["text"] for p in transcript)
    assert tr.sections([], 500) == []


def test_quality():
    assert [whisper.quality([seg(0, 1, "x", avg_logprob=v)]) for v in (-0.2, -0.6, -1.2)] == ["gut", "mittel", "schwach"]
    assert whisper.quality([seg(0, 1, "x")]) is None


@pytest.mark.parametrize("value, seconds", [("0:12:05", 725), ("[12:05]", 725), ("1:00:00", 3600), ("75:10", 4510), (None, None), ("bald", None)])
def test_timecode(value, seconds):
    assert timecode.parse(value) == seconds


# ---------- LLM ----------
STANDARD = TEMPLATES["standard"]
PARAGRAPHS = [seg(0, 10, "Der Server ist da."), seg(10, 20, "Jana schreibt die Ankündigung.")]


def code(paragraphs=PARAGRAPHS):
    notes = []
    return asyncio.run(llm.code(connection.llm(), STANDARD, {}, paragraphs, [], notes, [], {})), notes


def find_themes(themes=(), codings=()):
    it = {"profile": STANDARD, "themes": list(themes), "codings": list(codings)}
    return asyncio.run(llm.find_themes(connection.llm(), it, {}, PARAGRAPHS, [], []))


def coding(category, text, n=0):
    return {"kategorie": category, "zitat": text, "paraphrase": text, "generalisierung": "", "verantwortlich": "", "frist": "",
            "zeit": n, "belegt": True}


def test_wrong_format_is_corrected_once(servers):
    servers.llm_answers = ["Gerne! Hier ist die Kodierung.", CODINGS]
    assert len(code()[0]) == 2 and "falsche Format" in servers.llm_requests[1]["messages"][-1]["content"]
    servers.llm_answers = ["nein", "nein"]
    with pytest.raises(ValueError):
        code()


def modes(servers) -> list:
    return [r.get("response_format", {}).get("type") for r in servers.llm_requests]


def test_falls_back_to_plain_json_mode_and_remembers(servers):
    servers.reject_formats = ("json_schema",)
    code()
    code()
    assert modes(servers) == ["json_schema", "json_object", "json_object"]


@pytest.mark.parametrize("status", [400, 422, 500])
def test_server_without_response_format(servers, status):
    servers.reject_formats, servers.reject_status = ("json_schema", "json_object"), status
    assert len(find_themes()[0]) == 2 and len(code()[0]) == 2
    assert modes(servers) == ["json_schema", "json_object", None, None]


def test_real_outage_is_not_taken_for_a_missing_json_mode(servers):
    servers.llm_status = 500
    with pytest.raises(httpx.HTTPStatusError):
        code()
    servers.llm_status = 200
    servers.llm_requests.clear()
    code()
    assert modes(servers) == ["json_schema"]


def test_endless_answer_in_json_mode_is_cut_and_asked_again_without(servers):
    servers.endless_json = True
    assert len(find_themes()[0]) == 2 and modes(servers) == ["json_schema", None]
    assert servers.llm_requests[0]["max_tokens"] == servers.llm_requests[1]["max_tokens"] == 4000
    code()
    assert modes(servers)[-1] is None


# ---------- Themen ----------
def theme(n, name, text="", merged=()):
    return {"key": f"t{n}", "name": name, "text": text, "merged": list(merged)}


def said(thema, quote="Der Server ist da", paraphrase="Server da"):
    return {"zeit": "0:00:00", "zitat": quote, "paraphrase": paraphrase, "thema": thema}


@pytest.mark.parametrize("given, key", [("T2", "t2"), ("t2 | Umzug", "t2"), ("umzug", "t2"), ("T7: Umzug", "t2"), ("T3", "t2"),
                                        ("Neu: Kosten", "t4"), ("T9", "t4"), (None, "t4")])
def test_statement_goes_to_known_or_new_theme(given, key):
    themes = [theme(1, "Server"), theme(2, "Umzug", merged=["t3"])]
    after, codings = read_themes({"kodierungen": [said(given)]}, PARAGRAPHS, themes, [])
    assert codings[0]["kategorie"] == key and codings[0]["belegt"] and len(themes) == 2
    assert after[-1]["name"] == {"t2": "Umzug", "t4": "Kosten" if given == "Neu: Kosten" else "Weiteres"}[key]


def test_themes_are_continued_and_missing_summaries_filled_in():
    themes, _ = read_themes({"kodierungen": [said("T1"), said("Kosten", paraphrase="Wer zahlt?")], "zusammenfassungen": [
        {"thema": "T2", "text": "Neu."}, {"thema": "Unbekannt", "text": "x"}]}, PARAGRAPHS, [theme(1, "Server", "Alt."), theme(2, "Umzug", "Alt.")], [])
    assert [(t["name"], t["text"]) for t in themes] == [("Server", "Alt. Server da."), ("Umzug", "Neu."), ("Kosten", "Wer zahlt?")]


def test_similar_themes_are_merged_and_keep_their_passages():
    themes = [theme(1, "Umzug", "A."), theme(2, "Kosten", "B."), theme(3, "Serverumzug", "C.")]
    codings = [coding(k, k) for k in ("t1", "t2", "t3")]
    data = {"kodierungen": [], "zusammenlegen": [{"themen": ["T3", "Umzug"], "name": "Umzug des Servers", "text": ""}, {"themen": ["T2"], "name": "x"}]}
    after, moved = read_themes(data, PARAGRAPHS, themes, codings)
    assert after == [theme(1, "Umzug des Servers", "A. C.", ["t3"]), theme(2, "Kosten", "B.")]
    assert [k["kategorie"] for k in moved] == ["t1", "t2", "t1"]
    everything = {"kodierungen": [], "zusammenlegen": [{"themen": ["T1", "T2", "T3", "T4"], "name": "Alles"}]}
    assert len(read_themes(everything, PARAGRAPHS, [*themes, theme(4, "Personal")], codings)[0]) == 4


def test_unreachable_server_is_named_quickly():
    c = connection.llm()
    assert c.client(600).timeout.connect == 10 and c.client(600).timeout.read == 600
    assert "keine Verbindung innerhalb" in connection.error_text(httpx.ConnectTimeout(""), c)


def test_truncated_prompt_is_noticed(servers):
    servers.prompt_tokens = 50
    assert "Kontextfenster" in code()[1][0]


def test_schema_follows_the_profile(servers):
    code()
    schema = servers.llm_requests[0]["response_format"]["json_schema"]["schema"]
    assert schema["properties"]["kodierungen"]["items"]["properties"]["kategorie"]["enum"] == [c["key"] for c in DEFAULT]


def test_quotes_are_checked_against_the_transcript():
    assert find_quote("server ist da", PARAGRAPHS) == 0
    assert find_quote("da. Jana schreibt", PARAGRAPHS) == 0           # über die Absatzgrenze
    assert find_quote("schreibt die Ankündigung!", PARAGRAPHS) == 10
    assert find_quote("Server ist d", PARAGRAPHS) is None and find_quote("", PARAGRAPHS) is None
    result = read_codings({"kodierungen": [{"kategorie": "Offene Frage", "zitat": "Wer zahlt das?", "paraphrase": "Kosten", "zeit": "0:00:12"},
                                           {"kategorie": "Quatsch", "paraphrase": "x"}, {"zitat": ""}, 3]}, PARAGRAPHS, DEFAULT)
    assert [(k["kategorie"], k["zeit"], k["belegt"]) for k in result] == [("offene_frage", 10, False), ("information", None, False)]


def summarize(codings, summaries=()):
    it = {"profile": STANDARD, "codings": codings, "summaries": list(summaries)}
    return {s["kategorie"]: s["text"] for s in asyncio.run(llm.summarize(connection.llm(), it, {}, []))}


def test_summary_needs_no_llm_for_single_codings(servers):
    assert summarize([coding("beschluss", "A"), coding("aufgabe", "B?")]) == {"beschluss": "A.", "aufgabe": "B?"}
    assert not servers.llm_requests


def test_summary_sends_only_changed_categories_and_loses_nothing(servers):
    servers.llm_answers = [{"zusammenfassungen": {"beschluss": "Neu.", "aufgabe": ""}}]
    old = [{"kategorie": k, "text": f"{k} alt.", "anzahl": 1} for k in ("beschluss", "aufgabe", "information")]
    codings = [coding(k, "alt") for k in ("beschluss", "aufgabe", "information")] + [coding("beschluss", "B2"), coding("aufgabe", "C2")]
    assert summarize(codings, old) == {"beschluss": "Neu.", "aufgabe": "aufgabe alt. C2.", "information": "information alt."}
    schema = servers.llm_requests[0]["response_format"]["json_schema"]["schema"]["properties"]["zusammenfassungen"]
    assert schema["required"] == ["beschluss", "aufgabe"]


def test_reduction_keeps_forgotten_entries():
    codings = [coding("beschluss", "A"), coding("aufgabe", "B", 5), coding("offene_frage", "C"), coding("offene_frage", "D"), coding("information", "E")]
    data = {**OVERVIEW, "eintraege": {"beschluss": [{"text": "A", "belege": [1]}]}, "geklaert": [1, 3]}
    lists = {p["key"]: [e["text"] for e in p["eintraege"]] for p in read_reduction(data, codings, [1, 2, 3, 4, 5], DEFAULT)["listen"]}
    assert lists == {"beschluss": ["A"], "aufgabe": ["B"], "offene_frage": ["D"]}   # C ist geklärt, E darf entfallen


def test_very_long_meeting_is_reduced_in_batches(servers, monkeypatch):
    monkeypatch.setattr(config, "LLM_MAX_CHARS", 120)
    codings = [coding("aufgabe", f"Aufgabe {i} " + "x" * 60) for i in range(3)]
    servers.llm_answers = [{**REDUCTION, "themen": [], "eintraege": {}} for _ in range(3)] + [OVERVIEW]
    minutes = asyncio.run(llm.reduce(connection.llm(), STANDARD, {}, codings, []))
    assert minutes["titel"] == "Gesamt" and len(servers.llm_requests) == 4
    assert [e["belege"] for e in minutes["listen"][1]["eintraege"]] == [[1], [2], [3]]


def test_nothing_to_code():
    assert "keine Aussagen" in asyncio.run(llm.reduce(connection.llm(), STANDARD, {}, [], []))["zusammenfassung"]


@pytest.mark.parametrize("content", ['{"a": 1}', '```json\n{"a": 1}\n```', '<think>{x}</think>{"a": 1}', 'Antwort: {"a": 1} fertig'])
def test_parse_json(content):
    assert parse_json(content) == {"a": 1}


def test_sloppy_answers_are_normalized():
    m = read_reduction({"titel": None, "zusammenfassung": "Kurz.", "themen": ["Umzug"], "geklaert": None, "eintraege": {
        "beschluss": None, "aufgabe": [{"text": "A", "verantwortlich": "null", "frist": "Unbekannt", "belege": ["1", True]}, {"text": ""}, 3],
        "offene_frage": ["Wer?"]}}, [], [], DEFAULT)
    lists = {p["key"]: p["eintraege"] for p in m["listen"]}
    empty = {"verantwortlich": "", "frist": "", "belege": [], "zeit": None}
    assert m["themen"] == [{"titel": "Umzug", "punkte": []}] and lists["beschluss"] == []
    assert lists["aufgabe"] == [{"text": "A", **empty}] and lists["offene_frage"] == [{"text": "Wer?", **empty}]


# ---------- Verbindung ----------
def test_api_key_never_appears_in_messages():
    raw = "sk-geheim-12345678"
    assert "geheim" not in api_key.describe(raw, "LLM_API_KEY")
    assert "geheim" not in api_key.redact(f"Incorrect API key: {raw}", raw)
    assert api_key.headers(f' "Bearer {raw}"\n', "LLM_API_KEY") == {"Authorization": f"Bearer {raw}"}


def test_connections_are_independent(monkeypatch):
    monkeypatch.setattr(config, "WHISPER_API_KEY", "w-key-123456")
    monkeypatch.setattr(config, "LLM_API_KEY", "l-key-123456")
    assert connection.whisper().headers() != connection.llm().headers()
    assert connection.whisper().base_url != connection.llm().base_url
