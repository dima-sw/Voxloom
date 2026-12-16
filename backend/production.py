"""Offline transcription, revision and export of dubbed video."""
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Literal

import numpy as np
from fastapi import APIRouter, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field

from . import audio, conversion, diarization, jobs, language, metrics, models, separation, voices
from .store import DATA, fetch, put, uid, wav

router = APIRouter(prefix="/api", tags=["Production"])


@router.get("/tools")
def tools():
    return dict(language.info(), diarization=models.snapshot("diarization").info()["installed"],
                separation=models.snapshot("bandit").info()["installed"])


@router.post("/tools/download")
def download_tools():
    if jobs.offline():
        raise HTTPException(409, "Disattivare la modalità offline per scaricare")
    return jobs.submit("language_download", {}, "Whisper Base · OPUS-MT")


def ingest(file, source, translate, *, speakers=None, detect_speakers=False, isolate=False, device="cuda"):
    available = language.info()
    if not available["asr"] or (translate and not available["translation"]):
        raise HTTPException(409, "Installare i modelli di lingua in Modelli AI")
    if detect_speakers and not models.snapshot("diarization").info()["installed"]:
        raise HTTPException(409, "Installare i modelli di diarizzazione in Modelli AI")
    if isolate and not models.snapshot("bandit").info()["installed"]:
        raise HTTPException(409, "Installare BandIt v2 in Modelli AI")
    path = voices.record(file)
    return jobs.submit("dubbing_analysis" if translate else "transcribe",
                       {"recording_id": path.name, "language": source, "speakers": speakers,
                        "detect_speakers": detect_speakers, "isolate": isolate, "device": device},
                       file.filename or "Audio")


@router.post("/transcribe")
def transcribe(file: UploadFile, language: Literal["auto", "it", "en"] = Form("auto")):
    return ingest(file, language, False)


@router.post("/voice-conversion")
def convert_voice(file: UploadFile, consent: bool = Form(False), reference: UploadFile | None = None,
                  voice_id: str | None = Form(None), device: Literal["cuda", "cpu"] = Form("cuda")):
    if not consent:
        raise HTTPException(403, "Confermare l’autorizzazione per sorgente e riferimento")
    if bool(voice_id) == bool(reference):
        raise ValueError("Selezionare un profilo o caricare un riferimento")
    if voice_id and not fetch("voices", voice_id)["authorized"]:
        raise HTTPException(403, "Profilo senza consenso")
    if not models.snapshot("openvoice").info()["installed"]:
        raise HTTPException(409, "Installare OpenVoice V2 in Modelli AI")
    with ExitStack() as cleanup:
        source = voices.record(file)
        cleanup.callback(source.unlink, missing_ok=True)
        target = voices.record(reference) if reference else None
        if target:
            cleanup.callback(target.unlink, missing_ok=True)
        job = jobs.submit("voice_conversion", dict(recording_id=source.name, voice_id=voice_id,
                          reference_id=target.name if target else None, device=device, consent=True),
                          Path(file.filename or "Audio").name)
        cleanup.pop_all()
    return job


@router.post("/benchmarks/{key}/measure")
def measure(key: str):
    result = fetch("audio", key)
    if not result.get("model") or not metrics.tokens(result["text"]):
        raise ValueError("È richiesta una generazione con il testo originale")
    if not language.info()["asr"]:
        raise HTTPException(409, "Installare Whisper Base in Modelli AI")
    return jobs.submit("measure_asr", {"audio_id": key}, "WER · CER")


@router.post("/dubbing/analyze")
def analyze(file: UploadFile, language: Literal["auto", "it", "en"] = Form("auto"),
            detect_speakers: bool = Form(False), speakers: int | None = Form(None, ge=1),
            isolate: bool = Form(False), device: Literal["cuda", "cpu"] = Form("cuda")):
    return ingest(file, language, True, speakers=speakers, detect_speakers=detect_speakers,
                  isolate=isolate, device=device)


@router.post("/diarization")
def diarize(file: UploadFile, speakers: int | None = Form(None, ge=1)):
    if not models.snapshot("diarization").info()["installed"]:
        raise HTTPException(409, "Installare i modelli di diarizzazione in Modelli AI")
    path = voices.record(file)
    return jobs.submit("diarization", {"recording_id": path.name, "speakers": speakers}, file.filename or "Audio")


@router.post("/separation")
def separate(file: UploadFile, device: Literal["cuda", "cpu"] = Form("cuda")):
    if not models.snapshot("bandit").info()["installed"]:
        raise HTTPException(409, "Installare BandIt v2 in Modelli AI")
    path = voices.record(file)
    return jobs.submit("separation", {"recording_id": path.name, "device": device}, file.filename or "Audio")


class Line(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    start: float = Field(ge=0)
    end: float = Field(gt=0)
    text: str = Field(pattern=r"\S")
    voice_id: str | None = None


class Dub(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    analysis_id: str
    lines: list[Line] = Field(min_length=1)
    video: bool = True
    music_gain: float | None = Field(None, ge=-45, le=6)
    sfx_gain: float | None = Field(None, ge=-45, le=6)


@router.post("/dubbing")
def submit_dub(body: Dub):
    analyzed = fetch("jobs", body.analysis_id)
    if analyzed["kind"] != "dubbing_analysis" or analyzed["status"] != "done":
        raise ValueError("Prima completare l’analisi per il doppiaggio")
    for line in body.lines:
        if line.end <= line.start:
            raise ValueError("Il termine deve seguire l’inizio")
        if line.voice_id and not fetch("voices", line.voice_id)["authorized"]:
            raise ValueError("Consenso mancante")
    stems = analyzed["detail"].get("stems", {})
    if ((body.music_gain is not None and "music" not in stems)
            or (body.sfx_gain is not None and "sfx" not in stems)):
        raise ValueError("Prima separare musica ed effetti dal file sorgente")
    return jobs.submit("dubbing_render", dict(body.model_dump(),
                       stems=stems,
                       recording_id=analyzed["params"]["recording_id"],
                       language=analyzed["detail"]["target_language"]), analyzed["text"])


@router.get("/dubbing/{key}/video")
def video(key: str):
    job = fetch("jobs", key)
    if not (job["kind"] == "dubbing_render" and job["status"] == "done" and job["params"]["video"]):
        raise HTTPException(404, "Video non disponibile")
    return FileResponse(DATA / "exports" / (job["id"] + ".mp4"), filename=f"Doppiaggio-{key[:8]}.mp4")


def run(job, progress, cancel):
    kind, options = job["kind"], job["params"]
    if kind == "language_download":
        if jobs.offline():
            raise ValueError("Download bloccato dalla modalità offline")
        return language.download(progress, cancel)
    if kind in {"transcribe", "dubbing_analysis"}:
        jobs.engine.unload()
        path = DATA / "recordings" / options["recording_id"]
        turns, separated = None, None
        done = 0
        if options.get("isolate"):
            separated = separate_stems(job, path, lambda p: progress(p * .45), cancel)
            path = wav("audio", separated["stems"]["speech"])
            done = 45
        if options.get("detect_speakers"):
            turns = diarization.analyze(path, options["speakers"], lambda p: progress(done + p * .20), cancel)
            done += 20
        result = language.run(path, options["language"], kind == "dubbing_analysis",
                              lambda p: progress(done + p * (100 - done) / 100), cancel,
                              turns["segments"] if turns else None)
        return dict(result, diarization=turns, stems=separated["stems"] if separated else {})
    if kind == "diarization":
        jobs.engine.unload()
        return diarization.analyze(DATA / "recordings" / options["recording_id"],
                                   options["speakers"], progress, cancel)
    if kind == "separation":
        jobs.engine.unload()
        return separate_stems(job, DATA / "recordings" / options["recording_id"], progress, cancel)
    if kind == "measure_asr":
        jobs.engine.unload()
        key = options["audio_id"]
        result = fetch("audio", key)
        transcript = language.run(wav("audio", key), result.get("language", "auto"), False, progress, cancel)
        return put("metrics", dict(metrics.compare(result["text"], transcript["text"]), id=key))
    if kind == "voice_conversion":
        jobs.engine.unload()
        source = DATA / "recordings" / options["recording_id"]
        target = (wav("voices", options["voice_id"]) if options["voice_id"]
                  else DATA / "recordings" / options["reference_id"])
        key = uid()
        output = DATA / "audio" / (key + ".wav")
        try:
            stats = conversion.convert(source, target, output, options["device"], progress, cancel)
            job["results"].append(jobs.add_audio(key, stats, job["text"], kind=kind, engine="openvoice",
                                                job_id=job["id"]))
        except Exception:
            output.unlink(missing_ok=True)
            raise
        return {"device": stats["device"], "source_duration": stats["source_duration"]}
    return render_dub(job, progress, cancel)


def separate_stems(job, path, progress, cancel):
    with TemporaryDirectory(dir=DATA / "temp") as work:
        folder = Path(work)
        report = separation.separate(path, folder, job["params"]["device"], progress, cancel)
        ids = {}
        for stem, stats in report["stems"].items():
            key = uid()
            (folder / (stem + ".wav")).replace(DATA / "audio" / (key + ".wav"))
            job["results"].append(jobs.add_audio(key, stats, f"{job['text']} · {stem}", kind="separation",
                                                 engine="bandit", stem=stem, job_id=job["id"]))
            ids[stem] = key
    return dict(report, stems=ids)


def render_dub(job, progress, cancel):
    options = job["params"]
    original = DATA / "recordings" / options["recording_id"]
    lines = options["lines"]
    rate = 48000
    with TemporaryDirectory(dir=DATA / "temp") as work:
        paths = []
        adjusted = 0
        for index, line in enumerate(lines):
            if cancel.is_set():
                raise InterruptedError()
            path = Path(work) / f"{index}.wav"
            voice = line.get("voice_id")
            req = dict(model="voxcpm2", text=line["text"], style="", cfg=2, steps=10, output=str(path))
            if voice:
                req["reference"] = str(wav("voices", voice))
            elif index:
                req["reference"] = str(paths[0]["path"])
            jobs.engine.render(req, lambda fraction: progress(85 * (index + fraction) / len(lines)), cancel)
            x, sr = audio.read_audio(path, rate)
            duration = line["end"] - line["start"]
            speed = min(2, max(.5, len(x) / (sr * duration)))
            aligned = audio.apply_effects(x, sr, {"speed": speed, "fade_in": .004, "fade_out": .02})
            if len(aligned) > (duration + .1) * sr:
                adjusted += 1
            adjusted_path = Path(work) / f"aligned-{index}.wav"
            audio.export_audio(aligned, sr, adjusted_path)
            paths.append({"path": adjusted_path, "start": line["start"]})
        progress(90)
        mixed = audio.mix_tracks([{"clips": paths}], rate)
        original_audio, _ = audio.read_audio(original, rate)
        # Pad trailing gaps to match the source, preserving all translated speech.
        if len(original_audio) > len(mixed):
            mixed = np.pad(mixed, (0, len(original_audio) - len(mixed)))
        target = Path(work) / "dub.wav"
        backgrounds = [(stem, options[stem + "_gain"]) for stem in ("music", "sfx")
                       if options.get(stem + "_gain") is not None]
        if backgrounds:
            stereo = np.repeat(mixed[:, None], 2, axis=1)
            for stem, gain in backgrounds:
                backing = separation.read_stereo(wav("audio", options["stems"][stem]), rate)
                count = min(len(backing), len(stereo))
                stereo[:count] += backing[:count] * 10 ** (gain / 20)
            stats = separation.write_track(target, stereo, rate)
        else:
            stats = audio.export_audio(mixed, rate, target)
        key = uid()
        if options["video"]:
            partial = Path(work) / "dub.mp4"
            audio._ffmpeg(["-protocol_whitelist", "file", "-format_whitelist", "mov,matroska,avi,mpegts",
                           "-i", str(original), "-i", str(target), "-map", "0:v:0", "-map", "1:a:0",
                           "-c:v", "libx264", "-preset", "fast", "-c:a", "aac", "-b:a", "192k",
                           "-map_metadata", "-1", "-movflags", "+faststart", str(partial)])
            progress(99)
            partial.replace(DATA / "exports" / (job["id"] + ".mp4"))
        target.replace(DATA / "audio" / (key + ".wav"))
    job["results"].append(jobs.add_audio(key, stats, job["text"], kind=job["kind"], job_id=job["id"]))
    return {"video_url": f"/api/dubbing/{job['id']}/video" if options["video"] else None,
            "overruns": adjusted, "language": options["language"]}
