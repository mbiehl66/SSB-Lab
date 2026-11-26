"""Corrected 45.45-baud, 170-Hz US-TTY RTTY receive interface."""
from __future__ import annotations

RTTY_MODE_LABELS = {'rtty': 'RTTY 45.45 / 170 Hz (built in)'}
RTTY_FLDIGI_NAMES = {'rtty': 'RTTY'}


def rtty_receiver(tone_hz=1000.0):
    from pydigi_vendor.rtty_streaming import StreamingRTTY
    return StreamingRTTY(tone_hz=tone_hz, use_ita2=False)
