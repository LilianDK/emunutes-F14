"""Gemeinsame Hilfen für die Tests der App. Start: im Ordner app/ "python -m pytest"."""
import array
import io
import json
import sys
import time
import wave
import zipfile
from pathlib import Path

import httpx
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

WS = {"X-Workspace": "a" * 32}
THEMES = {
    "kodierungen": [
        {"zeit": "0:00:00", "zitat": "Der Server ist da", "paraphrase": "Server geliefert", "thema": "Neuer Server"},
        {"zeit": "9:59:59", "zitat": "Jana schreibt die Ankündigung", "paraphrase": "Jana kündigt an", "thema": "Ankündigung"}],
    "zusammenfassungen": [{"thema": "Neuer Server", "text": "Der Server ist da."}, {"thema": "Ankündigung", "text": "Jana schreibt sie."}],
    "zusammenlegen": [],
}
CODINGS = {"kodierungen": [
    {"zeit": "0:00:00", "kategorie": "information", "zitat": "Der Server ist da", "paraphrase": "Server geliefert",
     "generalisierung": "Stand", "verantwortlich": None, "frist": None},
    {"zeit": "9:59:59", "kategorie": "aufgabe", "zitat": "Jana schreibt die Ankündigung", "paraphrase": "Ankündigung schreiben",
     "generalisierung": "Information", "verantwortlich": "Jana", "frist": None},
]}
REDUCTION = {
    "titel": "Serverumzug", "zusammenfassung": "Der Umzug ist geplant.",
    "themen": [{"titel": "Stand", "punkte": [{"text": "Server ist da", "belege": [1]}]}],
    "eintraege": {"beschluss": [], "aufgabe": [{"text": "Ankündigung schreiben", "belege": [2, 99], "verantwortlich": "Jana", "frist": "null"}],
                  "offene_frage": []},
    "geklaert": [],
}
SUMMARIES = {"zusammenfassungen": {"information": "Der Server ist da, der Umzug kann beginnen.", "aufgabe": "Jana schreibt die Ankündigung.",
                                  "umsetzung": "Der Server ist da."}}
OVERVIEW = {"titel": "Gesamt", "zusammenfassung": "Alles."}


@pytest.fixture(autouse=True)
def data_dir(tmp_path, monkeypatch):
    """Jeder Test bekommt einen eigenen, leeren Datenordner und keine Wartezeiten."""
    import pipeline
    import storage
    from llm import client
    client._works.clear()
    monkeypatch.setattr(storage, "WORKSPACES_DIR", tmp_path / "workspaces")

    async def no_wait(_seconds):
        pass
    monkeypatch.setattr(pipeline.asyncio, "sleep", no_wait)
    import translations
    monkeypatch.setattr(translations.worker, "start", lambda: None)   # Tests rufen run_once() selbst auf
    return tmp_path


class FakeServers:
    """Ersetzt Audio-Dienst, Whisper und LLM: jede HTTP-Anfrage der App landet hier."""

    def __init__(self):
        self.chunks = [{"name": "0000.wav", "start": 0, "duration": 300, "silent": False}]
        self.whisper_requests: list[str] = []
        self.whisper_errors: list[int] = []     # nacheinander gelieferte Fehlercodes
        self.verbose_json = True
        self.segments = [{"start": 0, "end": 4, "text": " Der Server ist da."},
                         {"start": 4, "end": 9, "text": " Jana schreibt die Ankündigung."}]
        self.llm_requests: list[dict] = []
        self.llm_answers: list = []             # nacheinander gelieferte Antworten (dict oder str), danach passend zur Anfrage
        self.llm_status = 200
        self.reject_formats: tuple = ()         # diese response_format lehnt der Server ab
        self.reject_status = 400
        self.endless_json = False               # im JSON-Modus kommt das Modell nicht zum Ende
        self.prompt_tokens = 2000
        self.models_status = 200

    def handle(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == "/health":
            return httpx.Response(200, json={"status": "ok"})
        if path == "/split":
            return httpx.Response(200, content=self._zip())
        if path.endswith("/models"):
            return httpx.Response(self.models_status, json={"data": [{"id": "gemma4:latest"}, {"id": "openai/whisper-large-v3"}]})
        if path.endswith("/audio/transcriptions"):
            body = request.content.decode("latin-1").encode("latin-1").decode("utf-8", "replace")
            self.whisper_requests.append(body)
            if self.whisper_errors:
                return httpx.Response(self.whisper_errors.pop(0), json={"error": {"message": "kaputt"}})
            if "verbose_json" in body and not self.verbose_json:
                return httpx.Response(400, json={"detail": "verbose_json nicht unterstützt"})
            text = "".join(s["text"] for s in self.segments)
            return httpx.Response(200, json={"text": text, "segments": self.segments} if self.verbose_json else {"text": text})
        if path.endswith("/chat/completions"):
            return self._chat(json.loads(request.content))
        return httpx.Response(404)

    def _zip(self) -> bytes:
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w") as z:
            z.writestr("manifest.json", json.dumps({"duration": 300, "chunks": self.chunks}))
            for c in self.chunks:
                if not c["silent"]:
                    z.writestr(c["name"], b"RIFF")
        return out.getvalue()

    def _chat(self, body: dict) -> httpx.Response:
        self.llm_requests.append(body)
        if self.llm_status != 200:
            return httpx.Response(self.llm_status, json={"error": {"message": "kaputt"}})
        mode = body.get("response_format", {}).get("type")
        if mode in self.reject_formats:
            return httpx.Response(self.reject_status, json={"error": {"message": f"{mode} nicht unterstützt"}})
        if mode and self.endless_json:
            return httpx.Response(200, json={"choices": [{"message": {"content": "{" + " " * 50}, "finish_reason": "length"}]})
        system = body["messages"][0]["content"]
        fitting = THEMES if '"zusammenlegen"' in system else CODINGS if '"kodierungen"' in system else SUMMARIES if '"zusammenfassungen"' in system else REDUCTION if '"belege"' in system else OVERVIEW
        answer = self.llm_answers.pop(0) if self.llm_answers else fitting
        content = answer if isinstance(answer, str) else json.dumps(answer, ensure_ascii=False)
        return httpx.Response(200, json={"choices": [{"message": {"content": content}, "finish_reason": "stop"}],
                                         "usage": {"prompt_tokens": self.prompt_tokens, "completion_tokens": 20}})


@pytest.fixture
def servers(monkeypatch):
    fake = FakeServers()
    original = httpx.AsyncClient

    class Client(original):
        def __init__(self, *args, **kwargs):
            kwargs["transport"] = httpx.MockTransport(self._handle)
            super().__init__(*args, **kwargs)

        async def _handle(self, request):
            await request.aread()
            return fake.handle(request)

    monkeypatch.setattr(httpx, "AsyncClient", Client)
    return fake


@pytest.fixture
def client(servers):
    from fastapi.testclient import TestClient

    import main
    with TestClient(main.app) as c:
        yield c


def wait(client, meeting_id: str, headers=WS) -> dict:
    """Warten, bis die Verarbeitung im Hintergrund fertig ist."""
    for _ in range(500):
        meeting = client.get(f"/api/meetings/{meeting_id}", headers=headers).json()
        if meeting["status"] in ("fertig", "fehler"):
            return meeting
        time.sleep(0.01)
    raise AssertionError(f"nicht fertig geworden: {meeting['status']}")


def upload(client, headers=WS, **fields) -> str:
    r = client.post("/api/meetings", headers=headers, data=fields, files={"file": ("a.webm", b"audio", "audio/webm")})
    assert r.status_code == 202, r.text
    return r.json()["id"]


def wav(seconds: float = 10, level: int = 5000) -> bytes:
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(array.array("h", [level, -level] * int(seconds * 8000)).tobytes())
    return out.getvalue()


def idle() -> None:
    """Warten, bis kein Arbeiter mehr läuft."""
    import pipeline
    for _ in range(500):
        if not pipeline._tasks:
            return
        time.sleep(0.01)
    raise AssertionError("Arbeiter laufen noch")
