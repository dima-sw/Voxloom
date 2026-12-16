"""Verify Kokoro through the same HTTP handlers used by the desktop."""
from __future__ import annotations

import io
import json
import os
import sys
import tempfile
import time
from pathlib import Path

import numpy as np
import soundfile as sf
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
CASES = json.loads((ROOT / "docs" / "benchmark_cases.json").read_text("utf-8"))


def verify(response):
    if not response.is_success:
        raise RuntimeError(f"{response.status_code}: {response.text}")
    return response


def wait(client, route, payload):
    job = verify(client.post(route, json=payload)).json()
    endpoint = f"/api/jobs/{job['id']}"
    deadline = time.monotonic() + 180
    while job["status"] in ("queued", "running") and time.monotonic() < deadline:
        time.sleep(.15)
        job = verify(client.get(endpoint)).json()
    if job["status"] != "done":
        verify(client.post(endpoint + "/cancel"))
        raise RuntimeError(job["error"] or job["status"])
    return job


def run():
    base = ROOT / ".cache"
    base.mkdir(exist_ok=True)
    directory = Path(tempfile.mkdtemp(dir=base, prefix="benchmark kokoro à-"))
    os.environ["LVS_DATA"] = str(directory)
    (directory / "model-directory.json").write_text(json.dumps({"root": str(ROOT / "models")}), "utf-8")
    from backend.main import app

    model = {"model": "kokoro"}
    results = {}
    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        system = verify(client.get("/api/system/status")).json()
        assert system["offline"]
        wait(client, "/api/models/verify", model)
        manifest = next(model for model in verify(client.get("/api/models")).json() if model["id"] == "kokoro")
        assert manifest["installed"]
        for case, voice in [("design_it", "if_sara"), ("tts_en", "af_heart"), ("long_it", "im_nicola")]:
            language, script = CASES[case]["language"], CASES[case]["text"]
            job = wait(client, "/api/tts", dict(model, language=language, text=script, voice_id=voice))
            result = job["results"][0]
            raw = verify(client.get(result["url"])).content
            wave, rate = sf.read(io.BytesIO(raw))
            assert rate == 24000 and len(wave) > rate // 2 and np.isfinite(wave).all()
            assert np.std(wave) > .0005 and result["device"] == "cpu"
            results[case] = dict(result, voice=voice)
            (directory / f"{case}.wav").write_bytes(raw)
            print(f"{case}: {result['seconds']:.3f}s, RTF {result['rtf']:.3f}", flush=True)
        assert verify(client.get("/api/system/status")).json()["loaded"] == "kokoro"
        wait(client, "/api/models/unload", model)
        assert verify(client.get("/api/system/status")).json()["loaded"] is None
    report = dict(revision=manifest["revision"], system=system, cases=results)
    (directory / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), "utf-8")
    print(directory)


if __name__ == "__main__":
    run()
