"""Public radio-control contract for non-radio feature packages.

CI-V and flrig share a serial interface. The ownership guard stays within
the radio package, not in the digital decoder or UI.
"""
from __future__ import annotations

from . import flrig
from .ic7300 import civ
from ssb.support.tools import ensure_tool


def can_start_flrig():
    return not civ.STARTED.is_set()


def ensure_flrig(timeout=8.0):
    if can_start_flrig():
        return ensure_tool('flrig', flrig.FLRIG.status, timeout=timeout)
    return None


def ptt_controller():
    """PTT-compatible controller to inject into a digital transmitter."""
    return flrig.FLRIG


def ptt_status():
    return flrig.FLRIG.status()


def set_ptt(on):
    return flrig.FLRIG.key(bool(on))
