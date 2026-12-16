"""Local-only HTTP API and static desktop client."""
from __future__ import annotations

import asyncio
import os
import queue
import secrets
import subprocess
import time
from contextlib import asynccontextmanager
from typing import Literal

import psutil
from fastapi import FastAPI, Request, HTTPException, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field
from starlette.background import BackgroundTask

from . import audio, jobs, models, pronunciation, voices
from .kokoro import select_voice
from .store import DATA, fetch, items, now, put, remove, uid, wav


@asynccontextmanager
async def lifespan(app):
    jobs.recover()
    yield
    jobs.shutdown()


app = FastAPI(title="LocalVoice Studio", version="0.2.1", lifespan=lifespan, docs_url=None, redoc_url=None)
app.include_router(voices.router)


@app.get("/api/health")
def health():
    return {"app": app.title, "version": app.version, "pid": os.getpid()}


def trusted(headers):
    host = headers.get("host", "")
    return (host in ("127.0.0.1:8765", "localhost:8765")
            and headers.get("origin", "http://" + host) == "http://" + host
            and headers.get("sec-fetch-site", "none") in ("same-origin", "none"))


@app.middleware("http")
async def local(request: Request, call_next):
    if not trusted(request.headers):
        return JSONResponse({"detail": "Solo richieste locali"}, 403)
    res = await call_next(request)
    res.headers["X-Content-Type-Options"] = "nosniff"
    res.headers["Content-Security-Policy"] = ("default-src 'self'; style-src 'self' 'unsafe-inline'; "
        "media-src 'self' blob: data:; img-src 'self' data: blob:; connect-src 'self' blob:; "
        "object-src 'none'; frame-ancestors 'none'; base-uri 'none'")
    res.headers["Cross-Origin-Resource-Policy"] = "same-origin"
    if request.url.path.startswith("/api"):
        res.headers["Cache-Control"] = "no-store"
    return res


@app.exception_handler(ValueError)
async def bad_request(_, exc):
    return JSONResponse({"detail": str(exc)}, status_code=422)


class Input(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False, extra="forbid", str_strip_whitespace=True)


class Model(Input):
    model: Literal["voxcpm2", "kokoro"] = "voxcpm2"
    precision: Literal["bf16", "fp32", "fp16"] = "bf16"
    device: Literal["cuda", "cpu"] = "cuda"


class Speech(Model):
    text: str = Field(min_length=1)
    style: str = ""
    language: Literal["it", "en", "auto"] = "auto"
    voice_id: str | None = None
    seed: int | None = Field(None, ge=0, le=2**53-1)
    steps: int = Field(10, ge=1, le=100)
    cfg: float = Field(2, ge=0, le=10)
    variants: int = Field(1, ge=1)
    enhanced: bool = False
    stream: bool = False
    pronunciation: bool = False


def speech_options(body: Speech):
    params = body.model_dump()
    if body.pronunciation:
        if body.language != "it" or body.model != "voxcpm2":
            raise ValueError("Il dizionario è disponibile per VoxCPM2 con lingua Italiano")
        spoken, matches = pronunciation.apply(body.text, pronunciation.load())
        if matches:
            params.update(spoken_text=spoken, pronunciation_matches=matches)
    return params


@app.post("/api/tts")
def generate(body: Speech):
    if body.model == "kokoro":
        body.voice_id = select_voice(body.model_dump())
        body.device, body.precision = "cpu", "fp32"
    elif body.voice_id:
        fetch("voices", body.voice_id)
    return jobs.submit("tts", speech_options(body))


@app.post("/api/voices/design")
def design(body: Speech):
    if body.model != "voxcpm2":
        raise ValueError("Scegliere VoxCPM2 per la progettazione di una voce")
    if not body.style or body.voice_id:
        raise ValueError("Descrivere una nuova voce senza selezionare un profilo")
    return jobs.submit("design", speech_options(body))


@app.get("/api/pronunciation")
def read_dictionary():
    return dict(pronunciation.load().model_dump(), espeak=pronunciation.espeak_available())


@app.put("/api/pronunciation")
def save_dictionary(body: pronunciation.Dictionary):
    return pronunciation.save(body)


@app.post("/api/pronunciation/preview")
def pronunciation_preview(body: pronunciation.Preview):
    spoken, matches = pronunciation.apply(body.text, body)
    return {"text": spoken, "matches": matches}


@app.post("/api/pronunciation/phonetics")
def pronunciation_phonetics(body: pronunciation.Phonetics):
    return {"ipa": pronunciation.phonetics(body.words)}


class ComparePronunciation(Input):
    speech: Speech
    rules: list[pronunciation.Rule] = Field(max_length=250)


@app.post("/api/pronunciation/compare")
def pronunciation_compare(body: ComparePronunciation):
    speech = body.speech
    if speech.language != "it" or speech.model != "voxcpm2":
        raise ValueError("Scegliere Italiano e VoxCPM2")
    if speech.voice_id:
        fetch("voices", speech.voice_id)
    spoken, matches = pronunciation.apply(speech.text, pronunciation.Dictionary(rules=body.rules))
    if not matches:
        raise ValueError("Il dizionario non cambia il testo di prova")
    seed = speech.seed if speech.seed is not None else secrets.randbits(31)
    params = dict(speech.model_dump(), spoken_text=spoken, pronunciation_matches=matches,
                  pronunciation=True, stream=False, variants=2, seed=seed)
    return jobs.submit("pronunciation_compare", params)


@app.get("/api/jobs")
def history():
    return items("jobs")


@app.get("/api/jobs/{key}")
def job_status(key: str):
    return fetch("jobs", key)


@app.post("/api/jobs/{key}/cancel")
def cancel(key: str):
    with jobs.lock:
        if key in jobs.cancels:
            jobs.cancels[key].set()
    return job_status(key)


@app.get("/api/jobs/{key}/stream")
def stream(key: str):
    """Single listener. Raw PCM mono, 48 kHz, IEEE float32 little endian."""
    with jobs.lock:
        pipe = jobs.streams.get(key)
        if pipe is None:
            raise HTTPException(404, "Anteprima non attiva")
        if pipe.claimed:
            raise HTTPException(409, "Anteprima già aperta")
        pipe.claimed = True

    async def frames():
        while True:
            try:
                yield pipe.frames.get_nowait()
            except queue.Empty:
                if pipe.finished.is_set():
                    return
                await asyncio.sleep(.035)

    return StreamingResponse(frames(), media_type="application/octet-stream")


@app.websocket("/api/events")
async def events(sock: WebSocket):
    if not trusted(sock.headers):
        return await sock.close(code=1008)
    await sock.accept()
    try:
        while True:
            await sock.send_json([fetch("jobs", key) for key in list(jobs.cancels)])
            await asyncio.sleep(.5)
    except WebSocketDisconnect:
        pass


@app.get("/api/models")
def catalog():
    return [models.snapshot(key).info() for key in ("voxcpm2", "kokoro", "openvoice", "diarization", "bandit")]


class ModelAction(Model):
    model: Literal["voxcpm2", "kokoro", "openvoice", "diarization", "bandit"] = "voxcpm2"
    path: str | None = None


@app.post("/api/models/{action}")
def manage(action: Literal["load", "unload", "verify", "import", "delete", "archive", "configure", "download"],
           body: ModelAction = ModelAction()):
    if action in {"load", "unload"} and body.model not in {"voxcpm2", "kokoro"}:
        raise HTTPException(422, "Il modello viene caricato durante il lavoro")
    if action == "download" and jobs.offline():
        raise HTTPException(409, "Disattivare la modalità offline per scaricare")
    return jobs.submit(action, body.model_dump(), action + " · " + models.snapshot(body.model).name)


class Network(Input):
    offline: bool


@app.post("/api/system/offline")
def network(body: Network):
    if body.offline:
        for key in list(jobs.cancels):
            if job_status(key)["kind"] in ("download", "language_download"):
                cancel(key)
    return put("settings", {"id": "network", "offline": body.offline})


def gpu_status():
    query = "name,driver_version,memory.used,memory.total,utilization.gpu,temperature.gpu,compute_cap"
    try:
        raw = subprocess.check_output(["nvidia-smi", "--query-gpu=" + query, "--format=csv,noheader,nounits"],
                                      timeout=4, text=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        name, driver, used, total, util, temp, cc = raw.splitlines()[0].split(", ")
        return dict(gpu=name, driver=driver, cuda=True, vram_used=int(used), vram_total=int(total),
                    gpu_util=int(util), temp=float(temp) if temp.replace(".", "", 1).isdigit() else None,
                    compute_cap=cc)
    except (OSError, ValueError, IndexError, subprocess.SubprocessError):
        return dict(gpu="CPU", driver="", cuda=False, vram_used=0, vram_total=0, gpu_util=0, temp=None)


@app.get("/api/system/status")
def status():
    mem = psutil.virtual_memory()
    return dict(gpu_status(), offline=jobs.offline(), loaded=jobs.engine.loaded,
                ram_used=round((mem.total-mem.available)/2**20), ram_total=round(mem.total/2**20),
                cpu_util=psutil.cpu_percent(), version=app.version)


@app.get("/api/audio")
def audio_list():
    return items("audio")


@app.post("/api/audio/import")
def import_audio(file: UploadFile):
    original = voices.record(file)
    key = uid()
    try:
        x, sr = audio.read_audio(original)
        stats = audio.export_audio(x, sr, DATA / "audio" / (key + ".wav"))
    except Exception:
        original.unlink(missing_ok=True)
        raise
    return jobs.add_audio(key, stats, file.filename, kind="import", original=original.name)


@app.get("/api/audio/{key}")
def serve(key: str):
    return FileResponse(wav("audio", key), media_type="audio/wav")


class Edit(Input):
    effects: audio.Effects = audio.Effects()


class Export(Edit):
    format: Literal["wav", "mp3", "flac", "ogg"] = "wav"
    sample_rate: int | None = None
    bitrate: int | None = None


@app.post("/api/audio/{key}/export")
def export(key: str, body: Export):
    entry = fetch("audio", key)
    if (entry.get("channels", 1) > 1 and body.format == "wav"
            and body.sample_rate in {None, entry["sample_rate"]} and body.effects == audio.Effects()):
        return FileResponse(wav("audio", key), media_type="audio/wav", filename=f"LocalVoice-{key[:8]}.wav")
    x, sr = audio.read_audio(wav("audio", key))
    out = DATA / "temp" / (uid() + "." + body.format)
    audio.export_audio(x, sr, out, body.sample_rate, body.bitrate, body.effects)
    return FileResponse(out, filename=f"LocalVoice-{key[:8]}.{body.format}", background=BackgroundTask(out.unlink))


@app.post("/api/audio/{key}/edit")
def edit(key: str, body: Edit):
    obj = fetch("audio", key)
    return jobs.submit("edit", dict(body.model_dump(), audio_id=key), obj["text"])


class Clip(BaseModel, extra="allow", allow_inf_nan=False):
    audio_id: str
    start: float = Field(0, ge=0)
    trim_start: float = Field(0, ge=0)
    trim_end: float | None = None
    volume: float = 0
    fade_in: float = Field(0, ge=0)
    fade_out: float = Field(0, ge=0)


class Track(BaseModel, extra="allow", allow_inf_nan=False):
    name: str
    voice_id: str | None = None
    clips: list[Clip]
    volume: float = 0
    mute: bool = False
    solo: bool = False


class Project(BaseModel, extra="allow"):
    name: str = Field(pattern=r"\S")
    tracks: list[Track]


@app.get("/api/projects")
def projects():
    return items("projects")


@app.post("/api/projects")
def new_project(body: Project):
    return put("projects", dict(body.model_dump(), id=uid(), updated_at=now()))


@app.get("/api/projects/{key}")
def get_project(key: str):
    return fetch("projects", key)


@app.put("/api/projects/{key}")
def change_project(key: str, body: Project):
    get_project(key)
    return put("projects", dict(body.model_dump(), id=key, updated_at=now()))


@app.delete("/api/projects/{key}")
def delete_project(key: str):
    remove("projects", key)
    return {"deleted": key}


class Mix(Input):
    track: int | None = Field(None, ge=0)


@app.post("/api/projects/{key}/mix")
def mix(key: str, body: Mix):
    obj = get_project(key)
    tracks = obj["tracks"]
    if body.track is not None:
        if body.track >= len(tracks):
            raise ValueError("Traccia assente")
        tracks = [dict(tracks[body.track], mute=False)]
    return jobs.submit("mix", dict(tracks=tracks, project_id=key), obj["name"])


class Ratings(Input):
    naturalness: int | None = Field(None, ge=1, le=5)
    expression: int | None = Field(None, ge=1, le=5)
    similarity: int | None = Field(None, ge=1, le=5)
    notes: str = ""


@app.get("/api/benchmarks")
def benchmarks():
    scores = {doc["id"]: doc for doc in items("ratings")}
    lexical = {doc["id"]: doc for doc in items("metrics")}
    return [dict(doc, ratings=scores.get(doc["id"], {}), metrics=lexical.get(doc["id"]))
            for doc in items("audio") if doc.get("model")]


@app.post("/api/benchmarks/{key}")
def rate(key: str, body: Ratings):
    fetch("audio", key)
    return put("ratings", dict(body.model_dump(), id=key))


class OpenSpeech(Input):
    model: Literal["voxcpm2"] = "voxcpm2"
    input: str
    voice: str = "auto"
    instructions: str = ""
    response_format: Literal["wav", "mp3", "flac"] = "mp3"
    speed: float = Field(1, ge=.5, le=2)


@app.post("/v1/audio/speech")
def speech(body: OpenSpeech):
    job = generate(Speech(text=body.input, voice_id=None if body.voice == "auto" else body.voice,
                          style=body.instructions))
    while job["status"] in ("queued", "running"):
        time.sleep(.2)
        job = job_status(job["id"])
    if job["status"] != "done":
        raise HTTPException(409, job["error"] or job["status"])
    return export(job["results"][0]["id"], Export(format=body.response_format, effects=audio.Effects(speed=body.speed)))


from . import production

app.include_router(production.router)

dist = models.ROOT / "frontend" / "dist"
if dist.is_dir():
    app.mount("/", StaticFiles(directory=dist, html=True), name="desktop")
