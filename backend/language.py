"""Local Whisper transcription and OPUS-MT translation on a disposable worker."""
from __future__ import annotations

import argparse
import json
import multiprocessing as mp
import os
import threading
from pathlib import Path
from typing import Callable, Literal, NotRequired, TypedDict

from filelock import FileLock

from . import models
from .engine import offline

LANGUAGE_ASSETS = Path(__file__).with_name("language_assets.json")
ASR = "whisper-base"
TRANSLATORS = {"it": "opus-mt-it-en", "en": "opus-mt-en-it"}
Progress = Callable[[float], None]
Language = Literal["it", "en", "auto"]


class Segment(TypedDict):
    start: float
    end: float
    text: str
    translation: str | None
    speaker: NotRequired[int | None]


class Transcript(TypedDict):
    text: str
    language: str
    target_language: str | None
    segments: list[Segment]
    device: str


def _snapshots() -> dict[str, models.Snapshot]:
    document = json.loads(LANGUAGE_ASSETS.read_text("utf-8"))
    return {
        key: models.Snapshot(key, key, spec["repo"], spec["revision"], spec["files"],
                             0, ["asr" if key == ASR else "translation"], "Windows x64 CPU")
        for key, spec in document.items()
    }


def _present(snapshot: models.Snapshot) -> bool:
    try:
        return len(snapshot._stamp(snapshot.directory())) == len(snapshot.files)
    except (OSError, ValueError):
        return False


def info() -> dict[str, bool]:
    snapshots = _snapshots()
    return {"asr": _present(snapshots[ASR]),
            "translation": all(_present(snapshots[key]) for key in TRANSLATORS.values())}


def download(progress: Progress, cancel: threading.Event) -> dict[str, bool]:
    """Fetch or resume pinned snapshots. Run only on an explicit download action."""
    snapshots = _snapshots()
    meter = models._Progress(sum(x._size() for x in snapshots.values()), progress, cancel)
    state = models._data()
    state.mkdir(parents=True, exist_ok=True)
    with FileLock(str(state / "model.lock"), timeout=0):
        for snapshot in snapshots.values():
            models._check(cancel)
            path = snapshot.directory()
            path.mkdir(parents=True, exist_ok=True)
            snapshot._download(path, meter)
    progress(100)
    return info()


def _verified(snapshot: models.Snapshot) -> Path:
    folder = snapshot.directory()
    if not _present(snapshot):
        raise ValueError(f"Installare {snapshot.name} prima di usare questa funzione")
    meter = models._Progress(snapshot._size(), lambda _: None, threading.Event())
    before = snapshot._stamp(folder)
    for name, (size, expected) in snapshot.files.items():
        with models._local(folder / name).open("rb") as stream:
            if models._copy(stream, size, meter) != expected:
                raise ValueError(f"Verifica SHA-256 fallita per {snapshot.name}/{name}")
    if before != snapshot._stamp(folder):
        raise ValueError("File del modello modificati durante la verifica")
    return folder


def _segments(chunks: list[dict], duration: float) -> list[Segment]:
    segments = []
    previous_end = 0.0
    for chunk in chunks:
        text = chunk["text"].strip()
        if not text:
            continue
        start, end = chunk["timestamp"]
        start = min(duration, max(previous_end, start if start is not None else previous_end))
        end = min(duration, max(start, end if end is not None else duration))
        if end <= start:
            continue
        previous_end = end
        segments.append(Segment(start=round(start, 3), end=round(end, 3), text=text, translation=None))
    if not segments:
        raise ValueError("Whisper non ha trovato parlato con timestamp validi")
    return segments


def _asr(path: Path, folder: Path, requested: Language, device: str, speaker_spans=None) -> tuple[list[Segment], str]:
    import numpy as np
    from transformers import WhisperFeatureExtractor, WhisperForConditionalGeneration, WhisperTokenizerFast
    from transformers.pipelines import AutomaticSpeechRecognitionPipeline

    from .audio import read_audio

    samples, sr = read_audio(path, sr=16000)
    if float(abs(samples).max()) < 1e-4:
        raise ValueError("Non è stato rilevato un segnale audio utile")
    model = WhisperForConditionalGeneration.from_pretrained(folder, local_files_only=True,
                                                             use_safetensors=True).eval().to(device)
    tokenizer = WhisperTokenizerFast.from_pretrained(folder, local_files_only=True)
    extractor = WhisperFeatureExtractor.from_pretrained(folder, local_files_only=True)
    source_language = requested
    if requested == "auto":
        # Skip quiet lead-in for language detection while preserving time zero
        # in the actual transcription below.
        threshold = max(.001, float(np.max(np.abs(samples))) * .02)
        first = int(np.argmax(np.abs(samples) > threshold))
        window = samples[max(0, first - sr // 4):first + 29 * sr]
        features = extractor(window, sampling_rate=sr, return_tensors="pt").input_features
        language_id = int(model.detect_language(features.to(device))[0].item())
        source_language = tokenizer.convert_ids_to_tokens(language_id)[2:-2]
    recognizer = AutomaticSpeechRecognitionPipeline(model=model, tokenizer=tokenizer,
                                                     feature_extractor=extractor, device=device)
    result = recognizer({"raw": samples, "sampling_rate": sr}, return_timestamps="word" if speaker_spans else True,
                        generate_kwargs={"task": "transcribe", "language": source_language})
    if speaker_spans:
        from .diarization import label_words
        return label_words(result.get("chunks", []), speaker_spans, len(samples) / sr), source_language
    return _segments(result.get("chunks", []), len(samples) / sr), source_language


def _translate(segments: list[Segment], folder: Path, device: str, progress: Progress) -> None:
    from transformers import MarianMTModel, MarianTokenizer

    tokenizer = MarianTokenizer.from_pretrained(folder, local_files_only=True)
    # The OPUS-MT publishers provide .bin weights only. Transformers 4.57
    # uses torch.load(weights_only=True); require the pinned file above.
    model = MarianMTModel.from_pretrained(folder, local_files_only=True, use_safetensors=False,
                                          weights_only=True).eval().to(device)
    for i, segment in enumerate(segments, start=1):
        inputs = tokenizer(segment["text"], return_tensors="pt").to(device)
        if inputs.input_ids.shape[-1] > model.config.max_position_embeddings:
            raise ValueError("Segmento troppo lungo per OPUS-MT")
        batch = model.generate(**inputs, max_new_tokens=384)
        segment["translation"] = tokenizer.decode(batch[0], skip_special_tokens=True).strip()
        progress(70 + 29 * i / len(segments))


def _worker(conn, path: Path, requested: Language, translate: bool, speaker_spans=None) -> None:
    try:
        offline()
        import torch

        device = os.getenv("LVS_LANGUAGE_DEVICE", "cpu")
        if device not in {"cpu", "cuda"}:
            raise ValueError("LVS_LANGUAGE_DEVICE deve essere cpu oppure cuda")
        if device == "cuda" and not torch.cuda.is_available():
            raise RuntimeError("CUDA non disponibile per i modelli linguistici")
        torch.set_num_threads(min(8, os.cpu_count() or 1))
        snapshots = _snapshots()
        folder = _verified(snapshots[ASR])
        conn.send(("progress", 12))
        with torch.inference_mode():
            segments, source_language = _asr(path, folder, requested, device, speaker_spans)
            conn.send(("progress", 70))
            target_language = None
            if translate:
                key = TRANSLATORS.get(source_language)
                if key is None:
                    raise ValueError("La traduzione offline supporta registrazioni italiane o inglesi")
                if device == "cuda":
                    torch.cuda.empty_cache()
                target_language = "en" if source_language == "it" else "it"
                _translate(segments, _verified(snapshots[key]), device,
                           lambda percent: conn.send(("progress", percent)))
        conn.send(("done", Transcript(text=" ".join(s["text"] for s in segments), language=source_language,
                                      target_language=target_language, segments=segments, device=device)))
    except Exception as exc:
        conn.send(("error", f"{type(exc).__name__}: {exc}"))
    finally:
        conn.close()


def run(path: Path, language: Language, translate: bool, progress: Progress,
        cancel: threading.Event, speaker_spans=None) -> Transcript:
    """Transcribe local media and optionally translate each time-aligned segment."""
    if language not in {"it", "en", "auto"}:
        raise ValueError("Lingua sorgente non supportata")
    models._check(cancel)
    media = models._local(path)
    if not media.is_file():
        raise ValueError("Il file multimediale locale non esiste")
    ctx = mp.get_context("spawn")
    receiver, sender = ctx.Pipe(duplex=False)
    process = ctx.Process(target=_worker, args=(sender, media, language, translate, speaker_spans), daemon=True)
    try:
        process.start()
        sender.close()
        while True:
            models._check(cancel)
            if not receiver.poll(.1):
                if not process.is_alive():
                    raise RuntimeError(f"Worker linguistico interrotto (codice {process.exitcode})")
                continue
            try:
                event, value = receiver.recv()
            except EOFError as exc:
                raise RuntimeError("Il worker linguistico ha chiuso la connessione") from exc
            if event == "progress":
                progress(value)
            elif event == "error":
                raise RuntimeError(value)
            elif event == "done":
                progress(100)
                return value
    finally:
        receiver.close()
        sender.close()
        if process.pid is not None:
            process.join(.5)
            if process.is_alive():
                process.terminate()
                process.join()
            process.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Whisper e OPUS-MT locali")
    parser.add_argument("action", choices=["info", "download", "transcribe", "translate"])
    parser.add_argument("path", nargs="?", type=Path)
    parser.add_argument("--language", default="auto", choices=["auto", "it", "en"])
    args = parser.parse_args()
    cancel = threading.Event()
    progress = lambda percent: print(f"\r{percent:5.1f}%", end="", flush=True)
    if args.action == "info":
        result = info()
    elif args.action == "download":
        result = download(progress, cancel)
    else:
        if args.path is None:
            parser.error("specificare il percorso del file multimediale")
        result = run(args.path, args.language, args.action == "translate", progress, cancel)
    print("\n" + json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
