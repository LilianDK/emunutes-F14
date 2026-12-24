import json
import tempfile

import pytest

import config
import profiles
import storage
from conftest import CODINGS, THEMES, WS, idle, upload, wait, wav

OTHER = {"X-Workspace": "b" * 32}
WAV = wav()


def system(request: dict) -> str:
    return request["messages"][0]["content"]


def user(request: dict) -> str:
    return request["messages"][1]["content"]


# ---------- Datei hochladen ----------
def test_from_file_to_minutes(client, servers):
    m = wait(client, upload(client, participants="Jana", terms="Argo CD", date="2027-01-05"))
    assert m["status"] == "fertig", m["error"]
    assert m["title"] == "Serverumzug" and m["date"] == "2027-01-05" and m["duration"] == 300
    assert [p["text"] for p in m["transcript"]] == ["Der Server ist da. Jana schreibt die Ankündigung."]
    assert "Jana, Argo CD" in servers.whisper_requests[0]

    first, second = m["iterations"]
    assert (first["number"], second["number"]) == (1, 2) and first["profile"]["id"] == "standard"
    task = second["codings"][1]
    assert task["kategorie"] == "aufgabe" and task["belegt"] and task["zeit"] == 0  # Zitat gefunden, erfundene Zeit ersetzt

    lists = {part["key"]: part["eintraege"] for part in m["minutes"]["listen"]}
    assert lists["aufgabe"] == [{"text": "Ankündigung schreiben", "verantwortlich": "Jana", "frist": "", "belege": [2], "zeit": 0}]
    assert m["minutes"]["themen"][0]["punkte"][0]["belege"] == [1]

    one, two, reduction = servers.llm_requests
    assert "[0:00:00] Der Server ist da." in user(one) and "Teilnehmende: Jana" in user(one) and "KATEGORIENSYSTEM" not in system(one)
    assert "ERSTE KODIERUNG" in user(two) and "| Ankündigung | Jana kündigt an" in user(two)
    assert "möglichst diese Namen verwenden: Neuer Server; Ankündigung" in user(reduction)
    assert "2 | 0:00:00 | aufgabe | Ankündigung schreiben" in user(reduction)


def test_own_title_is_kept(client):
    assert wait(client, upload(client, title="Jour fixe"))["title"] == "Jour fixe"


def test_audio_is_deleted_after_transcription(client, monkeypatch, tmp_path):
    folder = tmp_path / "temp"
    folder.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(folder))
    wait(client, upload(client))
    idle()
    assert list(folder.iterdir()) == [] and not list(tmp_path.rglob("*.wav"))


def test_silent_recording(client, servers):
    servers.chunks = [{"name": "0000.wav", "start": 0, "duration": 300, "silent": True}]
    m = wait(client, upload(client))
    assert m["error"] == "In der Aufnahme wurde keine Sprache erkannt." and not servers.whisper_requests


def test_upload_limits(client, monkeypatch):
    import main
    monkeypatch.setattr(main, "MAX_BYTES", 3)
    r = client.post("/api/meetings", headers=WS, files={"file": ("a.webm", b"audio")})
    assert r.status_code == 413
    for day in ("gestern", "2027-02-31"):
        assert client.post("/api/meetings", headers=WS, data={"date": day}, files={"file": ("a", b"")}).status_code == 422


# ---------- Aufnahme im Browser ----------
def record(client, **fields) -> str:
    return client.post("/api/recordings", headers=WS, json=fields).json()["id"]


def put(client, meeting_id, index, data=None):
    return client.put(f"/api/recordings/{meeting_id}/parts/{index}?start={index * 10}", headers=WS, content=data or WAV)


def live(client, meeting_id, **known):
    return client.get(f"/api/recordings/{meeting_id}/live", headers=WS, params=known).json()


def test_recording_is_transcribed_and_forms_themes_while_it_runs(client, servers):
    servers.segments[0]["avg_logprob"] = -0.2
    meeting_id = record(client)
    assert put(client, meeting_id, 0).status_code == 200
    idle()
    state = live(client, meeting_id)
    assert state["transcript"][0]["quality"] == "gut" and len(state["codings"]) == 2 and state["waiting"] == state["uncoded"] == 0
    assert [(t["key"], t["name"], t["text"], t["anzahl"], t["zitat"], t["zeit"]) for t in state["themes"]] == [
        ("t1", "Neuer Server", "Der Server ist da.", 1, "Der Server ist da", 0),
        ("t2", "Ankündigung", "Jana schreibt sie.", 1, "Jana schreibt die Ankündigung", 0)]
    assert put(client, meeting_id, 1).status_code == 200
    idle()
    state = live(client, meeting_id, paragraphs=1, codings=2)
    assert state["transcript"][0]["start"] == 10 and len(state["codings"]) == 2 and state["codings"][0]["zeit"] == 10
    assert [(t["key"], t["anzahl"]) for t in state["themes"]] == [("t1", 2), ("t2", 2)]
    assert "BISHERIGE THEMEN" not in user(servers.llm_requests[0]) and "T1 | Neuer Server | Der Server ist da." in user(servers.llm_requests[1])
    assert "KONTEXT" in user(servers.llm_requests[1])
    assert client.get(f"/api/meetings/{meeting_id}", headers=WS).json()["status"] == "aufnahme"

    r = client.post(f"/api/recordings/{meeting_id}/finish", headers=WS, json={"parts": 2, "title": "Jour fixe"})
    assert r.status_code == 202
    m = wait(client, meeting_id)
    assert m["status"] == "fertig" and m["title"] == "Jour fixe" and m["duration"] == 20
    assert len(m["iterations"][0]["codings"]) == 4
    assert len(servers.whisper_requests) == 2 and len(servers.llm_requests) == 4   # 2x live, 1x zweite Iteration, 1x Reduktion
    assert put(client, meeting_id, 2).status_code == 409


def test_parts_must_be_complete_and_may_repeat(client, servers):
    meeting_id = record(client)
    assert put(client, meeting_id, 1).status_code == 409
    assert put(client, meeting_id, 0).status_code == put(client, meeting_id, 0).status_code == 200
    idle()
    assert len(servers.whisper_requests) == 1
    assert put(client, meeting_id, 1, b"kein wav").status_code == 422
    assert put(client, meeting_id, 1, b"RIFF0000WAVE" + b"x" * 5_000_000).status_code == 413
    assert client.post(f"/api/recordings/{meeting_id}/finish", headers=WS, json={"parts": 2}).status_code == 409


def test_silent_part_is_not_sent_to_whisper(client, servers):
    meeting_id = record(client)
    put(client, meeting_id, 0, wav(10, level=20))
    idle()
    assert not servers.whisper_requests and live(client, meeting_id)["waiting"] == 0


def test_whisper_outage_during_recording_is_caught_up(client, servers):
    meeting_id = record(client)
    servers.whisper_errors = [503, 503]
    put(client, meeting_id, 0)
    idle()
    state = live(client, meeting_id)
    assert "Whisper-Fehler 503" in state["error"] and state["waiting"] == 1
    put(client, meeting_id, 1)
    idle()
    state = live(client, meeting_id)
    assert state["error"] is None and [p["start"] for p in state["transcript"]] == [0, 10]


def test_llm_outage_during_recording_is_shown_and_caught_up(client, servers):
    meeting_id = record(client)
    servers.llm_status = 503
    put(client, meeting_id, 0)
    idle()
    state = live(client, meeting_id)
    assert "LLM-Fehler 503" in state["coding_error"] and state["error"] is None and state["uncoded"] == 1 and state["transcript"]
    servers.whisper_errors = [503, 503]   # eine Störung von Whisper verdeckt die des LLM nicht
    put(client, meeting_id, 1)
    idle()
    state = live(client, meeting_id)
    assert "LLM-Fehler" in state["coding_error"] and "Whisper-Fehler" in state["error"]
    servers.llm_status = 200
    put(client, meeting_id, 2)
    idle()
    state = live(client, meeting_id)
    assert state["coding_error"] is state["error"] is None and state["uncoded"] == 0 and state["themes"]


def test_llm_outage_until_the_end_is_caught_up(client, servers):
    meeting_id = record(client)
    servers.llm_status = 503
    put(client, meeting_id, 0)
    idle()
    servers.llm_status = 200
    client.post(f"/api/recordings/{meeting_id}/finish", headers=WS, json={"parts": 1})
    m = wait(client, meeting_id)
    assert m["status"] == "fertig" and len(m["iterations"][0]["codings"]) == 2 and m["coding_error"] is None


def test_unusable_answer_does_not_block_the_live_coding(client, servers):
    meeting_id = record(client)
    servers.llm_answers = ["nein", "nein"]
    put(client, meeting_id, 0)
    idle()
    state = live(client, meeting_id)
    assert "Antwort nicht verwendbar" in state["coding_error"] and state["uncoded"] == 0 and not state["themes"]
    put(client, meeting_id, 1)
    idle()
    state = live(client, meeting_id)
    assert state["coding_error"] is None and len(state["themes"]) == 2


def test_passage_without_content_is_reported(client, servers):
    meeting_id = record(client)
    servers.llm_answers = [{"kodierungen": [], "zusammenfassungen": [], "zusammenlegen": []}]
    put(client, meeting_id, 0)
    idle()
    state = live(client, meeting_id)
    assert state["empty"] and state["uncoded"] == 0 and state["coding_error"] is None
    put(client, meeting_id, 1)
    idle()
    assert not live(client, meeting_id)["empty"]


def test_interrupted_recording_can_be_finished(client):
    meeting_id = record(client)
    assert client.post(f"/api/recordings/{meeting_id}/finish", headers=WS).status_code == 409   # noch leer
    put(client, meeting_id, 0)
    assert client.post(f"/api/recordings/{meeting_id}/finish", headers=WS).status_code == 202
    assert wait(client, meeting_id)["status"] == "fertig"


# ---------- Störungen ----------
def test_llm_error_keeps_transcript_and_can_be_repeated(client, servers):
    servers.llm_status = 500
    m = wait(client, upload(client))
    assert m["status"] == "fehler" and "LLM-Fehler 500: kaputt" in m["error"] and m["transcript"]
    servers.llm_status = 200
    idle()
    assert client.post(f"/api/meetings/{m['id']}/process", headers=WS).status_code == 202
    m = wait(client, m["id"])
    assert m["status"] == "fertig" and m["error"] is None and len(servers.whisper_requests) == 1


def test_whisper_hiccup_is_retried_and_failure_can_be_repeated(client, servers):
    servers.whisper_errors = [503]
    assert wait(client, upload(client))["status"] == "fertig"
    servers.whisper_errors = [503, 503]
    m = wait(client, upload(client))
    assert m["status"] == "fehler" and "Whisper-Fehler 503" in m["error"]
    idle()
    client.post(f"/api/meetings/{m['id']}/process", headers=WS)   # Aufnahme liegt noch auf dem Server
    assert wait(client, m["id"])["status"] == "fertig"


def test_failed_repeat_keeps_old_minutes(client, servers):
    m = wait(client, upload(client))
    idle()
    servers.llm_status = 500
    client.post(f"/api/meetings/{m['id']}/process", headers=WS)
    again = wait(client, m["id"])
    assert again["status"] == "fehler" and again["minutes"] == m["minutes"]


def test_restart_continues(servers):
    from fastapi.testclient import TestClient

    import main
    ws = WS["X-Workspace"]
    transcript = [{"start": 0, "end": 9, "text": "Der Server ist da.", "quality": None}]
    part = [{"start": 0, "duration": 9, "silent": False}]
    done = storage.new_meeting(date="2027-01-05", status="kodierung2", complete=True, parts=part, parts_done=1, transcript=transcript)
    lost = storage.new_meeting(date="2027-01-05", status="audio")
    recording = storage.new_meeting(date="2027-01-05", status="aufnahme")
    for m in (done, lost, recording):
        storage.create_meeting(ws, m)
    with TestClient(main.app) as client:
        assert wait(client, done["id"])["status"] == "fertig"
        assert "erneut hochladen" in wait(client, lost["id"])["error"]
        assert client.get(f"/api/meetings/{recording['id']}", headers=WS).json()["status"] == "aufnahme"


# ---------- Trennung und Löschen ----------
def test_other_browser_sees_nothing(client):
    meeting_id = upload(client)
    wait(client, meeting_id)
    assert client.get("/api/meetings", headers=OTHER).json() == []
    for method, path in [("GET", f"meetings/{meeting_id}"), ("DELETE", f"meetings/{meeting_id}"), ("POST", f"meetings/{meeting_id}/process"),
                         ("GET", f"meetings/{meeting_id}/export.json"), ("GET", f"recordings/{meeting_id}/live"),
                         ("POST", f"recordings/{meeting_id}/finish")]:
        assert client.request(method, f"/api/{path}", headers=OTHER).status_code == 404
    assert client.get("/api/meetings").status_code == 422
    assert client.get("/api/meetings", headers={"X-Workspace": "../" + "a" * 29}).status_code == 422


def test_list_is_short(client):
    wait(client, upload(client))
    entry = client.get("/api/meetings", headers=WS).json()[0]
    assert "transcript" not in entry and "iterations" not in entry and entry["has_minutes"]


def test_delete_removes_everything(client):
    meeting_id = record(client)
    put(client, meeting_id, 0)
    assert client.delete(f"/api/meetings/{meeting_id}", headers=WS).status_code == 204
    idle()
    assert client.get(f"/api/meetings/{meeting_id}", headers=WS).status_code == 404
    assert not [p for p in storage.WORKSPACES_DIR.rglob("*") if p.is_file()]


def test_delete_while_running_stops(client, servers):
    original = servers.handle

    def handle(request):
        if request.url.path.endswith("/audio/transcriptions"):
            for p in storage.WORKSPACES_DIR.rglob("*.json"):
                p.unlink()
        return original(request)
    servers.handle = handle
    upload(client)
    idle()
    assert not servers.llm_requests and not [p for p in storage.WORKSPACES_DIR.rglob("*") if p.is_file()]


# ---------- Kodierprofile ----------
AUDIT_CODING = {"kodierungen": [{**CODINGS["kodierungen"][0], "kategorie": "Abweichung"}]}


def test_templates_and_own_profiles(client):
    standard, audit = client.get("/api/profiles", headers=WS).json()["profiles"]
    assert (standard["id"], audit["id"]) == ("standard", "audit") and standard["state"] == "template"
    body = {"name": "Interview", "categories": [{"name": "Größe", "definition": "x"}, {"name": "Groesse", "definition": "y", "form": "themen"}]}
    own = client.post("/api/profiles", headers=WS, json=body).json()
    assert [c["key"] for c in own["categories"]] == ["groesse", "groesse_2"] and own["state"] == "own"
    assert client.post("/api/profiles", headers=WS, json=body).status_code == 400            # Name vergeben
    assert len(client.get("/api/profiles", headers=OTHER).json()["profiles"]) == 2
    own["categories"][0]["name"] = "Umfang"
    changed = client.put(f"/api/profiles/{own['id']}", headers=WS, json=own).json()
    assert changed["categories"][0] == {**own["categories"][0], "key": "groesse"}            # Schlüssel bleibt beim Umbenennen
    assert client.delete(f"/api/profiles/{own['id']}", headers=WS).status_code == 204
    twice = {"name": "Neu", "categories": [{"name": "A", "definition": "x"}, {"name": "a", "definition": "y"}]}
    assert client.post("/api/profiles", headers=WS, json=twice).status_code == 400
    assert client.post("/api/profiles", headers=WS, json={"name": "Leer", "categories": []}).status_code == 422


def test_template_can_be_changed_and_reset(client, servers):
    audit = client.get("/api/profiles", headers=WS).json()["profiles"][1]
    audit["system_prompt"] = "Kurz bitte"
    assert client.put("/api/profiles/audit", headers=WS, json=audit).json()["state"] == "changed"
    wait(client, upload(client, profile="audit"))
    assert system(servers.llm_requests[0]).startswith("Kurz bitte\n\nAUFGABE: Bilde Themen induktiv")
    assert system(servers.llm_requests[1]).startswith("Kurz bitte\n\nKATEGORIENSYSTEM:\n- \"abweichung\"")
    assert client.delete("/api/profiles/audit", headers=WS).status_code == 204
    assert client.get("/api/profiles", headers=WS).json()["profiles"][1]["state"] == "template"
    assert client.delete("/api/profiles/audit", headers=WS).status_code == 404


def test_profile_applies_to_second_iteration_and_minutes(client, servers):
    servers.llm_answers = [THEMES, AUDIT_CODING, {"titel": "Audit", "zusammenfassung": "Kurz."}]
    m = wait(client, upload(client, profile="audit"))
    assert [it["codings"][0]["kategorie"] for it in m["iterations"]] == ["t1", "abweichung"]
    first = m["minutes"]["listen"][0]
    assert first["titel"] == "Abweichung" and first["eintraege"][0]["text"] == "Server geliefert"   # vergessen, wieder aufgenommen


def test_other_profile_keeps_the_themes(client, servers):
    m = wait(client, upload(client))
    idle()
    servers.llm_requests.clear()
    client.post(f"/api/meetings/{m['id']}/process", headers=WS)
    wait(client, m["id"])
    idle()
    assert len(servers.llm_requests) == 2                      # gleiches Profil: erste Iteration bleibt
    client.post(f"/api/meetings/{m['id']}/process", headers=WS, json={"profile": "audit"})
    m = wait(client, m["id"])
    assert "KATEGORIENSYSTEM" in system(servers.llm_requests[2]) and m["iterations"][1]["profile"]["id"] == "audit"
    assert m["iterations"][0]["themes"][0]["name"] == "Neuer Server"


def old_meeting(**fields) -> dict:
    """Besprechung aus einer Version vor 0.3.0: Die erste Iteration ist nach dem Kodierprofil kodiert."""
    profile = profiles.TEMPLATES["standard"]
    first = {**storage.iteration(2, profile, "alt", [
        {"kategorie": "beschluss", "zitat": "Der Server ist da", "paraphrase": "Alter Beschluss", "generalisierung": "", "verantwortlich": "",
         "frist": "", "zeit": 0, "belegt": True}]), "number": 1}
    m = storage.new_meeting(**{"date": "2027-01-05", "profile": "standard", "status": "fertig", "complete": True, "coded": 1, "parts_done": 1,
                               "parts": [{"start": 0, "duration": 9, "silent": False}], "iterations": [first],
                               "transcript": [{"start": 0, "end": 9, "text": "Der Server ist da.", "quality": None}], **fields})
    del m["coding_error"], m["empty"]
    storage.create_meeting(WS["X-Workspace"], m)
    return m


def test_old_meeting_can_be_evaluated_again(client, servers):
    m = old_meeting()
    client.post(f"/api/meetings/{m['id']}/process", headers=WS)
    again = wait(client, m["id"])
    idle()
    assert again["status"] == "fertig" and "themes" not in again["iterations"][0] and "| Beschluss | Alter Beschluss" in user(servers.llm_requests[0])
    page = client.get(f"/api/meetings/{m['id']}/export.html", headers=WS).text
    assert "Kodierung, erste Iteration" in page and "Alter Beschluss" in page
    client.post(f"/api/meetings/{m['id']}/process", headers=WS, json={"profile": "audit"})
    assert wait(client, m["id"])["iterations"][0]["themes"]      # anderes Profil: beginnt von vorn, jetzt mit Themen


def test_old_recording_in_progress_starts_over_with_themes(client):
    m = old_meeting(status="aufnahme", complete=False)
    assert live(client, m["id"])["themes"] == []
    put(client, m["id"], 1)
    idle()
    state = live(client, m["id"])
    assert state["uncoded"] == 0 and len(state["themes"]) == 2 and all(k["kategorie"].startswith("t") for k in state["codings"])


# ---------- Export ----------
def test_export_json_has_both_iterations(client):
    meeting_id = upload(client, title="Größe & <Titel>", date="2027-01-05")
    wait(client, meeting_id)
    r = client.get(f"/api/meetings/{meeting_id}/export.json", headers=WS)
    assert 'filename="2027-01-05_groesse-titel.json"' in r.headers["content-disposition"] and r.headers["cache-control"] == "no-store"
    data = json.loads(r.content)
    assert [it["number"] for it in data["iterations"]] == [1, 2] and data["transcript"] and data["minutes"]
    first = data["iterations"][0]
    assert first["method"] == "induktiv" and "profile" not in first and first["codings"][0]["kategorie"] == first["themes"][0]["key"]


def test_export_json_during_recording(client):
    meeting_id = record(client)
    assert client.get(f"/api/meetings/{meeting_id}/export.json", headers=WS).status_code == 409
    put(client, meeting_id, 0)
    idle()
    data = client.get(f"/api/meetings/{meeting_id}/export.json", headers=WS).json()
    assert len(data["iterations"]) == 1 and data["minutes"] is None
    assert client.get(f"/api/meetings/{meeting_id}/export.html", headers=WS).status_code == 409


def test_export_html_is_escaped_and_self_contained(client, servers):
    servers.segments[0]["text"] = "<img src=x onerror=alert(1)>"
    meeting_id = upload(client, title="<script>x</script>", date="2027-01-05")
    wait(client, meeting_id)
    page = client.get(f"/api/meetings/{meeting_id}/export.html", headers=WS).text
    assert "<img" not in page and "<script>x" not in page and "&lt;img src=x" in page
    assert "05.01.2027" in page and "Themen, erste Iteration (2)" in page and "Neuer Server" in page and "zweite Iteration" in page and "http" not in page
    assert "Je Kategorie" in page and "Ankündigung schreiben (Jana)." in page
    assert client.get(f"/api/meetings/{meeting_id}/export.docx", headers=WS).status_code == 422


# ---------- Status ----------
@pytest.mark.parametrize("status, expected", [(200, "ok"), (401, "lehnt den Zugriff ab"), (500, "Fehler 500")])
def test_health(client, servers, status, expected):
    servers.models_status = status
    h = client.get("/api/health").json()
    assert h["audio"] == "ok"
    assert h["whisper"]["status"].startswith(expected) and h["llm"]["status"].startswith(expected)
    if status == 401:
        assert "WHISPER_API_KEY" in h["whisper"]["status"] and "LLM_API_KEY" in h["llm"]["status"]


def test_health_names_missing_model(client, monkeypatch):
    monkeypatch.setattr(config, "WHISPER_MODEL", "whisper-1")
    h = client.get("/api/health").json()
    assert h["whisper"]["status"] == "model_missing" and "openai/whisper-large-v3" in h["whisper"]["models"]


def test_langfuse_content_is_off_by_default():
    import tracing
    assert tracing.content("geheim") == "[ausgeblendet]"
