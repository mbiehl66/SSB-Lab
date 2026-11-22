"""Public recording-service contract for other feature packages.

The HTTP upload/conversion implementation owns RECORDER. Clients depend on
these operations rather than importing its mutable singleton.
"""
from __future__ import annotations

from .state import RECORDER


def recording_status():
    return RECORDER.status()


def stop_recording():
    return RECORDER.stop()


def recording_devices(force=False):
    return RECORDER.devices(force=force)
