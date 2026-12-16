r"""Reproduce the local GPU acceptance run using a fresh, isolated API database.

Run from the root with .venv\Scripts\python.exe scripts\benchmark.py.
The benchmark never downloads a model. Only its own synthetic audio is cloned.
"""
from __future__ import annotations

import argparse
import io
import json
import os
import platform
import sys
import tempfile
import time
from datetime import datetime
from importlib.metadata import version
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
DOCS = ROOT / "docs"
CASES = json.loads((DOCS / "benchmark_cases.json").read_text("utf-8"))
MODEL = {"model": "voxcpm2"}
SETTINGS = dict(MODEL, device="cuda", precision="bf16", steps=10, cfg=2.0)


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def ok(response):
    require(response.is_success, f"{response.request.url}: HTTP {response.status_code} {response.content[:512]!r}")
    return response


def wait(client, path, body):
    started = time.perf_counter()
    job = ok(client.post("/api/" + path, json=body)).json()
    while job["status"] in ("queued", "running"):
        if time.perf_counter() - started > 1200:
            client.post(f"/api/jobs/{job['id']}/cancel")
            raise TimeoutError(path)
        time.sleep(.2)
        job = ok(client.get(f"/api/jobs/{job['id']}")).json()
    require(job["status"] == "done", f"{path}: {job.get('error') or job['status']}")
    return job, time.perf_counter() - started


def inspect_audio(content, rate, fmt, duration=None):
    import numpy as np
    import soundfile as sf

    with sf.SoundFile(io.BytesIO(content)) as source:
        require(source.format == fmt and source.samplerate == rate, f"Formato inatteso {source.format} @ {source.samplerate}")
        samples = source.read(dtype="float32")
        require(len(samples) == source.frames and len(samples) >= rate / 2, "Audio troppo breve o troncato")
    require(np.isfinite(samples).all(), "Campioni non finiti")
    require(np.ptp(samples) > .001 and np.std(samples) > .0005, "Silenzio o segnale costante")
    seconds = len(samples) / rate
    require(duration is None or abs(seconds - duration) < .05, "Durata incoerente")
    return dict(duration=seconds, size=len(content), rms_db=float(20 * np.log10(np.sqrt(np.mean(samples**2)))))


def save_profile(client, result):
    voice = ok(client.post("/api/voices/design/save", json={
        "audio_id": result["id"], "name": "Luce", "language": "it", "description": CASES["design_it"]["style"]
    })).json()
    saved = ok(client.get("/api/voices/" + voice["id"])).json()
    require(saved == voice and saved["type"] == "design", "Profilo non persistente")
    sample = ok(client.get(voice["url"])).content
    inspect_audio(sample, 16000, "WAV")
    return saved, sample


def clone(client, sample, language):
    profile = ok(client.post("/api/voices/clone",
                             data={"name": "Voce sintetica " + language, "language": language, "consent": "true"},
                             files={"files": ("Campione sintetico à.wav", sample, "audio/wav")})).json()
    require(profile["authorized"] and profile["type"] == "clone", "Clonazione non autorizzata")
    inspect_audio(ok(client.get(profile["url"])).content, 16000, "WAV")
    return profile["id"]


def generate(client, folder, report, case, voice_id=None):
    request = {key: value for key, value in CASES[case].items() if key != "label"}
    request.update(SETTINGS, seed=5070 + list(CASES).index(case))
    if voice_id:
        request["voice_id"] = voice_id
    job, wall = wait(client, "voices/design" if case == "design_it" else "tts", request)
    result, = job["results"]
    require(result["device"] == "cuda" and result["peak_vram"] > 0, "CUDA non verificata")
    require(result["precision"] == "bf16" and result["sample_rate"] == 48000, "Precisione o frequenza inattesa")
    require(case != "long_it" or result["segments"] > 1, "Testo non segmentato")
    wave = ok(client.get(result["url"])).content
    audio = inspect_audio(wave, result["sample_rate"], "WAV", result["duration"])
    require(audio["size"] == result["size"], "Dimensione WAV diversa da quella dichiarata")
    require(abs(result["rtf"] - result["seconds"] / audio["duration"]) < .001, "RTF incoerente")
    report["cases"][case] = dict(result, **audio, wall=wall, request=request)
    print(f"{case}: {audio['duration']:.2f} s, RTF {result['rtf']:.3f}, {result['segments']} segmenti", flush=True)
    (folder / f"{case}.wav").write_bytes(wave)
    return result, wave


def exports(client, folder, report, result):
    for fmt in ("wav", "mp3"):
        export = ok(client.post(result["url"] + "/export", json={
            "format": fmt, "bitrate": 192, "sample_rate": result["sample_rate"]
        })).content
        report["exports"][fmt] = inspect_audio(export, result["sample_rate"], fmt.upper(), result["duration"])
        (folder / f"export.{fmt}").write_bytes(export)


def run(client, folder, report, extended):
    ok(client.post("/api/system/offline", json={"offline": True}))
    status = ok(client.get("/api/system/status")).json()
    require(status["offline"], "Modalità offline non attiva")
    report["system"] = status
    _, report["verification"] = wait(client, "models/verify", MODEL)
    model = next(m for m in ok(client.get("/api/models")).json() if m["id"] == MODEL["model"])
    require(model["installed"], "Snapshot non verificato")
    report["revision"] = model["revision"]
    print("Snapshot verificato. Avvio inferenza.", flush=True)
    try:
        design, _ = generate(client, folder, report, "design_it")
        voice, sample = save_profile(client, design)
        italian = clone(client, sample, "it")
        result, _ = generate(client, folder, report, "clone_it", italian)
        exports(client, folder, report, result)
        generate(client, folder, report, "cross_en", italian)
        _, sample = generate(client, folder, report, "tts_en")
        english = clone(client, sample, "en")
        generate(client, folder, report, "cross_it", english)
        generate(client, folder, report, "long_it", voice["id"])
        if extended:
            for name in ("technical_it", "technical_en", "dialogue_en"):
                generate(client, folder, report, name)
        require(ok(client.get("/api/system/status")).json()["loaded"], "Motore non residente")
    finally:
        _, report["unload"] = wait(client, "models/unload", MODEL)
        status = ok(client.get("/api/system/status")).json()
        require(not status["loaded"], "Motore ancora residente")
        report["after_unload"] = status


def markdown(report):
    system, exports = report["system"], report["exports"]
    lines = [
        "# Benchmark locale",
        "",
        f"Esecuzione del {report['started']}. {system['gpu']}, driver {system['driver']}, "
        f"{system['vram_total']} MiB di VRAM e {system['ram_total']} MiB di RAM.",
        "",
        f"VoxCPM2 `{report['revision']}`, Python {platform.python_version()}, PyTorch {version('torch')}, "
        f"voxcpm {version('voxcpm')}. Inferenza CUDA BF16, 10 passi, CFG 2, audio mono a 48 kHz.",
        "",
        "| Caso | Seed | Segmenti | Carico s | Sintesi s | Audio s | RTF | VRAM MiB | RAM MiB | WAV byte | RMS dBFS |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for name, row in report["cases"].items():
        lines.append(f"| {CASES[name]['label']} | {row['seed']} | {row['segments']} | {row['load_seconds']:.2f} | "
                     f"{row['seconds']:.2f} | {row['duration']:.2f} | {row['rtf']:.3f} | {row['peak_vram']:.0f} | "
                     f"{row['peak_ram']:.0f} | {row['size']} | {row['rms_db']:.1f} |")
    lines.extend([
        "",
        f"Verifica preliminare dello snapshot in {report['verification']:.2f} s. Motore scaricato in {report['unload']:.2f} s. "
        "Entrambi i tempi includono l'attesa del controllo periodico dei job, ogni 200 ms.",
        "",
        "L'avvio a freddo include la verifica integrale, l'avvio del processo e il caricamento dei pesi. "
        "Lo zero nelle righe successive indica riuso del motore. La sintesi include la preparazione del riferimento "
        "e l'unione dei segmenti. Il rapporto tra tempo di sintesi e durata audio è l'RTF. Un valore inferiore a 1 "
        "indica una generazione più veloce della riproduzione.",
        "",
        "La VRAM mostra il picco di allocazioni PyTorch per prova. La RAM indica il picco cumulativo del working set "
        "del processo di inferenza su Windows, compreso il caricamento. Le metriche escludono gli altri processi.",
        "",
        "## Verifiche",
        "",
        "Il client ASGI usa un database isolato e la modalità offline. Il test salva una voce progettata e ne "
        "reimporta il campione sintetico con consenso. La sintesi inglese fornisce un secondo campione per la "
        "direzione inversa. La lettura lunga riutilizza il profilo italiano salvato.",
        "",
        f"Esportazioni del clone italiano a 48 kHz verificate con decodifica completa. WAV di {exports['wav']['size']} byte "
        f"e MP3 a 192 kb/s di {exports['mp3']['size']} byte. Ogni file deve contenere almeno mezzo secondo di campioni "
        "finiti, variabili e con deviazione standard superiore a 0,0005. Tolleranza di durata di 50 ms.",
        "",
        "Una prova per caso. Il test non misura la fedeltà all'identità, la pronuncia, le omissioni, la naturalezza "
        "o l'espressività. Per queste valutazioni è necessario ascoltare e confrontare i file.",
        "",
        "## Riproduzione",
        "",
        f"Dalla radice del progetto eseguire `.venv\\Scripts\\python.exe scripts\\benchmark.py{report['flags']}`. "
        "Lo snapshot deve essere già disponibile sotto `models/voxcpm2`. L'opzione `--extended` aggiunge "
        "numeri, date, abbreviazioni e dialogo del [dataset originale](benchmark_cases.json). "
        "Ogni esecuzione conserva report JSON e audio sintetico in una nuova cartella `.cache/bench-*` esclusa da Git. "
        "Il riepilogo è aggiornato solo dopo il completamento di tutte le prove.",
    ])
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--extended", action="store_true", help="Include numeri, date e dialogo")
    parser.add_argument("--models", type=Path, default=ROOT / "models", help="Directory contenente voxcpm2")
    args = parser.parse_args()
    (ROOT / ".cache").mkdir(exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix="bench-", dir=ROOT / ".cache"))
    print(folder, flush=True)
    os.environ["LVS_DATA"] = str(folder)
    (folder / "model-directory.json").write_text(json.dumps({"root": str(args.models.resolve())}), "utf-8")
    from fastapi.testclient import TestClient
    from backend.main import app

    report = dict(started=datetime.now().astimezone().isoformat(timespec="seconds"), cases={}, exports={},
                  flags=" --extended" if args.extended else "")
    try:
        with TestClient(app, base_url="http://127.0.0.1:8765") as client:
            run(client, folder, report, args.extended)
    except Exception as exc:
        report["error"] = str(exc)
        raise
    finally:
        (folder / "report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), "utf-8")
    (folder / "BENCHMARKS.md").write_text(markdown(report), "utf-8")
    print("Benchmark complete. See the report in the run directory.")


if __name__ == "__main__":
    main()
