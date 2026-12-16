"""Run one localhost process with graceful, authenticated shutdown."""
import json
import os
import secrets
from pathlib import Path

import uvicorn
from fastapi import Request
from fastapi.responses import JSONResponse
from filelock import FileLock

from .main import app, trusted


def main():
    runtime = Path(__file__).resolve().parents[1] / ".runtime"
    runtime.mkdir(exist_ok=True)
    state = runtime / "studio.pid"
    token = secrets.token_urlsafe(32)
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=8765, proxy_headers=False,
                                          timeout_graceful_shutdown=5))

    @app.middleware("http")
    async def stop(request: Request, call_next):
        if request.url.path != "/api/internal/stop":
            return await call_next(request)
        authorized = secrets.compare_digest(request.headers.get("x-studio-stop", ""), token)
        if not (trusted(request.headers) and authorized and request.method == "POST"):
            return JSONResponse({"detail": "Operazione riservata al launcher"}, 403)
        server.should_exit = True
        return JSONResponse({"stopping": True})

    with FileLock(str(runtime / "studio.lock"), timeout=0):
        state.write_text(json.dumps({"pid": os.getpid(), "token": token}), encoding="ascii")
        try:
            server.run()
        finally:
            state.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
