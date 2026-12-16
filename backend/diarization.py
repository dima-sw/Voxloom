"""Offline speaker segmentation and clustering with sherpa-onnx."""
from pathlib import Path
import shutil
import tarfile
import tempfile
import time

from . import models, worker


def analyze(path, speakers, progress, cancel):
    snapshot = models.snapshot("diarization")
    if not snapshot.info()["installed"]:
        raise ValueError("Installare i modelli di diarizzazione in Modelli AI")
    snapshot.run("verify", progress=lambda value: progress(value * .10), cancel=cancel)
    return worker.run(_analyze, (path, snapshot.directory(), speakers), progress, cancel)


def _analyze(path, folder, speakers, progress):
    import sherpa_onnx

    from .audio import read_audio

    started = time.perf_counter()
    samples, sr = read_audio(path, sr=16000)
    if len(samples) < sr or float(abs(samples).max()) < 1e-4:
        raise ValueError("Servono almeno 1 secondo di audio con parlato")
    with tempfile.TemporaryDirectory(prefix="lvs-diarization-") as tmp:
        model = Path(tmp) / "segmentation.onnx"
        with tarfile.open(folder / "segmentation.tar.bz2", "r:bz2") as archive:
            with archive.extractfile("sherpa-onnx-pyannote-segmentation-3-0/model.onnx") as source, model.open("xb") as target:
                shutil.copyfileobj(source, target)
        config = sherpa_onnx.OfflineSpeakerDiarizationConfig(
            segmentation=sherpa_onnx.OfflineSpeakerSegmentationModelConfig(
                pyannote=sherpa_onnx.OfflineSpeakerSegmentationPyannoteModelConfig(model=str(model)), num_threads=4,
            ),
            embedding=sherpa_onnx.SpeakerEmbeddingExtractorConfig(
                model=str(folder / "embedding.onnx"), num_threads=4,
            ),
            clustering=sherpa_onnx.FastClusteringConfig(num_clusters=speakers or -1, threshold=.72),
            min_duration_on=.25, min_duration_off=.4,
        )
        if not config.validate():
            raise ValueError("Configurazione sherpa-onnx non valida")
        engine = sherpa_onnx.OfflineSpeakerDiarization(config)

        def callback(done, total):
            progress(20 + 79 * done / max(1, total))
            return 0

        turns = engine.process(samples, callback=callback).sort_by_start_time()
        duration = len(samples) / sr
        labels = {}
        segments = []
        for turn in turns:
            start, end = max(0, turn.start), min(duration, turn.end)
            if end > start:
                speaker = labels.setdefault(turn.speaker, len(labels) + 1)
                segments.append({"start": round(start, 3), "end": round(end, 3), "speaker": speaker})
    return {"segments": segments, "speaker_count": len(labels), "duration": duration,
            "seconds": time.perf_counter() - started}


def label_words(chunks, turns, duration):
    """Group words into translation units while retaining speaker changes."""
    from .language import _segments

    spans = _segments(chunks, duration)
    groups = []
    for span in spans:
        speaker, overlap = None, 0
        for turn in turns:
            shared = min(span["end"], turn["end"]) - max(span["start"], turn["start"])
            if shared > overlap:
                speaker, overlap = turn["speaker"], shared
        span["speaker"] = speaker
        if groups:
            last = groups[-1]
            if (last["speaker"] == speaker and span["start"] - last["end"] < .75
                    and len(last["text"]) < 180 and not last["text"].endswith((".", "!", "?"))):
                last["text"] += " " + span["text"]
                last["end"] = span["end"]
                continue
        groups.append(span)
    return groups
