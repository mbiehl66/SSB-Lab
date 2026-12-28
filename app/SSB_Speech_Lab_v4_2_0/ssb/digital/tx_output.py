"""Fail-closed radio USB TX output selection.

An explicitly keyed transmit cannot be sent to the Mac's speakers, a
loopback driver such as BlackHole, or an arbitrarily specified device.
"""
from __future__ import annotations

import re

_RADIO_OUTPUT = re.compile(r'IC[- ]?7300|USB\s+Audio\s+CODEC|USB PnP', re.I)


def preferred_tx_output(sd=None):
    if sd is None:
        import sounddevice as sd
    devices = sd.query_devices()
    candidates = [
        i for i, d in enumerate(devices)
        if int(d.get('max_output_channels', 0)) >= 1
        and _RADIO_OUTPUT.search(str(d.get('name', '')))
    ]
    if len(candidates) == 1:
        return candidates[0]
    if len(candidates) > 1:
        paired = [i for i in candidates
                  if int(devices[i].get('max_input_channels', 0)) >= 1]
        if len(paired) == 1:
            return paired[0]
        defaults = getattr(getattr(sd, 'default', None), 'device', None)
        try:
            output = int(defaults[1])
        except (IndexError, TypeError, ValueError):
            output = -1
        if output in candidates:
            return output
        raise RuntimeError(
            'Multiple radio USB audio outputs found; select the IC-7300 '
            'as the system default audio output or disconnect other USB radios')
    raise RuntimeError(
        'No IC-7300/USB Audio CODEC transmit output detected. '
        'Connect the radio USB interface before transmitting')
