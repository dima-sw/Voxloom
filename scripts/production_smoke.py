"""Exercise file voice conversion and speaker-aware translation using real models."""
import argparse
import io
import json
import os
from pathlib import Path
import tempfile

from .dubbing_smoke import ORIGIN, ROOT, get_json, wait_job


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("reference", type=Path)
    parser.add_argument("dialogue", type=Path)
    args = parser.parse_args()
    folder = Path(tempfile.mkdtemp(dir=ROOT / ".cache", prefix="production à "))
    print(folder, flush=True)
    (folder / "model-directory.json").write_text(json.dumps({"root": str(ROOT / "models")}), "utf-8")
    os.environ["LVS_DATA"] = str(folder)

    import numpy as np
    import soundfile as sf
    from fastapi.testclient import TestClient
    from backend.main import app
    from backend.store import db

    try:
        with TestClient(app, base_url=ORIGIN) as client:
            assert get_json(client.get("/api/system/status"))["offline"]
            for model in ("openvoice", "diarization"):
                wait_job(client, "/api/models/verify", json={"model": model})
            files = {"file": (args.source.name, args.source.read_bytes(), "audio/wav"),
                     "reference": (args.reference.name, args.reference.read_bytes(), "audio/wav")}
            assert client.post("/api/voice-conversion", files=files).status_code == 403
            job, seconds = wait_job(client, "/api/voice-conversion", files=files, data={"consent": "true"})
            response = client.get(job["results"][0]["url"])
            response.raise_for_status()
            wav, rate = sf.read(io.BytesIO(response.content))
            assert rate == 22050 and np.ptp(wav) > .005 and np.isfinite(wav).all()
            (folder / "converted.wav").write_bytes(response.content)
            print(f"Conversione via API in {seconds:.2f} s", flush=True)
            data = {"language": "it", "detect_speakers": "true"}
            job, seconds = wait_job(client, "/api/dubbing/analyze",
                files={"file": (args.dialogue.name, args.dialogue.read_bytes(), "audio/wav")}, data=data)
            detail = job["detail"]
            assert detail["diarization"]["speaker_count"] == 2, detail
            assert {row["speaker"] for row in detail["segments"]} >= {1, 2}, detail
            assert all(row["translation"] for row in detail["segments"])
            report = {"analysis_seconds": seconds, **detail}
            (folder / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), "utf-8")
            print(json.dumps(report, indent=2))
    finally:
        db.dispose()


if __name__ == "__main__":
    main()
