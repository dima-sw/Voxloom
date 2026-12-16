"""Local API integration tests. Use only a temporary database and synthetic tones.

No model download or GPU is necessary. A tone is an input fixture to test the
audio transport, consent, storage and editing paths, never a synthesis result.
"""
import hashlib
import io
import json
from pathlib import Path
import socket
import sqlite3
import subprocess
import sys
import threading
import time
import zipfile

from fastapi.testclient import TestClient
import numpy as np
import pytest
import soundfile as sf
from starlette.websockets import WebSocketDisconnect


ORIGIN = "http://127.0.0.1:8765"
CLIENT_ERROR = {400, 403, 404, 409, 422}


def test_inference_worker_blocks_sockets_and_dns():
    # Python audit hooks are permanent. Test the exact worker setup in a
    # separate interpreter, using only the loopback address and localhost.
    code = """
import os
import socket
from backend.engine import offline
offline()
for flag in ('HF_HUB_OFFLINE', 'HF_HUB_DISABLE_TELEMETRY', 'TRANSFORMERS_OFFLINE'):
    assert os.environ[flag] == '1'
def blocked(operation, *args):
    try:
        operation(*args)
    except PermissionError:
        return
    raise AssertionError(operation)
blocked(socket.getaddrinfo, 'localhost', 8765)
blocked(socket.gethostbyname, 'localhost')
with socket.socket() as sock:
    blocked(sock.connect, ('127.0.0.1', 8765))
with socket.socket(type=socket.SOCK_DGRAM) as sock:
    blocked(sock.sendto, b'', ('127.0.0.1', 8765))
"""
    subprocess.run([sys.executable, "-c", code], check=True, timeout=15)


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    root = tmp_path_factory.mktemp("LVS") / "dati di prova àè"
    with pytest.MonkeyPatch.context() as patch:
        # Set the data path *before* importing the persistence layer.
        patch.setenv("LVS_DATA", str(root))
        from backend.main import app
        from backend.store import DATA, db

        assert DATA == root.resolve()
        try:
            with TestClient(app, base_url=ORIGIN) as local:
                snapshot = ok(local.get("/api/models"))[0]
                assert Path(snapshot["path"]).is_relative_to(root)
                assert not snapshot["installed"]
                yield local
        finally:
            db.dispose()


@pytest.fixture(scope="module")
def wav():
    t = np.arange(48000, dtype=np.float64) / 24000
    with io.BytesIO() as data:
        sf.write(data, .3 * np.sin(2 * np.pi * t * 280), 24000, format="WAV")
        return data.getvalue()


def ok(response):
    assert response.is_success, response.text[:500]
    return response.json()


def check_audio(response, rate=None):
    assert response.is_success, response.text[:500]
    samples, sr = sf.read(io.BytesIO(response.content))
    assert samples.size > 0 and np.isfinite(samples).all() and np.ptp(samples) > .001
    if rate is not None:
        assert sr == rate
    return len(samples) / sr


def finished(client, job, expected="done"):
    deadline = time.monotonic() + 20
    progress = 0
    while time.monotonic() < deadline:
        jobs = ok(client.get("/api/jobs"))
        row = next(item for item in jobs if item["id"] == job["id"])
        assert progress <= row["progress"] <= 100
        progress = row["progress"]
        if row["status"] in ("done", "cancelled", "error"):
            assert row["status"] == expected, row
            if expected == "done":
                assert progress == 100
            if expected == "error":
                assert row["error"]
            return row
        time.sleep(.025)
    pytest.fail(f"Timed out waiting for {job['id']}")


def new_audio(client, wav):
    return ok(client.post("/api/audio/import", files={"file": ("un tè.wav", wav, "audio/wav")}))


def test_schema_and_same_origin(client):
    paths = ok(client.get("/openapi.json"))["paths"]
    assert {"/api/voices", "/api/models", "/api/tts", "/api/jobs"} <= paths.keys()
    assert client.get("/api/voices", headers={"Host": "invalid.example"}).status_code in (400, 403)
    assert client.post("/api/system/offline", headers={"Origin": "https://invalid.example"},
                       json={"offline": False}).status_code == 403
    assert client.post("/api/system/offline", headers={"Sec-Fetch-Site": "cross-site"},
                       json={"offline": False}).status_code == 403
    assert client.post("/api/system/offline", headers={"Origin": ORIGIN},
                       json={"offline": True}).is_success
    status = ok(client.get("/api/system/status"))
    assert status["offline"] and status["ram_total"] > 0


def test_production_model_prerequisites_and_consent(client, wav):
    models = {model["id"]: model for model in ok(client.get("/api/models"))}
    for model, capability in (("openvoice", "voice_conversion"),
                              ("diarization", "diarization"), ("bandit", "separation")):
        assert not models[model]["installed"]
        assert capability in models[model]["capabilities"]
        assert client.post("/api/models/load", json={"model": model}).status_code == 422
    files = {"file": ("source.wav", wav, "audio/wav"), "reference": ("ref.wav", wav, "audio/wav")}
    assert client.post("/api/voice-conversion", files=files).status_code == 403
    assert client.post("/api/voice-conversion", files=files, data={"consent": "true"}).status_code == 409
    for endpoint in ("diarization", "separation"):
        assert client.post("/api/" + endpoint, files={"file": files["file"]}).status_code == 409


def test_pronunciation_api_preserves_text_and_controls_ab_seed(client, monkeypatch):
    from backend import jobs

    calls = []

    def render(req, progress, cancel, frame):
        calls.append((req["text"], req["seed"], req["style"], req["steps"]))
        sf.write(req["output"], .1 * np.sin(np.arange(4800) / 12), 48000)
        return {"duration": .1, "sample_rate": 48000, "seed": req["seed"]}

    monkeypatch.setattr(jobs.engine, "render", render)
    rules = [{"word": "magnifico", "replacement": "magnìfico"}]
    assert ok(client.put("/api/pronunciation", json={"rules": rules}))["rules"] == rules
    assert ok(client.get("/api/pronunciation"))["rules"] == rules
    script = "È magnifico!"
    speech = {"text": script, "language": "it", "seed": 309, "style": "calmo", "steps": 10}
    sent = ok(client.post("/api/pronunciation/compare", json={"speech": speech, "rules": rules}))
    report = finished(client, sent)
    assert report["text"] == script
    assert [row["pronunciation_variant"] for row in report["results"]] == ["original", "dictionary"]
    assert calls == [(script, 309, "calmo", 10), ("È magnìfico!", 309, "calmo", 10)]
    for opt_in, expected in ((False, script), (True, "È magnìfico!")):
        report = finished(client, ok(client.post("/api/tts", json=speech | {"pronunciation": opt_in})))
        assert report["results"][0]["text"] == script
        assert calls[-1][0] == expected
    assert client.post("/api/tts", json=speech | {"language": "en", "pronunciation": True}).status_code == 422


def test_stereo_render_download_preserves_channels(client):
    from backend import jobs, store

    key = store.uid()
    path = store.DATA / "audio" / (key + ".wav")
    tone = np.sin(np.arange(4800) / 12).astype("float32")
    sf.write(path, np.column_stack((.3 * tone, -.2 * tone)), 48000, subtype="PCM_24")
    jobs.add_audio(key, {"duration": .1, "sample_rate": 48000, "channels": 2}, "Ambiente")
    response = client.post(f"/api/audio/{key}/export", json={"format": "wav"})
    assert response.is_success and response.content == path.read_bytes()


def test_websocket_origin_and_idle_events(client):
    uri = ORIGIN.replace("http://", "ws://") + "/api/events"
    with pytest.raises(WebSocketDisconnect) as denied:
        with client.websocket_connect(uri, headers={"Origin": "https://invalid.example"}):
            pytest.fail("A foreign origin was allowed to read the job feed")
    assert denied.value.code == 1008
    with client.websocket_connect(uri, headers={"Origin": ORIGIN}) as socket_:
        assert socket_.receive_json() == []


def test_offline_download_rejected(client, monkeypatch):
    attempted = []
    real_connect = socket.socket.connect
    real_getaddrinfo = socket.getaddrinfo

    def forbid_dns(host, *args, **kwargs):
        if host not in ("127.0.0.1", "::1", "localhost"):
            attempted.append(host)
            raise AssertionError("Unexpected DNS request")
        return real_getaddrinfo(host, *args, **kwargs)

    def forbid_network(sock, address):
        if isinstance(address, tuple) and address[0] not in ("127.0.0.1", "::1"):
            attempted.append(address)
            raise AssertionError("Unexpected outgoing network connection")
        return real_connect(sock, address)

    monkeypatch.setattr(socket.socket, "connect", forbid_network)
    monkeypatch.setattr(socket, "getaddrinfo", forbid_dns)
    assert client.post("/api/system/offline", json={"offline": True}).is_success
    response = client.post("/api/models/download", json={"model": "voxcpm2"})
    if response.is_success:
        finished(client, ok(response), "error")
    else:
        assert response.status_code in CLIENT_ERROR
    assert attempted == []


def test_missing_snapshot_and_invalid_generation_never_return_audio(client):
    request = {"text": "Una breve prova.", "language": "it", "model": "voxcpm2"}
    for bad in [{"model": "unknown"}, {"language": "invalid"}, {"text": "  "}]:
        assert client.post("/api/tts", json=request | bad).status_code in CLIENT_ERROR
    result = client.post("/api/tts", json=request)
    if result.is_success:
        row = finished(client, ok(result), "error")
        assert not row["results"]
    else:
        assert result.status_code in CLIENT_ERROR | {503}


def test_kokoro_catalog_and_capabilities_match_api(client):
    models = {model["id"]: model for model in ok(client.get("/api/models"))}
    assert models["kokoro"]["capabilities"] == ["tts"]
    assert not models["kokoro"]["installed"]
    request = {"text": "Una breve prova.", "language": "it", "model": "kokoro"}
    for unsupported in ({"language": "auto"}, {"voice_id": "af_heart"}, {"style": "calm"},
                        {"enhanced": True}, {"stream": True}, {"seed": 42}, {"variants": 2}):
        assert client.post("/api/tts", json=request | unsupported).status_code in CLIENT_ERROR
    assert client.post("/api/voices/design", json=request | {"style": "calm"}).status_code in CLIENT_ERROR
    job = ok(client.post("/api/tts", json=request))
    assert job["params"]["voice_id"] == "if_sara"
    assert job["params"]["device"] == "cpu"
    assert job["params"]["precision"] == "fp32"
    assert not finished(client, job, "error")["results"]


def test_job_persistence_and_recovery_after_shutdown(client):
    from backend import jobs, store

    # Read from an independent SQLite connection to prove this is on disk.
    unload = ok(client.post("/api/models/unload", json={"model": "voxcpm2"}))
    complete = finished(client, unload)
    assert ok(client.get("/api/system/status"))["loaded"] is None
    with sqlite3.connect(store.DATA / "studio.sqlite3") as db:
        assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        row, = db.execute("SELECT doc FROM catalog WHERE kind=? AND id=?",
                          ("jobs", complete["id"])).fetchone()
        assert json.loads(row) == complete
    db.close()
    interrupted = store.uid()
    store.put("jobs", complete | {"id": interrupted, "status": "running", "progress": 25})
    jobs.recover()
    assert store.fetch("jobs", complete["id"]) == complete
    assert store.fetch("jobs", interrupted)["status"] == "error"
    assert store.remove("jobs", interrupted)["error"]


def test_consent_voice_roundtrip_and_persistence(client, wav):
    form = {"name": "Lettore è", "language": "it", "tags": "voce,prova",
            "description": "Originale", "transcript": "Buongiorno", "trim": "true",
            "start": ".2", "end": "3.5"}
    files = [("files", ("uno.wav", wav, "audio/wav")), ("files", ("due.wav", wav, "audio/wav"))]
    before = ok(client.get("/api/voices"))
    for field in [{}, {"consent": "false"}]:
        response = client.post("/api/voices/clone", data=form | field, files=files)
        assert response.status_code in CLIENT_ERROR
    assert ok(client.get("/api/voices")) == before
    voice = ok(client.post("/api/voices/clone", data=form | {"consent": "true"}, files=files))
    endpoint = "/api/voices/" + voice["id"]
    assert voice["authorized"] and voice["type"] == "clone"
    assert voice["tags"] == ["voce", "prova"]
    assert voice["transcript"] == form["transcript"]
    assert check_audio(client.get(voice["url"]), 16000) == pytest.approx(3.3, abs=.05)
    assert ok(client.get(endpoint)) == voice
    edited = ok(client.patch(endpoint, json={"name": "Edizione", "tags": ["test"]}))
    assert edited["name"] == "Edizione" and edited["tags"] == ["test"]
    assert ok(client.get(endpoint))["name"] == "Edizione"
    client.patch(endpoint, json={"id": "invalid", "url": "https://invalid.example",
                                 "authorized": False, "metadata": {"source": "tampered"}})
    assert ok(client.get(endpoint)) == edited
    duplicate = ok(client.post(endpoint + "/duplicate"))
    assert duplicate["id"] != voice["id"]
    exported = client.get(endpoint + "/export")
    assert exported.is_success and len(exported.content) > 1024
    upload = {"file": ("profilo.zip", exported.content, "application/zip")}
    assert client.post("/api/voices/import", data={"consent": "false"},
                       files=upload).status_code in CLIENT_ERROR
    with zipfile.ZipFile(io.BytesIO(exported.content)) as archive:
        profile = archive.read("voice.json")
    tampered = io.BytesIO()
    with zipfile.ZipFile(tampered, "w") as archive:
        archive.writestr("voice.json", profile)
        archive.writestr("reference.wav", wav)
    rejected = client.post("/api/voices/import", data={"consent": "true"},
                           files={"file": ("tampered.zip", tampered.getvalue(), "application/zip")})
    assert rejected.status_code in CLIENT_ERROR
    restored = ok(client.post("/api/voices/import", data={"consent": "true"}, files=upload))
    assert restored["id"] not in (voice["id"], duplicate["id"])
    assert restored["authorized"] and restored["transcript"] == voice["transcript"]
    assert restored["metadata"]["original_type"] == voice["type"]
    assert restored["metadata"]["sha256"] == voice["metadata"]["sha256"]
    assert client.get(restored["url"]).content == client.get(voice["url"]).content
    assert client.delete(endpoint).is_success
    assert client.get(endpoint).status_code == 404
    for saved in [restored, duplicate]:
        check_audio(client.get(saved["url"]), 16000)
        assert client.delete("/api/voices/" + saved["id"]).is_success


def test_failed_profile_operations_leave_no_orphan_files(client, wav):
    from backend.store import DATA

    def files():
        return {p for folder in ("voices", "recordings") for p in (DATA / folder).iterdir()}

    before = files()
    bad_take = [("files", ("ok.wav", wav, "audio/wav")), ("files", ("bad.wav", b"bad", "audio/wav"))]
    response = client.post("/api/voices/clone", data={"name": "Prova", "consent": "true"}, files=bad_take)
    assert response.status_code in CLIENT_ERROR
    for sample, value in [(wav, 0), (b"not a wav", 0), (wav, float("nan"))]:
        data = {"name": "Test", "metadata": {"sha256": hashlib.sha256(sample).hexdigest(),
                                              "unknown": value}}
        archive = io.BytesIO()
        with zipfile.ZipFile(archive, "w") as out:
            out.writestr("voice.json", json.dumps(data))
            out.writestr("reference.wav", sample)
        response = client.post("/api/voices/import", data={"consent": "true"},
                               files={"file": ("profile.zip", archive.getvalue(), "application/zip")})
        assert response.status_code in CLIENT_ERROR
    assert files() == before


def test_corrupt_uploads_and_untrusted_paths(client):
    for route, key in [("audio/import", "file"), ("voices/import", "file"), ("voices/clone", "files")]:
        response = client.post("/api/" + route, files={key: ("bad.wav", b"bad", "audio/wav")},
                               data={"name": "Prova", "language": "it", "consent": "true"})
        assert response.status_code in CLIENT_ERROR
    # Encoded separators or path fragments may never select an arbitrary file.
    for resource in ("voices", "audio", "projects"):
        response = client.get(f"/api/{resource}/..%5CAGENTS.md")
        assert response.status_code in CLIENT_ERROR


def test_audio_import_cannot_bypass_voice_consent(client, wav):
    imported = new_audio(client, wav)
    before = ok(client.get("/api/voices"))
    response = client.post("/api/voices/design/save",
                           json={"audio_id": imported["id"], "name": "Prova", "language": "it"})
    assert response.status_code in CLIENT_ERROR
    assert ok(client.get("/api/voices")) == before


def test_waveform_range_requests_and_private_cache(client, wav):
    imported = new_audio(client, wav)
    response = client.get(imported["url"], headers={"Range": "bytes=0-11"})
    assert response.status_code == 206
    assert response.content[:4] == b"RIFF" and response.content[8:] == b"WAVE"
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["cross-origin-resource-policy"] == "same-origin"


@pytest.mark.parametrize("fmt", ["wav", "mp3", "ogg", "flac"])
def test_export_and_preserve_original(client, wav, fmt):
    audio = new_audio(client, wav)
    endpoint = f"/api/audio/{audio['id']}/export"
    initial = client.get(audio["url"])
    check_audio(initial)
    settings = {"format": fmt, "sample_rate": 44100, "bitrate": 128,
                "effects": {"volume": -6, "trim_start": .1, "trim_end": 1.1}}
    duration = check_audio(client.post(endpoint, json=settings), 44100)
    assert duration == pytest.approx(1, abs=.02)
    assert client.get(audio["url"]).content == initial.content
    assert client.post(endpoint, json=settings | {"format": "../bad"}).status_code in CLIENT_ERROR


def test_edit_and_project_mix(client, wav):
    source = new_audio(client, wav)
    job = ok(client.post(f"/api/audio/{source['id']}/edit", json={"effects": {"volume": -6}}))
    edited = finished(client, job)["results"][0]
    assert source["id"] != edited["id"]
    assert {source["id"], edited["id"]} <= {a["id"] for a in ok(client.get("/api/audio"))}
    clips = [{"audio_id": audio["id"], "text": "Una prova", "start": start, "trim_start": 0,
              "trim_end": 1, "fade_in": .01, "fade_out": .02, "volume": -3}
             for audio, start in [(source, 0), (edited, 1.5)]]
    tracks = [{"name": f"Voce {i}", "voice_id": None, "volume": 0, "mute": False,
               "solo": False, "clips": [clip]} for i, clip in enumerate(clips)]
    doc = {"name": "Progetto A", "tracks": tracks}
    project = ok(client.post("/api/projects", json=doc))
    endpoint = "/api/projects/" + project["id"]
    changed = ok(client.put(endpoint, json=doc | {"name": "Progetto È"}))
    assert changed["id"] == project["id"]
    assert changed["name"] == "Progetto È"
    assert changed in ok(client.get("/api/projects"))
    for body, duration in [({}, 2.5), ({"track": 0}, 1)]:
        mix = finished(client, ok(client.post(endpoint + "/mix", json=body)))["results"][0]
        assert check_audio(client.get(mix["url"])) == pytest.approx(duration, abs=.02)
    assert client.delete(endpoint).is_success
    assert project["id"] not in {p["id"] for p in ok(client.get("/api/projects"))}
    check_audio(client.get(source["url"]))


def test_cancel_waiting_job(client, wav, monkeypatch):
    """Keep the worker busy on a real render while cancelling a queued edit."""
    from backend import audio

    source = new_audio(client, wav)
    entered, release = threading.Event(), threading.Event()
    export = audio.export_audio

    def wait_then_render(*args, **kwargs):
        entered.set()
        if not release.wait(10):
            raise TimeoutError("Render was not released")
        return export(*args, **kwargs)

    monkeypatch.setattr(audio, "export_audio", wait_then_render)
    path = f"/api/audio/{source['id']}/edit"
    first = ok(client.post(path, json={"effects": {"volume": -1}}))
    try:
        assert entered.wait(5)
        second = ok(client.post(path, json={"effects": {"volume": -2}}))
        assert client.post(f"/api/jobs/{second['id']}/cancel").is_success
    finally:
        release.set()
    finished(client, first)
    assert not finished(client, second, "cancelled")["results"]
