"""Tests mit echten, per ffmpeg erzeugten Aufnahmen. Start: im Ordner audio/ "python -m pytest"."""
import io
import json
import subprocess
import sys
import tempfile
import wave
import zipfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fastapi.testclient import TestClient  # noqa: E402

from main import app  # noqa: E402

client = TestClient(app)


def make(path: Path, source: str, *options: str) -> bytes:
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", source, *options, str(path)], check=True)
    return path.read_bytes()


def split(data: bytes, seconds: int = 60):
    r = client.post("/split", files={"file": ("a", data)}, data={"chunk_seconds": seconds})
    if r.status_code != 200:
        return r.status_code, r.json()["detail"]
    z = zipfile.ZipFile(io.BytesIO(r.content))
    return json.loads(z.read("manifest.json")), z


def test_cuts_in_the_pause(tmp_path):
    # Ton mit einer Sekunde Pause bei 0:50, Abschnitte höchstens 60 s
    data = make(tmp_path / "a.webm", "aevalsrc='0.3*sin(440*2*PI*t)*(lt(t,50)+gt(t,51))':d=100", "-c:a", "libopus")
    manifest, z = split(data)
    first, second = manifest["chunks"]
    assert 50 <= second["start"] <= 51 and first["duration"] == second["start"]
    assert first["duration"] + second["duration"] == pytest.approx(manifest["duration"]) == pytest.approx(100, abs=0.2)
    with wave.open(io.BytesIO(z.read("0001.wav"))) as w:
        assert (w.getframerate(), w.getnchannels(), w.getsampwidth()) == (16000, 1, 2)


def test_silence_is_marked_and_not_sent(tmp_path):
    manifest, z = split(make(tmp_path / "a.wav", "anullsrc=d=5"))
    assert manifest["chunks"][0]["silent"] and z.namelist() == ["manifest.json"]


def test_video_uses_the_audio_track(tmp_path):
    data = make(tmp_path / "a.mp4", "testsrc=d=3:s=64x64", "-f", "lavfi", "-i", "sine=d=3", "-shortest")
    assert split(data)[0]["duration"] == pytest.approx(3, abs=0.2)


def test_readable_errors(tmp_path):
    assert split(b"kein audio") == (422, "Die Datei ist keine lesbare Audio- oder Videodatei.")
    assert split(make(tmp_path / "a.mp4", "testsrc=d=1:s=64x64")) == (422, "Die Datei enthält keine Tonspur.")


def test_playlist_cannot_reach_the_network():
    playlist = b"#EXTM3U\n#EXT-X-TARGETDURATION:5\n#EXTINF:5,\nhttp://127.0.0.1:9/geheim.ts\n#EXT-X-ENDLIST\n"
    assert split(playlist)[0] == 422


def test_nothing_is_left_behind(tmp_path, monkeypatch):
    data = make(tmp_path / "a.wav", "sine=d=2")
    folder = tmp_path / "temp"
    folder.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(folder))
    split(data)
    split(b"kaputt")
    assert list(folder.iterdir()) == []
