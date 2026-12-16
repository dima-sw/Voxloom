"""Verify local video analysis, translation, GPU synthesis and muxing."""
from __future__ import annotations

import argparse
import io
import json
import os
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ORIGIN = "http://127.0.0.1:8765"


def get_json(response):
    response.raise_for_status()
    return response.json()


def wait_job(client, endpoint, *, timeout=360, **kwargs):
    job = get_json(client.post(endpoint, **kwargs))
    path = "/api/jobs/" + job["id"]
    start = time.monotonic()
    while time.monotonic() - start < timeout:
        job = get_json(client.get(path))
        if job["status"] == "done":
            return job, time.monotonic() - start
        if job["status"] in {"cancelled", "error"}:
            raise RuntimeError(f"{endpoint}: {job['status']} {job['error']}")
        time.sleep(.25)
    client.post(path + "/cancel")
    raise TimeoutError(endpoint)


def run(source: Path, folder: Path, language: str, models: Path, isolate: bool = False) -> dict:
    os.environ["LVS_DATA"] = str(folder)
    os.environ["LVS_LANGUAGE_DEVICE"] = "cpu"
    (folder / "model-directory.json").write_text(json.dumps({"root": str(models)}), "utf-8")

    import numpy as np
    import soundfile as sf
    from fastapi.testclient import TestClient

    from backend.audio import _ffmpeg, read_audio
    from backend.main import app
    from backend.store import db

    video = folder / "video sorgente à.mp4"
    _ffmpeg(["-f", "lavfi", "-i", "color=c=black:s=320x240:r=24", "-i", str(source),
             "-shortest", "-c:v", "libx264", "-c:a", "aac", str(video)])
    _, sr = read_audio(video)
    try:
        with TestClient(app, base_url=ORIGIN) as client:
            get_json(client.post("/api/system/offline", json={"offline": True}))
            tools = get_json(client.get("/api/tools"))
            if not (tools["asr"] and tools["translation"]):
                raise RuntimeError("Whisper Base e OPUS-MT devono essere installati")
            if client.post("/api/tools/download", json={}).status_code != 409:
                raise RuntimeError("La modalità offline deve bloccare il download")
            _, verify_seconds = wait_job(client, "/api/models/verify", json={"model": "voxcpm2"})
            if isolate:
                wait_job(client, "/api/models/verify", json={"model": "bandit"})
            with video.open("rb") as media:
                analysis, analyze_seconds = wait_job(
                    client, "/api/dubbing/analyze", files={"file": (video.name, media, "video/mp4")},
                    data={"language": language, "isolate": str(isolate).lower()},
                )
            detail = analysis["detail"]
            lines = [{"start": s["start"], "end": s["end"], "text": s["translation"]}
                     for s in detail["segments"]]
            if not lines or any(not line["text"] for line in lines):
                raise RuntimeError("Segmenti di traduzione vuoti")
            print(f"Analisi completata in {analyze_seconds:.2f} s ({len(lines)} segmenti).", flush=True)
            mix = {"analysis_id": analysis["id"], "lines": lines, "video": True}
            if isolate:
                assert set(detail["stems"]) == {"speech", "music", "sfx"}
                mix.update(music_gain=-3, sfx_gain=-6)
            job, render_seconds = wait_job(client, "/api/dubbing", json=mix)
            wav = client.get(job["results"][0]["url"])
            wav.raise_for_status()
            samples, dubbed_sr = sf.read(io.BytesIO(wav.content))
            if isolate:
                assert samples.ndim == 2 and samples.shape[1] == 2
                assert np.max(np.abs(samples[:, 0] - samples[:, 1])) > .0005
            if dubbed_sr != 48000 or not np.isfinite(samples).all() or np.std(samples) < .0005:
                raise RuntimeError("Audio prodotto vuoto, silenzioso o non valido")
            mux = client.get(job["detail"]["video_url"])
            mux.raise_for_status()
            out_video = folder / "doppiaggio.mp4"
            out_video.write_bytes(mux.content)
            _ffmpeg(["-i", str(out_video), "-map", "0:v:0", "-map", "0:a:0", "-f", "null", "-"])
            samples_mp4, sr_mp4 = read_audio(out_video)
            if not np.isfinite(samples_mp4).all() or np.std(samples_mp4) < .0005:
                raise RuntimeError("La traccia del video doppiato è vuota, silenziosa o non valida")
            (folder / "doppiaggio.wav").write_bytes(wav.content)
            report = {"analysis": detail, "render": job["detail"], "source_sample_rate": sr,
                      "verify_seconds": verify_seconds, "analyze_seconds": analyze_seconds,
                      "render_seconds": render_seconds, "wav_seconds": len(samples) / dubbed_sr,
                      "mp4_audio_seconds": len(samples_mp4) / sr_mp4,
                      "wav_bytes": len(wav.content), "mp4_bytes": len(mux.content)}
            (folder / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), "utf-8")
            return report
    finally:
        db.dispose()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Audio locale autorizzato per il test")
    parser.add_argument("--models", type=Path, default=ROOT / "models")
    parser.add_argument("--language", choices=["it", "en", "auto"], default="auto")
    parser.add_argument("--separation", action="store_true", help="Separate stems and keep a stereo background")
    args = parser.parse_args()
    cache = ROOT / ".cache"
    cache.mkdir(exist_ok=True)
    folder = Path(tempfile.mkdtemp(dir=cache, prefix="doppiaggio e2e à "))
    print(folder, flush=True)
    try:
        result = run(args.source.resolve(), folder, args.language, args.models.resolve(), args.separation)
    except Exception:
        for path in [folder / "doppiaggio.wav", folder / "doppiaggio.mp4",
                     *(folder / "exports").glob("*.mp4"), *(folder / "audio").glob("*.wav")]:
            path.unlink(missing_ok=True)
        raise
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
