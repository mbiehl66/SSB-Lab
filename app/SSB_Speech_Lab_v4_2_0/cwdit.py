"""Optional multi-channel CW decoder backed by the cw-dit binary.

The binary scans the passband, tracks several keyed tones at once and prints
one line per channel. This wrapper turns that output into per-stream text so
the UI can show each operator on its own line.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

LINE = re.compile(r'^\[\s*(\d+)\s*Hz(?:,\s*([\d.]+)\s*WPM)?\]\s*(?:\(full\)\s*)?(.*)$')


def binary():
    env = os.environ.get('CWDIT_BIN')
    if env and Path(env).is_file():
        return env
    found = shutil.which('cwdit')
    if found:
        return found
    for cand in (
        '/tmp/cw-dit/target/release/cwdit',
        str(Path.home() / 'cw-dit/target/release/cwdit'),
        str(Path(__file__).resolve().parent / 'bin' / 'cwdit'),
    ):
        if Path(cand).is_file():
            return cand
    return None


def available():
    return binary() is not None


def decode(path, wpm=20, timeout=600):
    """Return [{'hz': int, 'wpm': float|None, 'text': str}] newest first."""
    exe = binary()
    if not exe:
        raise RuntimeError('cw-dit is not installed')
    cmd = [exe, str(path), '--scan', '--wpm', str(float(wpm))]
    done = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          text=True, timeout=timeout, check=False)
    streams = {}
    order = []
    for raw in done.stdout.splitlines():
        m = LINE.match(raw.strip())
        if not m:
            continue
        hz = int(m.group(1))
        rate = float(m.group(2)) if m.group(2) else None
        text = m.group(3).strip()
        if not text:
            continue
        if hz not in streams:
            streams[hz] = {'hz': hz, 'wpm': rate, 'text': text}
            order.append(hz)
        else:
            # Incremental lines are suffixes of the final "(full)" output;
            # keep the longest text per channel.
            if len(text) > len(streams[hz]['text']):
                streams[hz]['text'] = text
            if rate:
                streams[hz]['wpm'] = rate
    return [streams[hz] for hz in order]
