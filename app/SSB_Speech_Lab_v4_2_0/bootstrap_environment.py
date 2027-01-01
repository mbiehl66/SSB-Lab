#!/usr/bin/env python3
"""Create and maintain ONLY this release's Python environment.

This file is invoked by the macOS launcher using a standalone
Python interpreter. All pip operations are executed via the local venv's
Python; no global, user-site, or older-release virtual environments are used.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import tempfile
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
VENV = ROOT / '.venv'
VENV_PYTHON = VENV / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python')
STATE = ROOT / '.setup-status.json'
CORE_REQ = ROOT / 'requirements-core.txt'
NEURAL_REQ = ROOT / 'requirements-neural.txt'
MIN_VERSION = (3, 10)
MAX_VERSION_EXCLUSIVE = (3, 14)


def run(*args: str) -> None:
    subprocess.run([str(item) for item in args], cwd=ROOT, check=True)


def python_is_local() -> bool:
    if not VENV_PYTHON.is_file():
        return False
    code = ('import sys,pathlib; '
            'assert (3,10) <= sys.version_info[:2] < (3,14); '
            'print(pathlib.Path(sys.prefix).resolve())')
    try:
        proc = subprocess.run([str(VENV_PYTHON), '-c', code], check=True,
                              capture_output=True, text=True, timeout=15)
        return Path(proc.stdout.strip()) == VENV.resolve()
    except (OSError, subprocess.SubprocessError):
        return False


def verify(package_names: tuple[str, ...]) -> bool:
    code = ('import importlib.util,sys; '
            'sys.exit(0 if all(importlib.util.find_spec(x) '
            'for x in '+repr(package_names)+') else 1)')
    try:
        return subprocess.run([str(VENV_PYTHON), '-c', code],
                              stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL, timeout=20).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def load_state() -> dict:
    try:
        obj = json.loads(STATE.read_text(encoding='utf-8'))
        return obj if isinstance(obj, dict) else {}
    except (OSError, ValueError):
        return {}


def save_state(state: dict) -> None:
    tmp = STATE.with_suffix('.json.tmp')
    tmp.write_text(json.dumps(state, indent=2, sort_keys=True) + '\n', encoding='utf-8')
    tmp.replace(STATE)


def fingerprint(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def ensure_venv() -> bool:
    if catalina_intel() and sys.version_info[:2] >= (3,12):
        raise RuntimeError('Catalina requires Python 3.10 or 3.11 for the ONNX Runtime wheel.')
    if python_is_local() and (not catalina_intel() or subprocess.check_output(
            [str(VENV_PYTHON), '-c', 'import sys; print(sys.version_info.minor)'], text=True).strip() in ('10','11')):
        return False
    if VENV.exists() and catalina_intel() and not VENV.is_symlink() and VENV_PYTHON.is_file():
        # Preserve a verified app-local environment created with Python 3.12+
        # before rebuilding with a Catalina-compatible interpreter.
        try:
            info = subprocess.check_output([str(VENV_PYTHON), '-c',
                'import sys; print(sys.prefix); print(sys.version_info.minor)'], text=True).splitlines()
            compatible_host = sys.version_info[:2] in ((3,10), (3,11))
            if (len(info) == 2 and Path(info[0]).resolve() == VENV.resolve()
                    and int(info[1]) >= 12 and compatible_host):
                backup = Path(tempfile.mkdtemp(prefix='.ssb-venv-backup-', dir=ROOT))/'venv'
                VENV.rename(backup)
                print(f'Preserved previous Python environment at {backup}', flush=True)
        except (OSError, ValueError, subprocess.SubprocessError):
            pass
    if VENV.exists():
        # Never overwrite an unknown existing environment or follow symlinks.
        raise RuntimeError(f'{VENV} exists but is not a usable local virtual environment. '
                           'Rename that folder and retry; nothing was deleted.')
    if not MIN_VERSION <= sys.version_info[:2] < MAX_VERSION_EXCLUSIVE:
        raise RuntimeError('Python 3.10–3.13 is required; Python 3.12 is recommended. '
                           f'Found {sys.version.split()[0]}.')
    print(f'Creating isolated Python environment: {VENV}', flush=True)
    run(sys.executable, '-m', 'venv', str(VENV))
    if not python_is_local():
        raise RuntimeError('The newly created environment could not be validated.')
    return True


def catalina_intel():
    return (sys.platform == 'darwin' and platform.mac_ver()[0].startswith('10.15')
            and platform.machine() == 'x86_64')


def install_requirements(filename: Path) -> None:
    # pip can ONLY run in this app's own verified virtual environment.
    if not python_is_local():
        raise RuntimeError('Refusing to install outside the application environment')
    print(f'Installing {filename.name} into local .venv ...', flush=True)
    if catalina_intel() and filename == CORE_REQ:
        # Resolve every required binary wheel before changing the environment.
        # ORT 1.16.3 publishes a macOS 10.15 x86-64 wheel built for NumPy 1.x.
        with tempfile.TemporaryDirectory(prefix='ssb-wheels-') as wheels:
            print('Checking Catalina-compatible binary wheels ...', flush=True)
            run(VENV_PYTHON, '-m', 'pip', 'download', '--disable-pip-version-check',
                '--only-binary=:all:', '--dest', wheels, 'numpy<2',
                'onnxruntime==1.16.3', '-r', filename)
            run(VENV_PYTHON, '-m', 'pip', 'install', '--disable-pip-version-check',
                '--no-index', '--find-links', wheels, 'numpy<2',
                'onnxruntime==1.16.3', '-r', filename)
        run(VENV_PYTHON, '-c', 'import numpy, scipy, soundfile, sounddevice, onnxruntime, wsproto')
    elif sys.platform in ('linux', 'win32') and filename == CORE_REQ:
        with tempfile.TemporaryDirectory(prefix='ssb-wheels-') as wheels:
            print('Checking platform-compatible binary wheels ...', flush=True)
            run(VENV_PYTHON, '-m', 'pip', 'download', '--disable-pip-version-check',
                '--only-binary=:all:', '--dest', wheels, '-r', filename)
            run(VENV_PYTHON, '-m', 'pip', 'install', '--disable-pip-version-check',
                '--no-index', '--find-links', wheels, '-r', filename)
        run(VENV_PYTHON, '-c', 'import numpy, scipy, soundfile, sounddevice, onnxruntime, wsproto')
    else:
        run(VENV_PYTHON, '-m', 'pip', 'install', '--disable-pip-version-check', '-r', filename)


def install_neural() -> list[str]:
    """Install optional WebRTC VAD; bundled DPDFNet uses core ONNX Runtime."""
    errors = []
    if not python_is_local():
        raise RuntimeError('Refusing to install outside the application environment')
    for label, package, module in [('Optional WebRTC VAD', 'webrtcvad-wheels>=2.0,<3', 'webrtcvad')]:
        if verify((module,)):
            print(f'{label}: installed in local environment', flush=True)
            continue
        try:
            run(VENV_PYTHON, '-m', 'pip', 'install', '--disable-pip-version-check', package)
            if not verify((module,)):
                raise RuntimeError('installed distribution does not expose expected module')
        except (subprocess.CalledProcessError, RuntimeError) as exc:
            errors.append(f'{label}: {exc}')
    # Both listening models are managed runtime assets. Do not fetch stock
    # weights or write to the user's shared DPDFNet model cache.
    models = ROOT / 'ssb' / 'suppression' / 'neural' / 'models'
    for name in ('dpdfnet2_highrange_step25.onnx', 'dpdfnet8_ssb_step1000.onnx'):
        path = models / name
        if not path.is_file() or path.stat().st_size == 0:
            errors.append(f'Bundled DPDFNet model missing or empty: {name}; update Speech Lab')
    return errors


def verify_vad_and_remove_torch(state, core_hash):
    # Never remove a dependency until both replacement graphs actually run.
    if not python_is_local():
        raise RuntimeError('Refusing to modify a non-local Python environment')
    models = ROOT / 'ssb' / 'suppression' / 'neural' / 'models'
    signature = ':'.join([core_hash] + [fingerprint(models / name) for name in
                         ('vad_v7_cnn_gru.onnx', 'vad_v12_norm.onnx')])
    installed = subprocess.check_output([str(VENV_PYTHON), '-c',
        'import importlib.metadata as m; '
        'print(int(any((d.metadata.get("Name") or "").lower() == "torch" for d in m.distributions())))'],
        text=True).strip()
    if installed not in ('0', '1'):
        raise RuntimeError('Unexpected PyTorch package status')
    if state.get('vad_onnx_signature') != signature or installed == '1':
        run(VENV_PYTHON, '-c', 'from ssb.suppression.neural.vad_inference import verify_models; verify_models()')
        if installed == '1':
            run(VENV_PYTHON, '-m', 'pip', 'uninstall', '-y', 'torch')
        state['vad_onnx_signature'] = signature
        save_state(state)


def prune_legacy_dpdf():
    """Remove only obsolete packages in the verified app-local environment.

    Retain them if any other installed package declares an active dependency.
    Never change shared caches, global environments or research installations.
    """
    if not python_is_local():
        raise RuntimeError('Refusing to modify a non-local Python environment')
    code = """
import importlib.metadata as md
from pip._vendor.packaging.requirements import Requirement
from pip._vendor.packaging.utils import canonicalize_name
import json
obsolete = {'dpdfnet','librosa','numba','llvmlite'}
packages = {canonicalize_name(d.metadata['Name']):d for d in md.distributions() if d.metadata.get('Name')}
remove = obsolete.intersection(packages)
# Iterate because retaining one legacy distribution can require another.
while True:
    needed = set()
    for name, dist in packages.items():
        if name in remove:
            continue
        for raw in dist.requires or ():
            req = Requirement(raw)
            if req.marker is None or req.marker.evaluate({'extra':''}):
                needed.add(canonicalize_name(req.name))
    remaining = remove - needed
    if remaining == remove:
        break
    remove = remaining
print(json.dumps(sorted(remove)))
"""
    removable = json.loads(subprocess.check_output([str(VENV_PYTHON), '-c', code], text=True))
    if not removable:
        return
    run(VENV_PYTHON, '-c', 'from ssb.suppression.neural.dpdf_native import verify_listening_models; verify_listening_models()')
    run(VENV_PYTHON, '-m', 'pip', 'uninstall', '-y', *removable)
    run(VENV_PYTHON, '-m', 'pip', 'check')


def setup(mode: str) -> int:
    ensure_venv()
    state = load_state()
    py_id = subprocess.check_output(
        [str(VENV_PYTHON), '-c', 'import sys; print(sys.version)'], text=True).strip()
    core_hash = fingerprint(CORE_REQ) + (':catalina-intel-ort1163' if catalina_intel() else ':standard')
    if (state.get('core_sha256') != core_hash or state.get('python') != py_id
            or not verify(('numpy', 'scipy', 'soundfile', 'onnxruntime', 'sounddevice', 'wsproto'))):
        install_requirements(CORE_REQ)
        if not verify(('numpy', 'scipy', 'soundfile', 'onnxruntime', 'sounddevice', 'wsproto')):
            raise RuntimeError('Core dependencies did not pass import checks')
        state['core_sha256'] = core_hash
        state['python'] = py_id
        # Core installation can change the dependency graph; reassess engines.
        state.pop('neural_attempt_sha256', None)
        save_state(state)
    neural_hash = fingerprint(NEURAL_REQ) + ':' + core_hash + ':' + py_id
    if mode == 'neural' or state.get('neural_attempt_sha256') != neural_hash:
        errors = install_neural()
        state['neural_attempt_sha256'] = neural_hash
        state['neural_errors'] = errors
        save_state(state)
    else:
        previous = state.get('neural_errors', [])
        errors = [error for error in previous if not error.startswith('RNNoise pretrained:')]
        if errors != previous:
            state['neural_errors'] = errors
            save_state(state)
    verify_vad_and_remove_torch(state, core_hash)
    prune_legacy_dpdf()
    print(f'Using this release\'s Python: {VENV_PYTHON}', flush=True)
    if errors:
        print('WARNING: some optional audio/VAD components are unavailable:', flush=True)
        for error in errors:
            print('  - ' + error, flush=True)
        print('Conventional DSP and the included CNN-GRU VAD remain available.\n'
              'To retry neural installation, run ./Update_or_Run_v4_2.command --retry-neural in Terminal.',
              flush=True)
    return 0 if (not errors or mode != 'neural') else 2


def main() -> int:
    parser = argparse.ArgumentParser(description='Setup isolated SSB Speech Lab environment')
    parser.add_argument('--mode', choices=['launch', 'neural'], default='launch')
    args = parser.parse_args()
    if not (MIN_VERSION <= sys.version_info[:2] < MAX_VERSION_EXCLUSIVE):
        print('ERROR: Python 3.10–3.13 required (3.12 preferred).', file=sys.stderr)
        return 1
    try:
        return setup(args.mode)
    except (OSError, RuntimeError, subprocess.CalledProcessError) as exc:
        print(f'ERROR: Environment setup failed: {exc}', file=sys.stderr)
        print('Check internet access, free disk space, and Python availability. '
              'No older installation was modified.', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
