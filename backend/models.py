"""Pinned snapshot manager. Only the explicit download action uses HTTP."""
from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
import os
import platform
import shutil
import stat
import tempfile
import threading
import zipfile
from contextlib import nullcontext
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from filelock import FileLock


ROOT = Path(__file__).resolve().parents[1]
ID = "voxcpm2"
REPO = "https://huggingface.co/openbmb/VoxCPM2"
REVISION = "7936080b41163874f38610f46f438e2c0757f9fd"
LICENSE = Path(__file__).with_name("LICENSE-VoxCPM.txt")
CHUNK = 2 ** 20
# Exact byte lengths and SHA-256, never supplied by an imported manifest.
FILES = {
    "README.md": (7903, "feb850b390aa5051b81cbdc73b048361273552f003dd386b4da9c39ec9b6f055"),
    "config.json": (4336, "405f0dcd92f7feba6011ed4eac5c8d4f74cba9712f07fd5cfa3063bbdd95402c"),
    "special_tokens_map.json": (1632, "068594063e37662c02b21acf42ebb334ef6a74fb810e68a2368f88f08351de76"),
    "tokenization_voxcpm2.py": (2895, "84489ea32b6ee0cae22ed5480cacb6df85c46624c3119be9a2021c3649a12729"),
    "tokenizer.json": (3676772, "f8984687e4a92a3503d521396d454b7d68e9fdaab2a0288eb3536c7c1aa4bc20"),
    "tokenizer_config.json": (5059, "e78a3ebb48a0b9437efd1823b6b726c823da89e49dd8bcc90c02419d9baa772b"),
    "audiovae.pth": (376951122, "94b5d51e107e0507d4acc976cfdadb64edd6fd06d1f751dadbf2fd1594274bf1"),
    "model.safetensors": (4580080592, "f7f964cfa9da23653baec6e6f7750719977ad944ed9f95fe52fe3a620506891d"),
}
RESTORE = """LocalVoice Studio • VoxCPM2
Conservare il sorgente di LocalVoice Studio e un ambiente Python compatibile.
Con l'app installata usare Importa modello e selezionare questo ZIP oppure
eseguire dalla radice di LocalVoice Studio, nell'ambiente Python del programma,
python -m backend.models import "percorso archivio.zip"
python -m backend.models verify

Il ripristino verifica tutti i file del modello rispetto al catalogo incluso
nell'app. Non esegue il codice nello ZIP e non installa pacchetti.
manifest.json riporta versioni, hardware e hash. requirements.lock e wheelhouse/
sono inclusi solo se disponibili alla creazione e potrebbero essere incompleti.
Per ricostruire l'ambiente offline conservare anche Python, driver e pacchetti
compatibili. Verificare provenienza e hash indipendentemente prima di usare
qualsiasi pacchetto. Non distribuire l'archivio senza controllare le licenze.
"""


def _data() -> Path:
    return Path(os.environ.get("LVS_DATA", ROOT / "data")).absolute()


def _local(path: str | Path) -> Path:
    if not str(path).strip() or str(path).replace("\\", "/").startswith("//"):
        raise ValueError("Selezionare un percorso locale")
    p = Path(os.path.abspath(path))
    for parent in (*reversed(p.parents), p):
        try:
            s = parent.lstat()
        except FileNotFoundError:
            break
        if stat.S_ISLNK(s.st_mode) or getattr(s, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError(f"Collegamento non ammesso nel percorso {parent}")
        if stat.S_ISREG(s.st_mode) and s.st_nlink > 1:
            raise ValueError(f"File con più collegamenti {parent.name}")
    return p


def _record(folder: Path) -> Path:
    key = hashlib.sha256(os.path.normcase(str(folder)).encode()).hexdigest()
    # Keep state paths within MAX_PATH on non-long-path-aware Windows hosts.
    return _data() / "snapshots" / f"{key[:20]}.json"


def _write(path: Path, value: dict):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False, mode="w", encoding="utf-8") as f:
        json.dump(value, f, ensure_ascii=False, indent=2)
    os.replace(f.name, path)


def _check_alternatives(folder: Path):
    # The upstream loader prefers this unpinned file over audiovae.pth.
    for name in ("audiovae.safetensors", "pytorch_model.bin", "tokenizer.model", "added_tokens.json"):
        if (folder / name).exists():
            raise ValueError(f"File alternativo non verificato nella cartella del modello: {name}")


def _check(cancel):
    if cancel.is_set():
        raise InterruptedError("Operazione interrotta")


class _Progress:
    def __init__(self, total, callback, cancel):
        self.total = total
        self.callback = callback
        self.cancel = cancel
        self.done = 0
        self.last = -1

    def add(self, n):
        _check(self.cancel)
        self.done += n
        value = round(min(99.9, 100 * self.done / self.total), 1)
        if value > self.last:
            self.callback(value)
            self.last = value
        _check(self.cancel)


def _copy(source, n, meter, out=None):
    digest = hashlib.sha256()
    while block := source.read(CHUNK):
        n -= len(block)
        if n < 0:
            raise ValueError("Dimensione file superiore a quella prevista")
        digest.update(block)
        if out is not None:
            out.write(block)
        meter.add(len(block))
    if n:
        raise ValueError("File incompleto")
    return digest.hexdigest()


def _space(folder, needed):
    if shutil.disk_usage(folder).free < needed:
        raise OSError(f"Spazio insufficiente, richiesti circa {needed / 1e9:.2f} GB su {folder}")


class Snapshot:
    def __init__(self, key, name, repo, revision, files, vram, capabilities, target, route="resolve",
                 license_name="Apache-2.0", license_path=LICENSE, remote_dir="", urls=None, notice=None):
        self.id, self.name, self.repo, self.revision = key, name, repo, revision
        self.files, self.vram = files, vram
        self.capabilities, self.target, self.route = capabilities, target, route
        self.license_name, self.license_path, self.remote_dir = license_name, license_path, remote_dir
        self.urls, self.notice = urls or {}, notice

    def directory(self) -> Path:
        settings = _data() / "model-directory.json"
        if settings.is_file():
            base = json.loads(settings.read_text("utf-8"))["root"]
        else:
            base = _data() / "models" if os.environ.get("LVS_DATA") else ROOT / "models"
        return _local(Path(base) / self.id)


    def _stamp(self, folder: Path) -> dict:
        result = {}
        for name, (size, _) in self.files.items():
            f = _local(folder / name)
            if f.is_file() and (s := f.stat()).st_size == size:
                result[name] = [s.st_size, s.st_mtime_ns, s.st_ino]
        return result


    def _partials(self, folder):
        result = {}
        for name in self.files:
            f = _local(folder / (name + ".part"))
            if f.is_file():
                s = f.stat()
                result[name] = [s.st_size, s.st_mtime_ns, s.st_ino]
        return result


    def _size(self):
        return sum(size for size, _ in self.files.values())


    def info(self) -> dict:
        folder = self.directory()
        try:
            record = json.loads(_record(folder).read_text("utf-8"))
        except (FileNotFoundError, ValueError):
            record = {}
        downloaded = 0
        for name, (size, _) in self.files.items():
            lengths = [0]
            for suffix in ("", ".part"):
                path = folder / (name + suffix)
                try:
                    lengths.append(_local(path).stat().st_size)
                except FileNotFoundError:
                    pass
            downloaded += min(size, max(lengths))
        installed = False
        try:
            _check_alternatives(folder)
            stamps = self._stamp(folder)
            installed = (len(stamps) == len(self.files) and record.get("revision") == self.revision
                         and record.get("files") == stamps)
        except (ValueError, FileNotFoundError):
            pass
        return dict(id=self.id, name=self.name, installed=installed, size=self._size(), downloaded=downloaded,
                    vram=self.vram, license=self.license_name, languages=["it", "en"],
                    capabilities=self.capabilities,
                    repo=self.repo, revision=self.revision, installed_at=record.get("installed_at") if installed else None,
                    path=str(folder))


    def _verify(self, folder, meter):
        _check_alternatives(folder)
        before = self._stamp(folder)
        for name, (n, expected) in self.files.items():
            with _local(folder / name).open("rb") as f:
                if _copy(f, n, meter) != expected:
                    raise ValueError(f"Verifica SHA-256 fallita per {name}")
        if before != self._stamp(folder):
            raise ValueError("File modificati durante la verifica")


    def _remove(self, folder, record, meter):
        if not record.is_file():
            raise ValueError("Modello non gestito. Verificare prima di rimuovere.")
        owned = json.loads(record.read_text("utf-8"))
        if owned.get("revision") != self.revision:
            raise ValueError("Revisione non gestita")
        # Validate the entire candidate set before removing the first file.
        candidates = []
        for name, (size, expected) in self.files.items():
            dest = _local(folder / name)
            if dest.exists():
                with dest.open("rb") as f:
                    if dest.stat().st_size != size or _copy(f, size, meter) != expected:
                        raise ValueError(f"Rimozione interrotta, file modificato: {name}")
                candidates.append(dest)
        for name, stamp in self._partials(folder).items():
            if owned.get("parts", {}).get(name) == stamp:
                candidates.append(folder / (name + ".part"))
        _check(meter.cancel)
        for f in candidates:
            f.unlink()
        record.unlink()


    def _download(self, folder, meter):
        import requests

        with requests.Session() as session:
            # Never send machine credentials from netrc or Hugging Face caches.
            session.trust_env = False
            for name, (n, expected) in self.files.items():
                meter.add(0)
                dest, part = _local(folder / name), _local(folder / (name + ".part"))
                if dest.is_file() and dest.stat().st_size == n:
                    with dest.open("rb") as f:
                        old = meter.done
                        if _copy(f, n, meter) == expected:
                            continue
                        meter.done = old
                start = part.stat().st_size if part.is_file() else 0
                if start > n:
                    raise ValueError(f"Download parziale troppo grande per {name}")
                _space(folder, n - start)
                digest = hashlib.sha256()
                if start:
                    with part.open("rb") as f:
                        while block := f.read(CHUNK):
                            _check(meter.cancel)
                            digest.update(block)
                if start < n:
                    headers = {"Accept-Encoding": "identity"}
                    if start:
                        headers["Range"] = f"bytes={start}-"
                    url = self.urls.get(name, f"{self.repo}/{self.route}/{self.revision}/{self.remote_dir}{name}")
                    with session.get(url, headers=headers, stream=True, timeout=(10, 30)) as response:
                        response.raise_for_status()
                        if response.status_code == 206:
                            if response.headers.get("Content-Range") != f"bytes {start}-{n - 1}/{n}":
                                raise ValueError(f"Intervallo di ripresa errato per {name}")
                        elif response.status_code == 200:
                            start = 0
                            digest = hashlib.sha256()
                        else:
                            raise ValueError(f"Risposta HTTP inattesa per {name}")
                        meter.add(start)
                        with part.open("ab" if start else "wb") as target:
                            for block in response.iter_content(CHUNK):
                                if target.tell() + len(block) > n:
                                    raise ValueError(f"Risposta troppo grande per {name}")
                                target.write(block)
                                digest.update(block)
                                meter.add(len(block))
                else:
                    meter.add(start)
                if part.stat().st_size != n:
                    raise ValueError(f"Download incompleto per {name}, riprendere il download")
                if digest.hexdigest() != expected:
                    part.unlink()
                    raise ValueError(f"SHA-256 errato per {name}, ripetere il download")
                part.replace(dest)


    def _restore(self, folder, path, meter):
        source = _local(path)
        is_zip = source.is_file()
        if not is_zip and not source.is_dir():
            raise FileNotFoundError(path)
        if source == folder:
            return self._verify(folder, meter)
        _space(folder, self._size())
        with tempfile.TemporaryDirectory(dir=folder) as tmp:
            with zipfile.ZipFile(source) if is_zip else nullcontext() as archive:
                if archive:
                    if len(archive.namelist()) != len(set(archive.namelist())):
                        raise ValueError("Nomi duplicati nello ZIP")
                    if archive.getinfo("manifest.json").file_size > 2 ** 20:
                        raise ValueError("Manifesto troppo grande")
                    doc = json.loads(archive.read("manifest.json"))
                    if doc.get("id") != self.id or doc.get("revision") != self.revision:
                        raise ValueError("Revisione archivio non supportata")
                for name, (n, expected) in self.files.items():
                    # Never extract arbitrary names, wheels, scripts, links or paths.
                    if archive:
                        member = archive.getinfo("snapshot/" + name)
                        if member.file_size != n:
                            raise ValueError(f"Dimensione errata di {name}")
                        stream = archive.open(member)
                    else:
                        stream = _local(source / name).open("rb")
                    with stream, (Path(tmp) / name).open("xb") as output:
                        if _copy(stream, n, meter, output) != expected:
                            raise ValueError(f"SHA-256 errato per {name}")
            _check(meter.cancel)
            for name in self.files:
                (Path(tmp) / name).replace(_local(folder / name))


    def _archive(self, folder, path, progress, cancel):
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
        dest = _local(path or _data() / "exports")
        if dest.is_dir() or dest.suffix.lower() != ".zip":
            dest /= f"{self.id}-{self.revision[:7]}-{stamp}.zip"
        dest.parent.mkdir(parents=True, exist_ok=True)
        extras = {"LICENSE.txt": self.license_path}
        if self.notice:
            extras["NOTICE.txt"] = self.notice
        if self.id == "kokoro":
            extras = {"LICENSE.txt": LICENSE.with_name("LICENSE-Kokoro.txt"),
                      "NOTICE.txt": LICENSE.with_name("NOTICE-Kokoro.txt")}
            if (ROOT / "kokoro.lock").is_file():
                extras["kokoro.lock"] = ROOT / "kokoro.lock"
        if (ROOT / "requirements.lock").is_file():
            extras["requirements.lock"] = ROOT / "requirements.lock"
        for f in (ROOT / "wheelhouse").glob("*.whl"):
            extras["wheelhouse/" + f.name] = _local(f)
        total = self._size() + sum(f.stat().st_size for f in extras.values())
        _space(dest.parent, total + 2 ** 20)
        meter = _Progress(total, progress, cancel)
        manifest = dict(id=self.id, revision=self.revision, repo=self.repo, license=self.license_name,
                        created_at=datetime.now(timezone.utc).isoformat(),
                        python=platform.python_version(), system=platform.system(), machine=platform.machine(),
                        target=self.target,
                        dependencies={d.name: d.version for d in importlib.metadata.distributions() if d.name},
                        files={})
        # Exclusive creation protects existing exports from accidental replacement.
        with dest.open("xb") as stream:
            try:
                with zipfile.ZipFile(stream, "w", allowZip64=True) as z:
                    items = {"snapshot/" + name: folder / name for name in self.files} | extras
                    for key, file in items.items():
                        n = file.stat().st_size
                        with _local(file).open("rb") as src, z.open(key, "w", force_zip64=True) as out:
                            digest = _copy(src, n, meter, out)
                        if key.startswith("snapshot/") and (n, digest) != self.files[file.name]:
                            raise ValueError(f"Verifica SHA-256 fallita per {file.name}")
                        manifest["files"][key] = dict(size=n, sha256=digest)
                    instructions = RESTORE.replace("VoxCPM2", self.name).replace("backend.models ", f"backend.models --model {self.id} ").encode("utf-8")
                    z.writestr("RESTORE.txt", instructions)
                    manifest["files"]["RESTORE.txt"] = dict(
                        size=len(instructions), sha256=hashlib.sha256(instructions).hexdigest())
                    z.writestr("manifest.json", json.dumps(manifest, indent=2, ensure_ascii=False))
            except BaseException:
                stream.close()
                dest.unlink(missing_ok=True)
                raise
        return {"archive": str(dest), "bytes": dest.stat().st_size}


    def run(self, action: str, path: str | None = None, progress: Callable[[float], None] = lambda _: None,
            cancel: threading.Event | None = None) -> dict:
        cancel = cancel or threading.Event()
        _check(cancel)
        _data().mkdir(parents=True, exist_ok=True)
        with FileLock(str(_data() / "model.lock"), timeout=0):
            if action in ("configure", "import") and not path:
                raise ValueError("Specificare il percorso")
            if action == "configure":
                base = _local(path)
                _local(base / self.id).mkdir(exist_ok=True, parents=True)
                _write(_data() / "model-directory.json", {"root": str(base)})
            else:
                folder = self.directory()
                record = _record(folder)
                meter = _Progress(self._size(), progress, cancel)
                if action == "delete":
                    self._remove(folder, record, meter)
                elif action == "archive":
                    _check_alternatives(folder)
                    result = self._archive(folder, path, progress, cancel)
                    progress(100)
                    return result
                elif action in ("download", "verify", "import"):
                    folder.mkdir(parents=True, exist_ok=True)
                    _check_alternatives(folder)
                    installed = self.info()["installed_at"]
                    if action == "download":
                        existing_parts = self._partials(folder)
                        prior = json.loads(record.read_text("utf-8")) if record.is_file() else {}
                        for name, stamp in existing_parts.items():
                            if prior.get("parts", {}).get(name) != stamp and not prior.get("pending"):
                                raise ValueError(f"Spostare il file parziale non gestito prima di scaricare: {name}.part")
                        if not record.is_file():
                            # Do not silently adopt a different model installation when
                            # selecting a new SSD. Existing pinned files can be resumed.
                            for name, (size, digest) in self.files.items():
                                dest = _local(folder / name)
                                if dest.exists():
                                    with dest.open("rb") as f:
                                        if dest.stat().st_size != size or hashlib.file_digest(f, "sha256").hexdigest() != digest:
                                            raise ValueError(f"File estraneo nella destinazione: {name}")
                            _write(record, {"revision": self.revision, "pending": True})
                        try:
                            self._download(folder, meter)
                        except BaseException:
                            previous = json.loads(record.read_text("utf-8"))
                            previous["parts"] = {
                                name: stamp for name, stamp in self._partials(folder).items()
                                if name not in existing_parts or existing_parts[name] == previous.get("parts", {}).get(name)
                            }
                            _write(record, previous)
                            raise
                    elif action == "verify":
                        try:
                            self._verify(folder, meter)
                        except (ValueError, FileNotFoundError):
                            if record.is_file():
                                _write(record, {"revision": self.revision, "invalid": True})
                            raise
                    else:
                        if (_local(path) != folder and not record.is_file()
                                and any((folder / name).exists() for name in self.files)):
                            raise ValueError("La destinazione contiene file non gestiti, verificare prima il modello")
                        self._restore(folder, path, meter)
                    files = self._stamp(folder)
                    if len(files) != len(self.files):
                        raise ValueError("Snapshot incompleto")
                    _write(record, dict(revision=self.revision, files=files,
                                        installed_at=installed or datetime.now(timezone.utc).isoformat()))
                else:
                    raise ValueError("Operazione modello sconosciuta")
            progress(100)
            return self.info()



def snapshot(model=ID):
    if model == "bandit":
        repo = "https://zenodo.org/records/12701995"
        return Snapshot(model, "BandIt v2 Multilingual", repo, "12701995", {
                            "checkpoint-multi.ckpt": (446680129, "abcfccf65446752a057f4a302c941479a54b7560ebf8d7bca039d2ea98e64cfc"),
                        }, 4096, ["separation"], "Windows x64, CUDA or CPU",
                        license_name="CC BY-SA 4.0", license_path=ROOT / "backend/LICENSE-BandIt-Weights.txt",
                        notice=ROOT / "backend/NOTICE-BandIt.txt",
                        urls={"checkpoint-multi.ckpt": repo + "/files/checkpoint-multi.ckpt?download=1"})
    if model == "diarization":
        repo = "https://github.com/k2-fsa/sherpa-onnx"
        releases = repo + "/releases/download"
        return Snapshot(model, "pyannote · ERes2Net", repo, "segmentation-3.0-eres2net-base", {
                            "segmentation.tar.bz2": (6958444, "24615ee884c897d9d2ba09bb4d30da6bb1b15e685065962db5b02e76e4996488"),
                            "embedding.onnx": (39593762, "f1ee61be04000b50392a63442e5dd9feaea7e81dddd494d3647cf1c3d88a1498"),
                        }, 0, ["diarization"], "Windows x64 CPU, sherpa-onnx",
                        license_name="MIT / Apache-2.0", notice=ROOT / "backend/NOTICE-Diarization.txt", urls={
                            "segmentation.tar.bz2": releases + "/speaker-segmentation-models/sherpa-onnx-pyannote-segmentation-3-0.tar.bz2",
                            "embedding.onnx": releases + "/speaker-recongition-models/3dspeaker_speech_eres2net_base_sv_zh-cn_3dspeaker_16k.onnx",
                        })
    if model == "openvoice":
        return Snapshot(model, "OpenVoice V2", "https://huggingface.co/myshell-ai/OpenVoiceV2",
                        "fd981100305a0e4291f93a9ad169c6d9f7bed54a", {
                            "config.json": (838, "9dfff60350b8c63f2c664efd92a61b2516efb22671466960f0e5dfebd881fa47"),
                            "checkpoint.pth": (131320490, "9652c27e92b6b2a91632590ac9962ef7ae2b712e5c5b7f4c34ec55ee2b37ab9e"),
                        }, 2048, ["voice_conversion"], "Windows x64, CUDA or CPU",
                        license_name="MIT", license_path=ROOT / "backend/vendor/openvoice/LICENSE",
                        remote_dir="converter/")
    if model == "kokoro":
        return Snapshot("kokoro", "Kokoro 82M", "https://github.com/thewh1teagle/kokoro-onnx",
                        "model-files-v1.1", {
            "kokoro-v1.0.onnx": (325505369, "beb0d1848dee9a49da392cc3df26958d46cfa35d321edf434f52949153f0df3a"),
            "voices-v1.0.bin": (28214398, "bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d"),
        }, 0, ["tts"], "Windows x64 CPU, ONNX Runtime", "releases/download")
    if model != ID:
        raise ValueError("Modello sconosciuto")
    return Snapshot(ID, "VoxCPM2", REPO, REVISION, FILES, 8192,
                    ["tts", "design", "clone", "cross_lingual", "style", "stream", "continuation"],
                    "Windows x64, NVIDIA RTX 5070 Ti, SM120, BF16, ~8 GB VRAM")


def directory():
    return snapshot().directory()


def _size():
    return snapshot()._size()


def info():
    return snapshot().info()


def run(*args, **kwargs):
    return snapshot().run(*args, **kwargs)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="LocalVoice Studio • VoxCPM2")
    parser.add_argument("--model", default=ID, choices=[ID, "kokoro", "openvoice", "diarization", "bandit"])
    parser.add_argument("action", choices=["info", "configure", "download", "verify", "import", "archive", "delete"])
    parser.add_argument("path", nargs="?")
    args = parser.parse_args()
    try:
        manager = snapshot(args.model)
        result = manager.info() if args.action == "info" else manager.run(
            args.action, args.path, lambda p: print(f"\r{p:5.1f}%", end="", flush=True))
        print("\n" + json.dumps(result, indent=2, ensure_ascii=False))
    except KeyboardInterrupt:
        raise SystemExit("Interrotto. Ripetere download per riprendere.")
    except Exception as exc:
        raise SystemExit(f"Errore modello: {exc}")
