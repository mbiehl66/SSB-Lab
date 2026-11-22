"""RTTY external decoder profile.

RTTY is currently decoded by fldigi, not by an in-app demodulator.
This module owns its mode metadata for future native implementations.
"""
RTTY_MODE_LABELS = {'rtty': 'RTTY'}
RTTY_FLDIGI_NAMES = dict(RTTY_MODE_LABELS)
