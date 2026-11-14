"""Discovery and lifetime control of external GUI applications.

Shared by the radio (flrig) and digital (fldigi, WSJT-X, JS8Call) packages.
"""
from __future__ import annotations

import subprocess
import threading
import time
from pathlib import Path

APP_PATHS = {
    'fldigi': ['fldigi', '/Applications/Media/fldigi-4.2.13.app/Contents/MacOS/fldigi',
               '/Applications/Media/fldigi-4.2.06.app/Contents/MacOS/fldigi',
               '/Applications/fldigi.app/Contents/MacOS/fldigi'],
    'flrig': ['flrig', '/Applications/Media/flrig-2.0.12.app/Contents/MacOS/flrig',
              '/Applications/Media/flrig-2.0.05.app/Contents/MacOS/flrig',
              '/Applications/flrig.app/Contents/MacOS/flrig'],
    'multimon-ng': ['multimon-ng', '/opt/homebrew/bin/multimon-ng'],
    'wsjtx': ['wsjtx', '/Applications/Media/wsjtx.app/Contents/MacOS/wsjtx',
              '/Applications/Media/WSJT-X.app/Contents/MacOS/wsjtx',
              '/Applications/WSJT-X.app/Contents/MacOS/wsjtx'],
    'js8call': ['js8call', '/Applications/Media/JS8Call.app/Contents/MacOS/js8call',
                '/Applications/JS8Call.app/Contents/MacOS/js8call',
                '/Applications/JS8Call.app/Contents/MacOS/JS8Call'],
}


def find_tool(name):
    from shutil import which
    for cand in APP_PATHS.get(name, [name]):
        if '/' in cand:
            if Path(cand).is_file():
                return cand
        else:
            p = which(cand)
            if p:
                return p
    if name in ('fldigi', 'flrig'):
        import glob
        for p in sorted(glob.glob(f'/Applications/Media/{name}*.app/Contents/MacOS/{name}'), reverse=True):
            if Path(p).is_file():
                return p
    if name == 'wsjtx':
        import glob
        for p in sorted(glob.glob('/Applications/Media/[Ww][Ss][Jj][Tt]*.app/Contents/MacOS/wsjtx'), reverse=True):
            if Path(p).is_file():
                return p
    return None


_CHILDREN = set()


def _reap(proc):
    try:
        proc.wait()
    except Exception:
        pass
    _CHILDREN.discard(proc)


def spawn_detached(argv):
    """Launch a GUI companion app and reap it, so it cannot linger as a zombie."""
    proc = subprocess.Popen(argv, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            start_new_session=True)
    _CHILDREN.add(proc)
    threading.Thread(target=_reap, args=(proc,), daemon=True).start()
    return proc


def ensure_tool(name, status_fn, timeout=15.0):
    """Start a companion app if needed and wait for its XML-RPC to answer."""
    if status_fn().get('available'):
        return
    path = find_tool(name)
    if not path:
        raise RuntimeError(f'{name} is not installed (looked in /Applications/Media)')
    spawn_detached([path])
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        time.sleep(0.5)
        if status_fn().get('available'):
            return
    raise RuntimeError(f'{name} was started but its XML-RPC did not answer; enable XML-RPC in {name} settings')


def tools():
    return {k.replace('-', '_'): find_tool(k) is not None for k in APP_PATHS}


def launch_tool(name):
    """Start a companion app (fldigi/flrig) that is installed but not running."""
    if name not in ('fldigi', 'flrig'):
        raise ValueError('Unknown tool')
    path = find_tool(name)
    if not path:
        raise RuntimeError(f'{name} is not installed')
    spawn_detached([path])
    return {'launched': True, 'tool': name, 'path': path}
