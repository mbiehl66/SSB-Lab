"""Native pydigi-derived PSK31/63 and experimental QPSK31/63 receivers.

All receive DSP is stateful per session. Upstream pydigi's unsafe AFC is
disabled. QPSK frequency tracking remains an explicit, experimental opt-in.
"""
from __future__ import annotations

PSK_VARIANTS = ('psk31', 'psk63', 'qpsk31', 'qpsk63')
PSK_MODE_LABELS = {
    'psk': 'PSK (BPSK / QPSK · 31 / 63)',
    'psk31': 'BPSK31 (built in)',
    'psk63': 'BPSK63 (built in)',
    'qpsk31': 'QPSK31 (experimental)',
    'qpsk63': 'QPSK63 (experimental)',
}
# Legacy field retained as metadata only. These variants use native RX.
PSK_FLDIGI_NAMES = {'psk31':'BPSK31','psk63':'BPSK63',
                    'qpsk31':'QPSK31','qpsk63':'QPSK63'}


def psk_receiver(mode, tone_hz=1000.0, reverse=False, qpsk_tracking=False,
                 filter_profile=None):
    """Factory for uninterrupted 48 kHz AF streams, with AFC disabled."""
    if mode not in PSK_VARIANTS:
        raise ValueError('Unknown PSK variant: ' + str(mode))
    from pydigi_vendor.streaming import StreamingPSK
    is_qpsk = mode.startswith('qpsk')
    speed = 63 if mode.endswith('63') else 31
    if filter_profile is None:
        filter_profile = 'baseline' if is_qpsk else 'kaiser055'
    if qpsk_tracking:
        if filter_profile != 'baseline':
            raise ValueError('QPSK tracking uses the original QPSK receiver filter')
        if not is_qpsk:
            raise ValueError('Frequency tracking requires QPSK')
        from pydigi_vendor.qpsk_tracking import StreamingQPSKTracker
        return StreamingQPSKTracker(tone_hz=tone_hz, speed=speed,
                                    reverse=bool(reverse))
    return StreamingPSK(
        tone_hz=tone_hz,
        modulation='qpsk' if is_qpsk else 'bpsk',
        speed=speed,
        reverse=bool(reverse),
        filter_profile=filter_profile,
    )
