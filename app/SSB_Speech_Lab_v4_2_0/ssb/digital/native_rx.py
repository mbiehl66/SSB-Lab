"""Native streaming PSK and RTTY receiver lifecycle.

The session owns audio threads/queues. This module owns modem construction,
stateful sample processing and output conversion, independent of HTTP and UI.
"""
from __future__ import annotations

from .psk import PSK_VARIANTS, psk_receiver
from .rtty import rtty_receiver

NATIVE_RX_MODES = (*PSK_VARIANTS, 'rtty')


def build_receiver(mode, tone_hz=1000.0, reverse=False, qpsk_tracking=False):
    if mode in PSK_VARIANTS:
        return psk_receiver(mode, tone_hz, reverse, qpsk_tracking=qpsk_tracking)
    if mode == 'rtty':
        if qpsk_tracking:
            raise ValueError('QPSK tracking requires QPSK')
        return rtty_receiver(tone_hz)
    raise ValueError('Unsupported native receive mode: ' + str(mode))


def decode_block(receiver, block):
    """One decoder instance must handle every block of a continuous stream."""
    return receiver.process(block)
