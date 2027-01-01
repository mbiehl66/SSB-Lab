# SPDX-License-Identifier: GPL-3.0-or-later
"""Construct one stateful 48 kHz receiver for an RTTY or PSK mode."""
from __future__ import annotations


def build(mode, tone_hz, reverse=False, qpsk_tracking=False):
    if mode == 'rtty':
        from pydigi_vendor.rtty_streaming import StreamingRTTY
        return StreamingRTTY(tone_hz=tone_hz, use_ita2=False)
    if mode == 'rtty_pair':
        from rtty_pair_frame import PairFrameRTTY
        return PairFrameRTTY(tone_hz=tone_hz)
    if mode == 'rtty_selective':
        from rtty_selective import SelectiveRttyStream
        return SelectiveRttyStream(tone_hz=tone_hz)
    if mode == 'rtty_locked':
        from rtty_contest import ContestRttyStream
        return ContestRttyStream(tone_hz=tone_hz)
    if mode not in ('psk31', 'psk63', 'qpsk31', 'qpsk63'):
        raise ValueError('Unknown mode: ' + str(mode))
    is_qpsk = mode.startswith('qpsk')
    speed = 63 if mode.endswith('63') else 31
    if qpsk_tracking:
        if not is_qpsk:
            raise ValueError('Frequency tracking requires QPSK')
        from pydigi_vendor.qpsk_tracking import StreamingQPSKTracker
        return StreamingQPSKTracker(tone_hz=tone_hz, speed=speed, reverse=bool(reverse))
    from pydigi_vendor.streaming import StreamingPSK
    return StreamingPSK(tone_hz=tone_hz, modulation='qpsk' if is_qpsk else 'bpsk',
                        speed=speed, reverse=bool(reverse),
                        filter_profile='baseline' if is_qpsk else 'kaiser055')
