"""Kokoro's stdin/stdout protocol runs inside its isolated Python environment."""
from __future__ import annotations

import json
import os
import sys
import time
import traceback
from pathlib import Path


def block_network(event, _args):
    if event in {"socket.connect", "socket.getaddrinfo", "socket.gethostbyname",
                 "socket.gethostbyaddr", "socket.sendto"}:
        raise PermissionError("Kokoro offline: tentativo di rete bloccato")


def send(event, **payload):
    print(json.dumps({"event": event, **payload}, ensure_ascii=True), flush=True)


def main(folder):
    sys.addaudithook(block_network)
    os.environ["DO_NOT_TRACK"] = "1"
    # Prevent an inherited option from replacing the local eSpeak library.
    os.environ.pop("PHONEMIZER_ESPEAK_LIBRARY", None)
    import numpy as np
    import onnxruntime as rt
    import psutil
    from kokoro_onnx import Kokoro

    if sys.platform == "win32":
        # Pass a relative path to the native library to support Unicode checkout paths.
        from phonemizer.backend.espeak.api import EspeakAPI
        data_arg = EspeakAPI._data_path_argument
        EspeakAPI._data_path_argument = staticmethod(
            lambda *args: os.path.relpath(data_arg(*args).decode("utf-8")).encode("utf-8")
        )

    rt.disable_telemetry_events()
    options = rt.SessionOptions()
    options.intra_op_num_threads = min(8, psutil.cpu_count(logical=False) or 4)
    session = rt.InferenceSession(str(folder / "kokoro-v1.0.onnx"), sess_options=options,
                                  providers=["CPUExecutionProvider"])
    net = Kokoro.from_session(session, str(folder / "voices-v1.0.bin"))
    process = psutil.Process()
    send("ready")
    for line in sys.stdin:
        req = json.loads(line)
        start = time.perf_counter()
        language = {"it": "it", "en": "en-us"}[req["language"]]
        directory = Path(req["directory"])
        for index, text in enumerate(req["segments"]):
            wave, rate = net.create(text, voice=req["voice"], lang=language)
            if not np.isfinite(wave).all() or np.ptp(wave) < 1e-4:
                raise ValueError(f"Audio non valido nel segmento {index + 1}")
            np.save(directory / f"{index}.npy", wave.astype(np.float32, copy=False), allow_pickle=False)
            send("progress", completed=index + 1)
        memory = process.memory_info()
        send("done", sample_rate=rate, inference_seconds=time.perf_counter() - start,
             peak_ram=getattr(memory, "peak_wset", memory.rss) / 2**20)


if __name__ == "__main__":
    try:
        main(Path(sys.argv[1]))
    except Exception as exc:
        traceback.print_exc(file=sys.stderr)
        send("error", detail=f"{type(exc).__name__}: {exc}")
        raise SystemExit(1) from exc
