"""Use small deterministic file fixtures, never inference substitutes or actual weights."""
import hashlib
import json
import os
import socket
import threading
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from backend import models


@pytest.fixture
def snapshot(tmp_path, monkeypatch):
    root = tmp_path / "Archivi vocali • città"
    root.mkdir()
    monkeypatch.setattr(models, "ROOT", root)
    monkeypatch.setenv("LVS_DATA", str(root / "dati"))
    payloads = {"tiny.bin": bytes(range(251)) * 100, "config.json": b'{"value":100}'}
    monkeypatch.setattr(models, "CHUNK", 512)
    monkeypatch.setattr(models, "FILES", {
        name: (len(data), hashlib.sha256(data).hexdigest()) for name, data in payloads.items()
    })
    source = root / "Origine"
    source.mkdir()
    for name, data in payloads.items():
        (source / name).write_bytes(data)
    return source


def test_catalogue():
    assert models._size() == 4_960_730_311
    assert all(len(digest) == 64 for _, digest in models.FILES.values())
    assert models.LICENSE.read_text(encoding="utf-8").startswith("Apache License")


def test_offline_roundtrip_and_delete(snapshot, monkeypatch):
    def offline(*args, **kwargs):
        raise AssertionError("Unexpected network access")

    monkeypatch.setattr(socket.socket, "connect", offline)
    (models.ROOT / "requirements.lock").write_text("example==1")
    (models.ROOT / "wheelhouse").mkdir()
    (models.ROOT / "wheelhouse" / "test.whl").write_bytes(b"fixture")
    assert not models.info()["installed"]
    info = models.run("import", str(snapshot))
    assert info["downloaded"] == info["size"]
    assert info["installed_at"] and info["installed"]
    folder = models.directory()
    private = folder / "personal.txt"
    private.write_bytes(b"never archive this")
    progress = []
    out = models.run("archive", progress=progress.append)
    assert progress[-1] == 100 and sorted(progress) == progress
    path = Path(out["archive"])
    with zipfile.ZipFile(path, "a") as z:
        assert "personal.txt" not in str(z.namelist())
        manifest = json.loads(z.read("manifest.json"))
        for key in ("snapshot/tiny.bin", "LICENSE.txt", "requirements.lock", "wheelhouse/test.whl"):
            assert manifest["files"][key]["sha256"] == hashlib.sha256(z.read(key)).hexdigest()
        assert "dependencies" in manifest and "target" in manifest
        z.writestr("../innocent.txt", b"do not unpack")
    with pytest.raises(FileExistsError):
        models.run("archive", str(path))
    assert not models.run("delete")["installed"]
    assert private.exists()
    models.run("configure", str(models.ROOT / "Secondo disco"))
    assert not models.info()["installed"]
    models.run("import", str(path))
    assert models.directory().parent.name == "Secondo disco"
    assert models.run("verify")["installed"]
    assert not list(models.ROOT.rglob("innocent.txt"))
    assert not (models.directory() / "wheelhouse").exists()
    with pytest.raises(ValueError):
        models.run("configure", r"\\server\bad")


def test_corrupt_import_preserves_last_good_install(snapshot, tmp_path):
    models.run("import", str(snapshot))
    (snapshot / "config.json").write_bytes(b'{"value":200}')
    with pytest.raises(ValueError, match="SHA-256"):
        models.run("import", str(snapshot))
    assert models.run("verify")["installed"]
    cfg = models.directory() / "config.json"
    previous_mtime = cfg.stat().st_mtime_ns
    cfg.write_bytes(b'{"value":300}')
    # Even corruption with the original metadata invalidates a verified install.
    os.utime(cfg, ns=(previous_mtime, previous_mtime))
    with pytest.raises(ValueError, match="SHA-256"):
        models.run("verify")
    assert not models.info()["installed"]
    target = tmp_path / "bad.zip"
    with pytest.raises(ValueError, match="SHA-256"):
        models.run("archive", str(target))
    assert not target.exists()
    (models.directory() / "audiovae.safetensors").write_bytes(b"untrusted")
    with pytest.raises(ValueError, match="alternativo"):
        models.run("verify")
    assert not models.info()["installed"]


def test_cancel_import_and_reject_unmanaged_delete(snapshot):
    cancel = threading.Event()
    with pytest.raises(InterruptedError):
        models.run("import", str(snapshot), lambda p: cancel.set(), cancel)
    assert not models.info()["installed"]
    unknown = models.directory() / "tiny.bin"
    unknown.write_bytes(b"existing")
    with pytest.raises(ValueError, match="non gestito"):
        models.run("delete")
    with pytest.raises(ValueError, match="non gestiti"):
        models.run("import", str(snapshot))
    with pytest.raises(ValueError, match="estraneo"):
        models.run("download")
    assert unknown.exists()


def test_delete_protects_replaced_files_and_foreign_parts(snapshot):
    models.run("import", str(snapshot))
    folder = models.directory()
    extra = folder / "tiny.bin.part"
    extra.write_bytes(b"not managed")
    (folder / "config.json").write_bytes(b"counterfeit")
    with pytest.raises(ValueError, match="modificato"):
        models.run("delete")
    assert (folder / "tiny.bin").exists()
    (folder / "config.json").write_bytes((snapshot / "config.json").read_bytes())
    models.run("delete")
    assert extra.read_bytes() == b"not managed"
    with pytest.raises(ValueError, match="parziale non gestito"):
        models.run("download")
    assert extra.read_bytes() == b"not managed"


def test_untrusted_zip_manifest_cannot_replace_pinned_hash(snapshot):
    bogus = snapshot.parent / "untrusted.zip"
    with zipfile.ZipFile(bogus, "w") as archive:
        manifest = {"revision": models.REVISION, "id": models.ID, "files": {}}
        for name in models.FILES:
            data = (snapshot / name).read_bytes()[::-1]
            key = "snapshot/" + name
            manifest["files"][key] = {"size": len(data), "sha256": hashlib.sha256(data).hexdigest()}
            archive.writestr(key, data)
        archive.writestr("manifest.json", json.dumps(manifest))
    with pytest.raises(ValueError, match="SHA-256"):
        models.run("import", str(bogus))
    assert not models.info()["installed"]
    assert not list(models.directory().iterdir())


@pytest.mark.parametrize("ranges", [True, False])
def test_http_cancel_and_resume(snapshot, monkeypatch, ranges):
    requests = []

    class LocalSource(BaseHTTPRequestHandler):
        def do_GET(self):
            name = self.path.split("/")[-1]
            assert self.path == f"/resolve/{models.REVISION}/{name}"
            data = (snapshot / name).read_bytes()
            header = self.headers.get("Range")
            requests.append((name, header))
            if header and ranges:
                start = int(header[6:-1])
                self.send_response(206)
                self.send_header("Content-Range", f"bytes {start}-{len(data) - 1}/{len(data)}")
                data = data[start:]
            else:
                self.send_response(200)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    with ThreadingHTTPServer(("127.0.0.1", 0), LocalSource) as server:
        monkeypatch.setattr(models, "REPO", f"http://127.0.0.1:{server.server_port}")
        worker = threading.Thread(target=server.serve_forever)
        worker.start()
        try:
            cancel = threading.Event()
            with pytest.raises(InterruptedError):
                models.run("download", None, lambda p: cancel.set() if p >= 20 else None, cancel)
            info = models.info()
            assert not info["installed"] and 0 < info["downloaded"] < info["size"]
            assert models.run("download")["installed"]
            assert requests[1] == ("tiny.bin", f"bytes={info['downloaded']}-")
            assert models.run("verify")["installed"]
        finally:
            server.shutdown()
            worker.join()
