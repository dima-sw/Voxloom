"""Persistent FIFO job coordination with a single model resident at a time."""
from __future__ import annotations

import queue
import threading
import time
import traceback
from concurrent.futures import ThreadPoolExecutor

from .store import DATA, fetch, items, now, put, uid, wav
from . import audio, models
from .kokoro import StudioEngine

engine = StudioEngine()
pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="studio")
cancels = {}
streams = {}
lock = threading.RLock()


class Preview:
    def __init__(self):
        self.frames = queue.Queue(maxsize=256)
        self.finished = threading.Event()
        self.claimed = False

    def put(self, data):
        try:
            self.frames.put_nowait(data)
        except queue.Full:
            pass


def offline():
    return (fetch("settings", "network", False) or {"offline": True})["offline"]


def recover():
    for job in items("jobs"):
        if job["status"] in ("running", "queued"):
            put("jobs", dict(job, status="error", error="Sessione interrotta. Riprovare."))


def shutdown():
    with lock:
        for event in cancels.values():
            event.set()
    pool.submit(engine.unload).result()


def add_audio(key, stats, text, **kwargs):
    size = (DATA / "audio" / (key + ".wav")).stat().st_size
    return put("audio", dict({"seconds": 0, "load_seconds": 0, "peak_vram": 0, "peak_ram": 0,
                              "rtf": 0, "seed": None}, **stats, id=key, size=size, text=text,
                             created_at=now(), url=f"/api/audio/{key}", **kwargs))


def generate(job, cancel, progress):
    p = job["params"]
    voice = fetch("voices", p["voice_id"]) if p.get("voice_id") and p["model"] == "voxcpm2" else None
    if voice and not voice["authorized"]:
        raise ValueError("Consenso mancante")
    if p.get("enhanced") and not (voice and voice.get("transcript")):
        raise ValueError("Enhanced richiede la trascrizione del campione")
    for i in range(p["variants"]):
        if cancel.is_set():
            raise InterruptedError()
        key = uid()
        req = dict(p, output=str(DATA / "audio" / (key + ".wav")))
        comparing = job["kind"] == "pronunciation_compare"
        spoken = p["text"] if comparing and i == 0 else p.get("spoken_text", p["text"])
        req["text"] = spoken
        if p.get("seed") is not None and not comparing:
            req["seed"] += i
        if voice:
            req["reference"] = str(wav("voices", voice["id"]))
            if p.get("enhanced"):
                req["transcript"] = voice["transcript"].rstrip() + " "
        stream = streams.get(job["id"])
        stats = engine.render(req, lambda fraction: progress((i + fraction) / p["variants"] * 100),
                              cancel, stream.put if stream else None)
        labels = {"pronunciation_variant": "original" if i == 0 else "dictionary"} if comparing else {}
        if spoken != p["text"]:
            labels["spoken_text"] = spoken
        job["results"].append(add_audio(key, stats, p["text"], language=p["language"], model=p["model"],
                                        job_id=job["id"], kind=job["kind"], **labels))
        progress(100 * (i + 1) / p["variants"])


def postprocess(job, cancel):
    key, p = uid(), job["params"]
    if job["kind"] == "edit":
        x, sr = audio.read_audio(wav("audio", p["audio_id"]))
    else:
        tracks = p["tracks"]
        for track in tracks:
            for clip in track["clips"]:
                clip["path"] = str(wav("audio", clip["audio_id"]))
        try:
            x, sr = audio.mix_tracks(tracks), 48000
        finally:
            for track in tracks:
                for clip in track["clips"]:
                    clip.pop("path", None)
    if cancel.is_set():
        raise InterruptedError()
    path = DATA / "audio" / (key + ".wav")
    stats = audio.export_audio(x, sr, path, effects=p.get("effects"))
    if cancel.is_set():
        path.unlink(missing_ok=True)
        raise InterruptedError()
    job["results"].append(add_audio(key, stats, job["text"], kind=job["kind"], job_id=job["id"]))


def execute(job, cancel):
    key, kind, p = job["id"], job["kind"], job["params"]
    last_write = 0.0

    def progress(percent):
        nonlocal last_write
        if cancel.is_set():
            raise InterruptedError()
        job["progress"] = min(99.9, round(percent, 2))
        current = time.monotonic()
        if current - last_write >= .2 or percent >= 100:
            put("jobs", job)
            last_write = current

    try:
        job.update(status="running", started_at=now())
        progress(0)
        if kind in ("tts", "design", "pronunciation_compare"):
            generate(job, cancel, progress)
        elif kind in ("mix", "edit"):
            postprocess(job, cancel)
        elif kind in ("language_download", "transcribe", "dubbing_analysis", "dubbing_render",
                      "measure_asr", "voice_conversion", "diarization", "separation"):
            from .production import run
            job["detail"] = run(job, progress, cancel)
        elif kind == "load":
            job["load_seconds"] = engine.load(p, cancel)
        else:
            engine.unload()
            if kind != "unload":
                if kind == "download" and offline():
                    raise ValueError("Download bloccato dalla modalità offline")
                job["detail"] = models.snapshot(p.get("model", models.ID)).run(kind, p.get("path"), progress, cancel)
        job.update(status="done", progress=100)
    except InterruptedError:
        job.update(status="cancelled")
    except Exception as exc:
        traceback.print_exc()
        msg = str(exc)
        if "out of memory" in msg.lower():
            msg = "VRAM insufficiente. Motore liberato, chiudere altri programmi e riprovare con BF16."
        job.update(status="error", error=msg or type(exc).__name__)
    finally:
        with lock:
            job.update(finished_at=now())
            put("jobs", job)
            cancels.pop(key, None)
            if key in streams:
                streams[key].finished.set()
                timer = threading.Timer(60, streams.pop, args=(key, None))
                timer.daemon = True
                timer.start()


def submit(kind, params, title=""):
    key = uid()
    job = dict(id=key, created_at=now(), kind=kind, text=params.get("text", title or kind),
               params=params, status="queued", progress=0, results=[], error=None)
    with lock:
        if params.get("stream"):
            streams[key] = Preview()
        cancels[key] = threading.Event()
        put("jobs", job)
        pool.submit(execute, job, cancels[key])
    return fetch("jobs", key)
