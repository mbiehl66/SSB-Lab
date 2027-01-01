"""Discovery and lifetime control of external GUI applications.

Shared by the radio (flrig) and digital (fldigi, WSJT-X, JS8Call) packages.
"""
from __future__ import annotations

import re
import shutil
import subprocess
import threading
import time
from pathlib import Path

APP_FOLDERS = (Path('/Applications/Media'), Path('/Applications'), Path.home() / 'Applications')
NOT_FOUND = 'is not installed (looked in Applications and Applications/Media)'

# Command name -> macOS bundle pattern and program names inside the bundle.
TOOLS = {
    'fldigi': ('fldigi*.app', ('fldigi',)),
    'flrig': ('flrig*.app', ('flrig',)),
    'multimon-ng': (None, ()),
    'wsjtx': ('[Ww][Ss][Jj][Tt]*.app', ('wsjtx',)),
    'js8call': ('[Jj][Ss]8[Cc][Aa][Ll][Ll]*.app', ('js8call', 'JS8Call')),
}


def _version(path):
    return [int(n) for n in re.findall(r'\d+', path.stem)]


def find_tool(name):
    """Find a program on PATH, else its newest bundle in the first folder that has one."""
    found = shutil.which(name)
    if found:
        return found
    pattern, programs = TOOLS.get(name, (None, ()))
    if name == 'multimon-ng' and Path('/opt/homebrew/bin/multimon-ng').is_file():
        return '/opt/homebrew/bin/multimon-ng'
    if pattern:
        for folder in APP_FOLDERS:
            for bundle in sorted(folder.glob(pattern), key=_version, reverse=True):
                for program in programs:
                    path = bundle / 'Contents/MacOS' / program
                    if path.is_file():
                        return str(path)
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
        raise RuntimeError(f'{name} {NOT_FOUND}')
    spawn_detached([path])
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        time.sleep(0.5)
        if status_fn().get('available'):
            return
    raise RuntimeError(f'{name} was started but its XML-RPC did not answer; enable XML-RPC in {name} settings')


def tools():
    return {k.replace('-', '_'): find_tool(k) is not None for k in TOOLS}


def launch_tool(name):
    """Start a companion app (fldigi/flrig) that is installed but not running."""
    if name not in ('fldigi', 'flrig'):
        raise ValueError('Unknown tool')
    path = find_tool(name)
    if not path:
        raise RuntimeError(f'{name} is not installed')
    spawn_detached([path])
    return {'launched': True, 'tool': name, 'path': path}
