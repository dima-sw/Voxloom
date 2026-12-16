import hashlib
import json
import threading

import pytest

from backend import language


@pytest.fixture
def snapshots(tmp_path, monkeypatch):
    data = tmp_path / "Linguistica à" / "data"
    monkeypatch.setenv("LVS_DATA", str(data))
    payload = b"small file used solely to test model integrity"
    specs = {}
    for key in (language.ASR, *language.TRANSLATORS.values()):
        specs[key] = {"repo": "https://example.invalid", "revision": "123",
                      "files": {"weights.bin": [len(payload), hashlib.sha256(payload).hexdigest()]}}
    metadata = tmp_path / "language_assets.json"
    metadata.write_text(json.dumps(specs), "utf-8")
    monkeypatch.setattr(language, "LANGUAGE_ASSETS", metadata)
    return data / "models", payload


def test_offline_snapshot_validation(snapshots, monkeypatch):
    import requests

    def unexpected_download(*args, **kwargs):
        pytest.fail("I file integri devono essere riutilizzati senza rete")

    monkeypatch.setattr(requests.Session, "get", unexpected_download)
    root, payload = snapshots
    assert language.info() == {"asr": False, "translation": False}
    for key in (language.ASR, *language.TRANSLATORS.values()):
        path = root / key
        path.mkdir(parents=True)
        (path / "weights.bin").write_bytes(payload)

    progress = []
    assert language.download(progress.append, threading.Event()) == {"asr": True, "translation": True}
    assert progress[-1] == 100
    assert progress == sorted(progress)
    snapshot = language._snapshots()[language.ASR]
    assert language._verified(snapshot) == root / language.ASR
    (root / language.ASR / "weights.bin").write_bytes(b"X" * len(payload))
    with pytest.raises(ValueError, match="SHA-256"):
        language._verified(snapshot)


def test_timestamps_are_bounded_and_monotonic():
    chunks = [
        {"text": " Primo ", "timestamp": (-.2, 1.0)},
        {"text": " ", "timestamp": (1.0, 1.5)},
        {"text": "Secondo", "timestamp": (.9, 2.0)},
        {"text": "Ultimo", "timestamp": (2.1, None)},
    ]
    assert language._segments(chunks, 3.0) == [
        {"start": 0.0, "end": 1.0, "text": "Primo", "translation": None},
        {"start": 1.0, "end": 2.0, "text": "Secondo", "translation": None},
        {"start": 2.1, "end": 3.0, "text": "Ultimo", "translation": None},
    ]
    with pytest.raises(ValueError, match="timestamp"):
        language._segments([], 3.0)


def test_cancellation_precedes_worker(tmp_path):
    cancel = threading.Event()
    cancel.set()
    with pytest.raises(InterruptedError):
        language.run(tmp_path / "inesistente.wav", "auto", True, lambda _: None, cancel)
