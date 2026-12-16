"""Offline matched-seed VoxCPM2 test for initial punctuation."""
import argparse
from html import escape
import json
from itertools import product
from pathlib import Path
from statistics import median
from threading import Event

import numpy as np

from backend import audio, language, metrics
from backend.engine import Engine, offline


SCRIPTS = {
    "it_magnifico": "Che spettacolo magnifico!",
    "it_gn": "Gli gnocchi di Bologna sono un sogno.",
    "en_name": "I thought you left this morning.",
    "en_rhythm": "The last train leaves at seven.",
}
VARIANTS = {"base": "", "dots": "... ", "ellipsis": "… ", "comma": ", ", "dash": "— "}
SEEDS = (5070, 5071, 5072)
CONTEXT = "Non riesco a credere ai miei occhi. "


def render(folder, refs):
    engine = Engine()
    rows = []
    combinations = list(product(SCRIPTS, ("auto", "reference"), SEEDS, VARIANTS))
    combinations += [("it_magnifico", voice, seed, "context") for voice, seed in product(("auto", "reference"), SEEDS)]
    try:
        for index, (case, voice, seed, variant) in enumerate(combinations, 1):
            script = SCRIPTS[case]
            spoken = (CONTEXT if variant == "context" else VARIANTS[variant]) + script
            locale = case[:2]
            key = f"{case}-{voice}-{seed}-{variant}"
            wave = folder / (key + ".wav")
            stats = engine.render(dict(text=spoken, style="", seed=seed, steps=10, cfg=2,
                                      output=str(wave), reference=refs[locale] if voice == "reference" else None,
                                      trace_text=True), lambda _: None, Event())
            rows.append(dict(file=wave.name, case=case, language=locale, variant=variant,
                             voice=voice, seed=seed, expected=CONTEXT + script if variant == "context" else script,
                             target=stats["text_trace"][0]["target"], duration=stats["duration"],
                             seconds=stats["seconds"]))
            print(f"{index}/{len(combinations)} {key}", flush=True)
            (folder / "renders.json").write_text(json.dumps(rows, indent=2, ensure_ascii=False), "utf-8")
    finally:
        engine.unload()


def onset_and_pauses(samples, rate):
    frame = rate // 100
    blocks = samples[:len(samples) // frame * frame].reshape(-1, frame)
    rms = np.sqrt(np.mean(blocks ** 2, axis=1))
    above = np.flatnonzero(rms >= max(.0018, np.percentile(rms, 90) * .06))
    if not len(above):
        return None, None
    gaps = np.diff(above)
    return int(above[0]) * .01, sum(float(gap - 1) * .01 for gap in gaps if gap >= 13)


def run_analysis(folder):
    offline()
    import torch
    from transformers import pipeline

    torch.set_num_threads(8)
    snapshot = language._snapshots()["whisper-base"]
    path = str(language._verified(snapshot))
    recognizer = pipeline("automatic-speech-recognition", model=path, device="cpu",
                          model_kwargs={"local_files_only": True, "use_safetensors": True})
    rows = json.loads((folder / "renders.json").read_text("utf-8"))
    for i, row in enumerate(rows, 1):
        samples, rate = audio.read_audio(folder / row["file"], 16000)
        start, pauses = onset_and_pauses(samples, rate)
        transcript = recognizer({"raw": samples, "sampling_rate": rate},
                                generate_kwargs={"language": row["language"], "task": "transcribe"})["text"].strip()
        row.update(onset_s=start, internal_pauses_s=pauses, transcript=transcript,
                   **{key: value for key, value in metrics.compare(row["expected"], transcript).items()
                      if key in {"wer", "cer", "word_errors", "reference_words"}})
        if i % 12 == 0:
            print(f"{i}/{len(rows)} trascrizioni", flush=True)
    (folder / "measurements.json").write_text(json.dumps(rows, indent=2, ensure_ascii=False), "utf-8")
    baselines = {(r["case"], r["voice"], r["seed"]): r for r in rows if r["variant"] == "base"}
    summary = {}
    for locale, variant in product(("it", "en"), VARIANTS):
        selected = [r for r in rows if r["variant"] == variant and r["language"] == locale]
        baseline = [baselines[(r["case"], r["voice"], r["seed"])] for r in selected]
        summary[locale + "_" + variant] = {
            "n": len(selected), "exact": sum(r["wer"] == 0 for r in selected),
            "words_recognized_magnifico": sum("magnifico" in r["transcript"].lower() for r in selected),
            "word_errors": sum(r["word_errors"] for r in selected),
            "duration_delta_median": median(r["duration"] - b["duration"] for r, b in zip(selected, baseline)),
            "duration_delta_max_abs": max(abs(r["duration"] - b["duration"]) for r, b in zip(selected, baseline)),
            "onset_median": median(r["onset_s"] for r in selected if r["onset_s"] is not None),
            "pauses_median": median(r["internal_pauses_s"] for r in selected if r["internal_pauses_s"] is not None),
            "improved": sum(r["wer"] < b["wer"] for r, b in zip(selected, baseline)),
            "worsened": sum(r["wer"] > b["wer"] for r, b in zip(selected, baseline)),
        }
    (folder / "summary.json").write_text(json.dumps(summary, indent=2), "utf-8")
    write_player(folder, rows)
    print(json.dumps(summary, indent=2))


def write_player(folder, rows):
    """Keep the original WAVs available beside their matched alternatives."""
    parts = ['''<!doctype html>
<html lang="it"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Prova di stabilizzazione VoxCPM2</title>
<style>
:root{color-scheme:dark;font:16px/1.5 system-ui;background:#141518;color:#eee}
body{margin:2rem auto;max-width:70rem;padding:0 1rem}
h1,h2,h3{line-height:1.2}p,small{color:#babec8}
details,section{margin:1rem 0;padding:1rem;background:#202226;border:1px solid #383b43;border-radius:.75rem}
summary{cursor:pointer}audio{width:100%;margin-top:.4rem}small{display:block}
.variants{display:grid;grid-template-columns:repeat(auto-fit,minmax(15rem,1fr));gap:1rem}
article{padding:.75rem;background:#17181b;border-radius:.5rem}article b{color:#ffa382}
</style>
<h1>Prova di stabilizzazione VoxCPM2</h1>
<p>Ogni gruppo mantiene frase, voce, seed e parametri. La trascrizione di Whisper serve per confrontare le parole riconosciute. La pronuncia del singolo fonema va valutata all'ascolto.</p>
''']
    existing = folder / "user-example"
    if all((existing / (tag + ".wav")).is_file() for tag in ("base", "dots", "context")):
        parts.append('<section><h2>Esempi originali dell’utente</h2><div class="variants">')
        for tag, label in (("base", "Originale"), ("dots", "Tre punti"), ("context", "Frase di contesto")):
            parts.append(f'<article><b>{label}</b><audio controls preload="none" src="user-example/{tag}.wav"></audio></article>')
        parts.append("</div></section>")
    replay = existing / "replay.json"
    if replay.is_file():
        variants = json.loads(replay.read_text("utf-8"))
        captions = {"plain": "Originale", "dots": "Tre punti", "ellipsis": "Ellissi Unicode",
                    "comma": "Virgola", "dash": "Trattino lungo", "period": "Punto",
                    "colon": "Due punti", "exclamation": "Punto esclamativo",
                    "ellipsis_tight": "Ellissi senza spazio"}
        for seed in sorted({row["seed"] for row in variants}):
            parts.append(f'<details><summary>Replica con lo stile originale · seed {seed}</summary><div class="variants">')
            for row in variants:
                if row["seed"] != seed:
                    continue
                label, name = captions[row["variant"]], escape(row["file"], quote=True)
                parts.append(f'<article><b>{label}</b><small>{row["duration"]:.2f} s</small>'
                             f'<audio controls preload="none" src="user-example/{name}"></audio></article>')
            parts.append("</div></details>")
    titles = dict(base="Originale", dots="Tre punti", ellipsis="Ellissi Unicode", comma="Virgola",
                  dash="Trattino lungo", context="Frase di contesto")
    for (case, voice, seed) in product(SCRIPTS, ("auto", "reference"), SEEDS):
        matching = [r for r in rows if (r["case"], r["voice"], r["seed"]) == (case, voice, seed)]
        profile = "Voce automatica" if voice == "auto" else "Voce da riferimento"
        parts.append(f'<details><summary>{escape(SCRIPTS[case])} · {profile} · seed {seed}</summary><div class="variants">')
        for row in matching:
            name, transcript = escape(row["file"], quote=True), escape(row["transcript"])
            parts.append(f'<article><b>{titles[row["variant"]]}</b><small>{row["duration"]:.2f} s</small>'
                         f'<audio controls preload="none" src="{name}"></audio><small>{transcript}</small></article>')
        parts.append("</div></details>")
    parts.append("""<script>
document.addEventListener('play', event => {
  for (const player of document.querySelectorAll('audio')) if (player !== event.target) player.pause();
}, true);
</script></html>""")
    (folder / "confronto.html").write_text("\n".join(parts), "utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--italian-reference", type=Path)
    parser.add_argument("--english-reference", type=Path)
    parser.add_argument("--analyse", action="store_true")
    args = parser.parse_args()
    if args.analyse:
        run_analysis(args.folder)
    else:
        if not (args.italian_reference and args.english_reference):
            parser.error("Entrambi i riferimenti devono essere disponibili")
        args.folder.mkdir(parents=True, exist_ok=True)
        render(args.folder, {"it": str(args.italian_reference.resolve()), "en": str(args.english_reference.resolve())})


if __name__ == "__main__":
    main()
