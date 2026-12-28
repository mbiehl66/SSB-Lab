#!/usr/bin/env python3
"""Linux SSB Speech Lab manager. Run with Python 3.10–3.13.

Install/update: python3 linux_manager.py install
Launch: python3 linux_manager.py run
Offline archive: python3 linux_manager.py install --archive SSB_Speech_Lab.zip
Requires the matching .sha256 file beside the archive. Online mode uses
curl and needs no GitHub account. No sudo or global pip operations.
"""
import argparse
import ctypes
import ctypes.util
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import platform
import shutil
import stat
import subprocess
import sys
import tempfile
import zipfile

REPO = "mbiehl66/SSB-Lab"
ASSET = "SSB_Speech_Lab.zip"
PREFIX = "SSB_Speech_Lab_v4_2_0/"
ROOT = Path.home() / ".local/share/ssb-speech-lab/receiver"


def run(*args, **kwargs):
    return subprocess.run([str(a) for a in args], check=True, **kwargs)


def describe(exc):
    """Keep failed commands short; their own output is already on screen."""
    if isinstance(exc, subprocess.CalledProcessError):
        command = " ".join(str(x) for x in exc.cmd[:2])
        return f"{command} failed with exit code {exc.returncode}. See the message above."
    return str(exc)


def curl(*args, **kwargs):
    if not shutil.which("curl"):
        raise RuntimeError("Install curl, or use --archive.")
    return run("curl", "--fail", "--location", "--proto", "=https", "--retry", "3", *args, **kwargs)


def download_latest(directory):
    """Fetch the latest public release. No GitHub account or CLI is needed."""
    site = "https://github.com/" + REPO + "/releases/"
    # Resolve the tag once so the archive and checksum come from one release.
    url = curl("--silent", "--show-error", "--output", os.devnull,
               "--write-out", "%{url_effective}", site + "latest",
               stdout=subprocess.PIPE, text=True).stdout.strip()
    if not url.startswith(site + "tag/"):
        raise RuntimeError("No published release was found.")
    tag = url[len(site + "tag/"):]
    for name in (ASSET, ASSET + ".sha256"):
        curl("--progress-bar", "--output", Path(directory) / name, site + "download/" + tag + "/" + name)
    return Path(directory) / ASSET


def preflight():
    if sys.platform != "linux":
        raise RuntimeError("This manager is for Linux only.")
    if platform.machine() not in ("x86_64", "aarch64"):
        raise RuntimeError("Initial Linux targets are x86_64 and aarch64.")
    if not (3, 10) <= sys.version_info[:2] < (3, 14):
        raise RuntimeError("Use Python 3.10–3.13 (3.11 or 3.12 preferred).")
    try:
        import ensurepip
        import venv
    except ImportError as exc:
        raise RuntimeError("Install your distribution's python3-venv package.") from exc
    print("Linux:", platform.platform(), "Python:", sys.version.split()[0])
    for lib in ("portaudio", "sndfile"):
        try:
            ctypes.CDLL(ctypes.util.find_library(lib) or {"portaudio":"libportaudio.so.2","sndfile":"libsndfile.so.1"}[lib])
        except OSError as exc:
            raise RuntimeError("Missing " + lib + ". Debian/Ubuntu: sudo apt install libportaudio2 libsndfile1; Fedora: sudo dnf install portaudio libsndfile.") from exc


def checked_archive(path):
    expected = path.with_name(path.name + ".sha256").read_text().split()[0]
    if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
        raise ValueError("Archive SHA-256 mismatch")
    with zipfile.ZipFile(path) as z:
        files = {}
        for item in z.infolist():
            if item.is_dir():
                continue
            if not item.filename.startswith(PREFIX):
                raise ValueError("Unexpected archive root")
            name = item.filename[len(PREFIX):]
            p = PurePosixPath(name)
            if (not p.parts or p.is_absolute() or str(p) != name or chr(92) in name
                or any(part.startswith(".") for part in p.parts)
                or name in files or stat.S_ISLNK(item.external_attr >> 16)):
                raise ValueError("Unsafe archive entry: " + name)
            files[name] = z.read(item)
    manifest = json.loads(files.pop("RELEASE.json"))
    if manifest.get("schema") != 1 or set(manifest["files"]) != set(files):
        raise ValueError("Manifest mismatch")
    required = {"app.py", "bootstrap_environment.py", "release_update.py",
                "build_worklets.py", "requirements-core.txt", "VERSION"}
    if not required <= set(files):
        raise ValueError("Incomplete release")
    for name, data in files.items():
        info = manifest["files"][name]
        if info["mode"] not in (0o644, 0o755) or hashlib.sha256(data).hexdigest() != info["sha256"]:
            raise ValueError("Invalid managed file: " + name)
    return manifest, files


def setup(root):
    run(sys.executable, root / "bootstrap_environment.py", "--mode", "launch", cwd=root)
    py = root / ".venv/bin/python"
    run(py, "-c", "import numpy, scipy, soundfile, sounddevice, onnxruntime, wsproto; from ssb.suppression.neural.vad_inference import verify_models; verify_models(); from ssb.suppression.neural.dpdf_native import verify_listening_models; verify_listening_models()", cwd=root)
    run(py, root / "build_worklets.py", "--check", cwd=root)


def install(root, archive):
    manifest, files = checked_archive(archive)
    if any(p.is_symlink() for p in (root, *root.parents)):
        raise RuntimeError("Refusing symlinked installation path")
    root.parent.mkdir(parents=True, exist_ok=True)
    if root.exists():
        updater = root / "release_update.py"
        if not updater.is_file():
            raise RuntimeError("Existing directory is not a managed installation")
        # Use the existing updater's manifest protection, lock and rollback.
        run(sys.executable, "-c",
            "import sys,fcntl; from pathlib import Path; import release_update as u; r=Path.cwd(); u.ensure_stopped(); f=(u.update_state(r)/'lock').open('a'); fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB); u.apply(r,Path(sys.argv[1]))",
            archive.resolve(), cwd=root)
        setup(root)
    else:
        with tempfile.TemporaryDirectory(dir=root.parent, prefix=".ssb-stage-") as tmp:
            stage = Path(tmp) / "receiver"
            stage.mkdir()
            for name, data in files.items():
                p = stage / name
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(data)
                p.chmod(manifest["files"][name]["mode"])
            (stage / "RELEASE.json").write_text(json.dumps(manifest, indent=2) + "\n")
            if root.exists():
                raise RuntimeError("Installation directory appeared during staging")
            stage.rename(root)
        # Create venv only at its final path: venvs are not relocatable.
        setup(root)
    print("Installed:", manifest["build"], "at", root)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=("install", "run", "rollback", "check"))
    p.add_argument("--archive", type=Path)
    p.add_argument("--root", type=Path, default=ROOT)
    a = p.parse_args()
    root = a.root.absolute()
    try:
        preflight()
        if a.action == "check":
            return 0
        if a.action == "install":
            if a.archive:
                install(root, a.archive)
            else:
                with tempfile.TemporaryDirectory() as tmp:
                    install(root, download_latest(tmp))
        elif a.action == "rollback":
            run(sys.executable, root / "release_update.py", "rollback", cwd=root)
            setup(root)
        else:
            setup(root)
            run(root / ".venv/bin/python", root / "app.py", cwd=root)
    except (OSError, ValueError, RuntimeError, KeyError, IndexError, subprocess.CalledProcessError) as exc:
        print("Linux manager:", describe(exc), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
