"""Consented reference acquisition and portable, non-executable voice profiles."""
from __future__ import annotations

import hashlib
import io
import json
import shutil
import zipfile
import zlib
from contextlib import ExitStack
from typing import Literal

import numpy as np
import soundfile as sf
from fastapi import APIRouter, HTTPException, UploadFile, Form, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field

from . import audio, models
from .store import DATA, fetch, items, now, put, remove, uid, wav

router = APIRouter(prefix="/api/voices", tags=["Voices"])


class Profile(BaseModel):
    name: str = Field(min_length=1, pattern=r"\S")
    description: str = ""
    language: Literal["it", "en", "auto"] = "auto"
    tags: list[str] = []
    transcript: str = ""


class Save(Profile):
    audio_id: str


class Changes(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str | None = Field(default=None, pattern=r"\S")
    description: str | None = None
    language: Literal["it", "en", "auto"] | None = None
    tags: list[str] | None = None
    transcript: str | None = None


def _copy_reference(source, path):
    """Keep archived reference bytes intact. An import must not add another fade."""
    with sf.SoundFile(source) as stream:
        if (stream.format != "WAV" or stream.subtype not in ("PCM_16", "PCM_24")
                or stream.samplerate != 16000 or stream.channels != 1
                or not 0 < stream.frames <= source.stat().st_size // 2):
            raise ValueError("Il riferimento deve essere WAV PCM mono a 16 kHz")
        samples = stream.read(dtype="float32")
        if len(samples) != stream.frames or np.ptp(samples) <= 1e-5:
            raise ValueError("Riferimento incompleto o silenzioso")
    stats = audio.analyze(samples, 16000)
    shutil.copyfile(source, path)
    return dict(stats, format="wav", bytes=path.stat().st_size)


def write_voice(profile, source_paths, category, meta, start=0, end=None, trim=False, *, prepared=False):
    key = uid()
    path = DATA / "voices" / (key + ".wav")
    with ExitStack() as rollback:
        rollback.callback(path.unlink, missing_ok=True)
        if prepared:
            stats = _copy_reference(source_paths[0], path)
        else:
            stats = audio.prepare_reference(source_paths, path, start=start, end=end, trim=trim, sr=16000)
        with path.open("rb") as stream:
            meta.update(stats, sha256=hashlib.file_digest(stream, "sha256").hexdigest())
        doc = put("voices", dict(profile.model_dump(), id=key, type=category, metadata=meta,
                                 languages=["it", "en"], model=models.ID, authorized=True,
                                 created_at=now(), url=f"/api/voices/{key}/sample"))
        rollback.pop_all()
        return doc


def record(file):
    path = DATA / "recordings" / uid()
    with ExitStack() as rollback:
        with path.open("xb") as target:
            rollback.callback(path.unlink, missing_ok=True)
            shutil.copyfileobj(file.file, target)
        rollback.pop_all()
    return path


@router.get("")
def voices():
    return items("voices")


@router.post("/clone")
def clone(files: list[UploadFile], name: str = Form(), consent: bool = Form(False),
          description: str = Form(""), language: str = Form("auto"), tags: str = Form(""),
          start: float = Form(0), end: float | None = Form(None),
          trim: bool = Form(True), transcript: str = Form("")):
    if not consent:
        raise HTTPException(403, "Confermare i diritti di utilizzo della voce")
    profile = Profile(name=name, language=language, tags=[s.strip() for s in tags.split(",") if s.strip()],
                      description=description, transcript=transcript.strip())
    with ExitStack() as rollback:
        paths = []
        for file in files:
            path = record(file)
            rollback.callback(path.unlink, missing_ok=True)
            paths.append(path)
        doc = write_voice(profile, paths, "clone",
                          dict(consented_at=now(), source="upload", originals=[x.name for x in paths],
                               filenames=[x.filename for x in files], start=start, end=end, trim=trim),
                          start, end, trim)
        rollback.pop_all()
        return doc


@router.post("/design/save")
def save_design(body: Save):
    result = fetch("audio", body.audio_id)
    if result["kind"] not in ("design", "tts"):
        raise ValueError("È richiesta una generazione sintetica")
    job = fetch("jobs", result["job_id"])
    if job["params"].get("voice_id"):
        raise ValueError("Usare la voce di origine o importare un riferimento con consenso")
    fields = Profile.model_validate(body.model_dump())
    duration = result["duration"]
    fields.transcript = result["text"] if duration <= 12 else ""
    return write_voice(fields, [wav("audio", body.audio_id)], "design",
                       dict(source="synthetic", audio_id=body.audio_id, seed=result["seed"],
                            revision=models.REVISION, params=job["params"]), end=min(duration, 12))


@router.post("/import")
def restore(file: UploadFile, consent: bool = Form(False)):
    if not consent:
        raise HTTPException(403, "Confermare i diritti di utilizzo della voce")
    try:
        with zipfile.ZipFile(file.file) as z, ExitStack() as rollback:
            if sorted(z.namelist()) != ["reference.wav", "voice.json"]:
                raise ValueError("Contenuto dell'archivio voce non valido")
            if z.getinfo("voice.json").file_size > 4_000_000 or z.getinfo("reference.wav").file_size > 256_000_000:
                raise ValueError("Profilo troppo grande")
            data = json.loads(z.read("voice.json"))
            # Unknown provenance fields are retained for audit only. Reject
            # non-finite numbers and invalid Unicode before persisting them.
            json.dumps(data, ensure_ascii=False, allow_nan=False).encode("utf-8")
            profile = Profile.model_validate(data)
            path = DATA / "recordings" / uid()
            with z.open("reference.wav") as source, path.open("xb") as target:
                rollback.callback(path.unlink, missing_ok=True)
                shutil.copyfileobj(source, target)
            with path.open("rb") as stream:
                if data["metadata"]["sha256"] != hashlib.file_digest(stream, "sha256").hexdigest():
                    raise ValueError("Hash del campione non valido")
            # Imported IDs, URLs and authorizations never become trusted local fields.
            meta = dict(source="archive", consented_at=now(), original_type=data.get("type"),
                        original_profile=data, originals=[path.name])
            doc = write_voice(profile, [path], "clone", meta, prepared=True)
            rollback.pop_all()
            return doc
    except (zipfile.BadZipFile, KeyError, TypeError, RuntimeError, zlib.error, EOFError) as exc:
        raise ValueError("Archivio voce non valido") from exc


@router.get("/{key}")
def voice(key: str):
    return fetch("voices", key)


@router.get("/{key}/sample")
def sample(key: str):
    return FileResponse(wav("voices", key), media_type="audio/wav")


@router.get("/{key}/export")
def archive(key: str):
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as z:
        z.writestr("voice.json", json.dumps(voice(key), ensure_ascii=False))
        z.write(wav("voices", key), "reference.wav")
    return Response(data.getvalue(), media_type="application/zip",
                    headers={"Content-Disposition": f'attachment; filename="voice-{key}.zip"'})


@router.post("/{key}/duplicate")
def duplicate(key: str):
    doc = voice(key)
    new = uid()
    target = DATA / "voices" / (new + ".wav")
    with ExitStack() as rollback:
        rollback.callback(target.unlink, missing_ok=True)
        shutil.copyfile(wav("voices", key), target)
        result = put("voices", dict(doc, id=new, name=doc["name"] + " (2)", created_at=now(),
                                    url=f"/api/voices/{new}/sample"))
        rollback.pop_all()
        return result


@router.patch("/{key}")
def update(key: str, changes: Changes):
    return put("voices", dict(voice(key), **changes.model_dump(exclude_none=True)))


@router.delete("/{key}")
def delete(key: str):
    path = wav("voices", key)
    remove("voices", key)
    path.unlink(missing_ok=True)
    return {"deleted": key}
