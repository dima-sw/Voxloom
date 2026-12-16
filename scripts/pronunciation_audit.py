"""Compare VoxCPM2 paths offline using an authorized Italian reference.

Optional normalizer dependencies can live in a scratch directory supplied
through --normalizer-path. Existing application dependencies stay untouched.
"""
import argparse
import json
from pathlib import Path
import sys
import threading

from backend import audio, models
from backend.engine import Engine, offline


BASE = "È un panorama magnifico."
STYLE = "An Italian native speaker with clear, measured narration"
SEED = 5070


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--transcript")
    parser.add_argument("--ipa", default="maɲˈifiko")
    parser.add_argument("--normalizer-path", type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    reference = str(args.reference.resolve())
    report = {}
    folder = models.directory()
    cancel = threading.Event()

    from transformers import LlamaTokenizerFast
    from voxcpm.model.utils import mask_multichar_chinese_tokens

    tokenizer = LlamaTokenizerFast.from_pretrained(folder, local_files_only=True)
    encode = mask_multichar_chinese_tokens(tokenizer)

    def inputs(text):
        ids = encode(text)
        return dict(text=text, ids=ids, tokens=tokenizer.convert_ids_to_tokens(ids))

    report["lexemes"] = [inputs(item) for item in ("magnifico", " magnifico", "gnocchi", "sogno",
                                                 "magnìfico", "maɲˈɲifiko", args.ipa)]
    app = Engine()

    def application(name, text=BASE, style="", ref=None, transcript=None):
        args_for_app = dict(text=text, style=style, seed=SEED, steps=10, cfg=2,
                            output=str(args.output / (name + ".wav")), reference=ref, transcript=transcript,
                            trace_text=True)
        result = app.render(args_for_app, lambda _: None, cancel)
        trace = result.pop("text_trace")
        for segment in trace:
            segment["target_tokens"] = tokenizer.convert_ids_to_tokens(segment["target_ids"])
            segment["conditioning_tokens"] = tokenizer.convert_ids_to_tokens(segment["conditioning_ids"])
        report[name] = dict(input=inputs(trace[0]["target"]), worker_trace=trace, result=result)

    try:
        application("app_plain")
        application("app_style", style=STYLE)
        application("app_native", ref=reference)
        if args.transcript:
            application("app_native_continuation", ref=reference, transcript=args.transcript.rstrip() + " ")
    finally:
        app.unload()
    print("Application completed", flush=True)

    if args.normalizer_path:
        items = [str(args.normalizer_path.resolve())]
        sys.path[1:1] = items
    offline()
    import soundfile as sf
    import torch
    from voxcpm import VoxCPM

    torch.set_num_threads(8)
    sdk = VoxCPM.from_pretrained(str(folder), load_denoiser=False, optimize=False,
                                local_files_only=True, device="cuda")
    original = sdk.tts_model._generate_with_prompt_cache

    def official(name, text=BASE, normalize=False, ref=None, seed=SEED):
        def traced(**kwargs):
            trace = inputs(kwargs["target_text"])
            report[name]["input"] = trace
            return original(**kwargs)

        sdk.tts_model._generate_with_prompt_cache = traced
        report[name] = dict(request=text, normalize=normalize, seed=seed)
        torch.manual_seed(seed)
        try:
            samples = sdk.generate(text=text, reference_wav_path=ref, normalize=normalize,
                                   inference_timesteps=10, cfg_value=2, retry_badcase=True)
            sf.write(args.output / (name + ".wav"), samples, sdk.tts_model.sample_rate, subtype="PCM_24")
        except Exception as exc:
            report[name]["error"] = str(exc)
        finally:
            (args.output / "report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), "utf-8")

    official("official_plain")
    official("official_normalized", normalize=True)
    official("official_it_number", text="Ho 3 libri. È un panorama magnifico.", normalize=True)
    official("official_native", ref=reference)
    official("official_ipa", BASE.replace("magnifico", args.ipa))
    official("official_ipa_geminate", BASE.replace("magnifico", "maɲˈɲifiko"))
    official("official_style", f"({STYLE}){BASE}")
    official("official_ipa_plain", BASE.replace("magnifico", "maɲɲifiko"))
    for name, word in (("accent", "magnìfico"), ("hyphen", "ma-gnìfico"), ("digraph", "ma gni fico")):
        official(f"official_{name}", BASE.replace("magnifico", word))
    for seed in (5071, 5072):
        official(f"official_plain_{seed}", seed=seed)
        official(f"official_accent_{seed}", BASE.replace("magnifico", "magnìfico"), seed=seed)
    print(args.output / "report.json")


if __name__ == "__main__":
    main()
