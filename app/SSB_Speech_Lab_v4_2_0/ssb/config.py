"""Paths shared by all packages.

Bottom of the import graph: this module imports no package.
"""
from __future__ import annotations

import os
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent.parent
INTERFACE_DIR = Path(__file__).resolve().parent / 'interface'
WORKLET_DIR = APP_DIR / 'worklets'

USER_DATA = Path(os.environ.get('SSB_LAB_DATA_DIR', str(Path.home() / 'Music' / 'SSB Speech Lab')))
UPLOAD_DIR = USER_DATA / 'Imports'
CAPTURE_DIR = USER_DATA / 'Radio Recordings'
RESULTS_DIR = USER_DATA / 'Processed Audio'
for _directory in (USER_DATA, UPLOAD_DIR, CAPTURE_DIR, RESULTS_DIR):
    _directory.mkdir(parents=True, exist_ok=True)
