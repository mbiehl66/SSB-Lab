"""Paths, environment switches and the settings file shared by all packages.

Bottom of the import graph: this module imports no package. Feature packages
read their persisted options here so no package needs another's private state.
"""
from __future__ import annotations

import json
import os
import threading
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent.parent
APP_VERSION = (APP_DIR / 'VERSION').read_text().strip()


def release_info():
    """Read managed release identity; source checkouts need no manifest."""
    try:
        m = json.loads((APP_DIR / 'RELEASE.json').read_text())
        return {'release_build': m.get('build'), 'release_commit': m.get('commit')}
    except (OSError, ValueError, AttributeError):
        return {'release_build': None, 'release_commit': None}

INTERFACE_DIR = Path(__file__).resolve().parent / 'interface'
WORKLET_DIR = APP_DIR / 'worklets'

USER_DATA = Path(os.environ.get('SSB_LAB_DATA_DIR', str(Path.home() / 'Music' / 'SSB Speech Lab')))
UPLOAD_DIR = USER_DATA / 'Imports'
CAPTURE_DIR = Path(os.environ.get('SSB_LAB_CAPTURE_DIR', str(Path.home() / 'Downloads')))
RESULTS_DIR = USER_DATA / 'Processed Audio'
for _directory in (USER_DATA, UPLOAD_DIR, CAPTURE_DIR, RESULTS_DIR):
    _directory.mkdir(parents=True, exist_ok=True)

SETTINGS_FILE = USER_DATA / 'settings.json'

# The LAN listener starts with the app by default; set SSB_LAB_LAN=0 to keep it
# off until the Network button is pressed. It is a separate listener; the
# loopback listener stays plain HTTP so the desktop browser keeps working
# without installing a certificate.
LAN_ENABLED = str(os.environ.get('SSB_LAB_LAN', '1')).strip().lower() not in ('0', 'false', 'no', 'off')
TLS_ENABLED = str(os.environ.get('SSB_LAB_TLS', '')).strip().lower() in ('1', 'true', 'yes', 'on')
LAN_PORT = int(os.environ.get('SSB_LAB_LAN_PORT', '50030'))

SETTINGS_LOCK = threading.Lock()
IF_CARRIER_RANGE = (8000.0, 15500.0)


def ui_build():
    """Newest browser source (mtime). Stale pages must not own the bridge.

    Covers scripts and worklets too, so an open page reloads after any change
    to a noise filter, not only after a change to the page itself.
    """
    newest = 0
    for folder in (APP_DIR / 'ssb', WORKLET_DIR):
        for path in folder.rglob('*'):
            if path.suffix in ('.html', '.css', '.js'):
                try:
                    newest = max(newest, int(path.stat().st_mtime))
                except OSError:
                    continue
    return newest


def load_settings():
    try:
        return json.loads(SETTINGS_FILE.read_text())
    except Exception:
        return {}


def save_settings(patch):
    with SETTINGS_LOCK:
        data = load_settings()
        data.update(patch)
        try:
            SETTINGS_FILE.write_text(json.dumps(data, indent=2))
        except Exception:
            pass
        return data


def setting(name, default=None):
    return load_settings().get(name, default)


def if_carrier():
    """Persisted real-IF centre frequency; shared by import and radio demod."""
    try:
        hz = float(setting('if_carrier', 12000.0))
    except (TypeError, ValueError):
        hz = 12000.0
    low, high = IF_CARRIER_RANGE
    return min(high, max(low, hz))


def if_carrier_manual():
    """True when the operator set the carrier by hand instead of auto-tracking it."""
    return bool(setting('if_carrier_manual', False))


def set_if_carrier(hz, manual=True):
    hz = float(hz)
    low, high = IF_CARRIER_RANGE
    if not low <= hz <= high:
        raise ValueError('IF carrier must be between 8000 and 15500 Hz')
    save_settings({'if_carrier': hz, 'if_carrier_manual': bool(manual)})
    return hz
