"""Run a cancellable offline audio worker without importing ML runtimes in FastAPI."""
import multiprocessing as mp

from .engine import offline


def _entry(sender, handler, args):
    try:
        offline()
        result = handler(*args, progress=lambda value: sender.send(("progress", value)))
        sender.send(("done", result))
    except Exception as exc:
        sender.send(("error", f"{type(exc).__name__}: {exc}"))
    finally:
        sender.close()


def run(handler, args, progress, cancel):
    if cancel.is_set():
        raise InterruptedError()
    ctx = mp.get_context("spawn")
    receiver, sender = ctx.Pipe(duplex=False)
    process = ctx.Process(target=_entry, args=(sender, handler, args), daemon=True)
    try:
        process.start()
        sender.close()
        while not cancel.is_set():
            if receiver.poll(.1):
                try:
                    event, value = receiver.recv()
                except EOFError:
                    break
                if event == "progress":
                    progress(value)
                elif event == "done":
                    if cancel.is_set():
                        raise InterruptedError()
                    return value
                elif event == "error":
                    raise RuntimeError(value)
            elif not process.is_alive():
                break
        if cancel.is_set():
            raise InterruptedError()
        raise RuntimeError(f"Elaborazione audio interrotta (codice {process.exitcode})")
    finally:
        receiver.close()
        sender.close()
        if process.pid is not None:
            process.join(.5)
            if process.is_alive():
                process.terminate()
                process.join()
            process.close()
