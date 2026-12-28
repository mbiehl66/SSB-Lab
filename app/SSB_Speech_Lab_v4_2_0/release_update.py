#!/usr/bin/env python3
"""Manifest-managed app updates; never move the installed environment or models."""
import argparse
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import socket
import stat
import subprocess
import sys
import tempfile
import zipfile

REPO = 'mbiehl66/SSB-Lab'
ASSET = 'SSB_Speech_Lab.zip'
PREFIX = 'SSB_Speech_Lab_v4_2_0/'
MANIFEST = 'RELEASE.json'
STATE = '.ssb-update'
REQUIRED = {'app.py', 'VERSION', 'Update_or_Run_v4_2.command', 'build_worklets.py', 'release_update.py', 'Run.command', 'Update.command', 'Rollback.command'}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def safe_name(name):
    p = PurePosixPath(name)
    if (not name or p.is_absolute() or str(p) != name or '\\' in name
            or any(s.startswith('.') or s == '__pycache__' for s in p.parts)
            or name == MANIFEST or not p.parts):
        raise ValueError(f'Unsafe managed path: {name!r}')
    return name


def metadata(raw):
    m = json.loads(raw)
    if (m.get('schema') != 1 or not isinstance(m.get('files'), dict)
            or not REQUIRED <= set(m['files']) or not isinstance(m.get('commit'), str)
            or not isinstance(m.get('build'), str)):
        raise ValueError('Invalid application release manifest')
    for n, info in m['files'].items():
        safe_name(n)
        if info['mode'] not in (0o644, 0o755) or len(info['sha256']) != 64:
            raise ValueError(f'Invalid manifest entry: {n}')
    return m


def read_bundle(path):
    with zipfile.ZipFile(path) as z:
        files = {}
        for member in z.infolist():
            if member.is_dir():
                continue
            if not member.filename.startswith(PREFIX):
                raise ValueError('Unexpected archive root')
            name = member.filename[len(PREFIX):]
            if name != MANIFEST:
                safe_name(name)
            if name in files or stat.S_ISLNK(member.external_attr >> 16):
                raise ValueError(f'Duplicate or symlink member: {name}')
            files[name] = z.read(member)
    if MANIFEST not in files:
        raise ValueError('Release manifest missing')
    m = metadata(files.pop(MANIFEST))
    if set(files) != set(m['files']):
        raise ValueError('Release contents do not match manifest')
    for n, data in files.items():
        if digest(data) != m['files'][n]['sha256']:
            raise ValueError(f'File checksum mismatch: {n}')
    return m, files


def path_at(root, name):
    if name != MANIFEST:
        safe_name(name)
    p = root
    for part in PurePosixPath(name).parts:
        p = p / part
        if p.is_symlink():
            raise ValueError(f'Refusing to follow symlink: {p}')
    return p


def current(root):
    p = path_at(root, MANIFEST)
    if not p.is_file():
        raise RuntimeError('No release manifest. Install the new ZIP once in a separate directory; do not overlay an old installation.')
    m = metadata(p.read_bytes())
    files = {}
    for n, info in m['files'].items():
        p = path_at(root, n)
        if not p.is_file() or digest(p.read_bytes()) != info['sha256']:
            raise RuntimeError(f'Managed file missing or locally modified: {n}. Update stopped to protect your changes.')
        files[n] = p.read_bytes()
    return m, files


def write_bundle(path, m, files):
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as z:
        for n, data in files.items():
            info = zipfile.ZipInfo(PREFIX + n)
            info.create_system = 3
            info.external_attr = (stat.S_IFREG | m['files'][n]['mode']) << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, data)
        z.writestr(PREFIX + MANIFEST, json.dumps(m, indent=2) + '\n')


def atomic_write(path, data, mode):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix='.ssb-write-', dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.chmod(name, mode)
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def install_files(root, old, new, data):
    for n in sorted(set(old['files']) - set(new['files'])):
        if n.startswith('hamlib/bin/') and sys.platform == 'darwin':
            continue  # no longer included; keep the operator's working copy
        path_at(root, n).unlink(missing_ok=True)
    for n, content in data.items():
        atomic_write(path_at(root, n), content, new['files'][n]['mode'])
    atomic_write(path_at(root, MANIFEST), (json.dumps(new, indent=2) + '\n').encode(), 0o644)


def update_state(root):
    state = root / STATE
    if state.is_symlink():
        raise RuntimeError('Unsafe update state directory')
    state.mkdir(exist_ok=True)
    for n in ('transaction.zip', 'incoming.json', 'previous.zip', 'lock'):
        if (state / n).is_symlink():
            raise RuntimeError('Unsafe update state file')
    return state


def apply(root, bundle):
    root = root.resolve()
    state = update_state(root)
    backup = state / 'transaction.zip'
    incoming = state / 'incoming.json'
    if backup.exists():
        raise RuntimeError('Interrupted update: run Rollback.command before retrying.')
    new, data = read_bundle(bundle)
    old, old_data = current(root)
    if (old['commit'], old['build']) == (new['commit'], new['build']):
        print('Already current:', old['build'])
        return False
    for n in set(data) - set(old_data):
        p = path_at(root, n)
        if p.exists() and digest(p.read_bytes()) != new['files'][n]['sha256']:
            raise RuntimeError(f'New managed file collides with a local file: {n}')
        if any(q.exists() and not q.is_dir() for q in p.parents if q != root):
            raise RuntimeError(f'New managed path collides with a file: {n}')
    with tempfile.TemporaryDirectory(dir=state) as td:
        p = Path(td) / 'old.zip'
        write_bundle(p, old, old_data)
        atomic_write(incoming, json.dumps(new).encode(), 0o600)
        os.replace(p, backup)
    try:
        install_files(root, old, new, data)
        current(root)
        subprocess.run([sys.executable, str(root / 'build_worklets.py'), '--check'], check=True)
    except BaseException:
        # Keep the recovery files if restoring fails, so rollback can be retried.
        install_files(root, new, old, old_data)
        current(root)
        backup.unlink()
        incoming.unlink(missing_ok=True)
        raise
    os.replace(backup, state / 'previous.zip')
    incoming.unlink(missing_ok=True)
    print('Installed:', new['build'], new['commit'][:12])
    return True


def rollback(root):
    state = update_state(root)
    pending = state / 'transaction.zip'
    if pending.is_file():
        old, old_data = read_bundle(pending)
        incoming = metadata((state / 'incoming.json').read_bytes())
        install_files(root, incoming, old, old_data)
        current(root)
        pending.unlink()
        (state / 'incoming.json').unlink(missing_ok=True)
        print('Recovered interrupted update:', old['build'])
    else:
        previous = state / 'previous.zip'
        if not previous.is_file():
            raise RuntimeError('No previous managed release is available')
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / ASSET
            shutil.copy2(previous, p)
            apply(root, p)


def ensure_stopped():
    for port in (50029, int(os.environ.get('SSB_LAB_LAN_PORT', '50030'))):
        with socket.socket() as s:
            s.settimeout(.3)
            if s.connect_ex(('127.0.0.1', port)) == 0:
                raise RuntimeError('Stop SSB Speech Lab before updating or rolling back (Quit, or Control-C in its server Terminal).')


def describe(exc):
    """Keep failed commands short; their own output is already on screen."""
    if isinstance(exc, subprocess.CalledProcessError):
        command = ' '.join(str(x) for x in exc.cmd[:2])
        return f'{command} failed with exit code {exc.returncode}. See the message above.'
    return str(exc)


def curl(*args):
    return subprocess.run(['curl', '--fail', '--location', '--proto', '=https', '--retry', '3',
                           *map(str, args)], check=True, stdout=subprocess.PIPE, text=True).stdout


def fetch_latest(root):
    """Install the latest public release. No GitHub account or CLI is needed."""
    if not shutil.which('curl'):
        raise RuntimeError('curl is required to download updates.')
    site = f'https://github.com/{REPO}/releases/'
    # Resolve the tag once so the archive and checksum come from one release.
    url = curl('--silent', '--show-error', '--output', os.devnull,
               '--write-out', '%{url_effective}', site + 'latest').strip()
    if not url.startswith(site + 'tag/'):
        raise RuntimeError('No published release was found.')
    tag = url[len(site + 'tag/'):]
    with tempfile.TemporaryDirectory() as td:
        for name in (ASSET, ASSET + '.sha256'):
            curl('--progress-bar', '--output', Path(td) / name, f'{site}download/{tag}/{name}')
        p = Path(td) / ASSET
        expected = (Path(td) / (ASSET + '.sha256')).read_text().split()[0]
        if digest(p.read_bytes()) != expected:
            raise ValueError('Downloaded archive checksum mismatch')
        m, _ = read_bundle(p)
        if m['build'] != tag:
            raise ValueError('Manifest build does not match release tag')
        apply(root, p)


@contextmanager
def update_lock(root):
    with (update_state(root) / 'lock').open('a+b') as lock:
        if os.name == 'nt':
            import msvcrt
            lock.seek(0, os.SEEK_END)
            if lock.tell() == 0:
                lock.write(b'0')
                lock.flush()
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            try:
                yield
            finally:
                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            yield


def apply_locked(root, bundle):
    with update_lock(root):
        return apply(root, bundle)


def main():
    p = argparse.ArgumentParser()
    p.add_argument('action', choices=['update', 'rollback', 'version'])
    args = p.parse_args()
    root = Path(__file__).resolve().parent
    try:
        if args.action == 'version':
            m = metadata((root / MANIFEST).read_bytes())
            print(m['build'], m['commit'])
        else:
            ensure_stopped()
            with update_lock(root):
                if args.action == 'update':
                    fetch_latest(root)
                else:
                    rollback(root)
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as exc:
        print('Update error:', describe(exc), file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
