"""Public interface for IF/AF recording identification and demodulation.

The algorithm remains in the IC-7300 package. Audio conversion clients import
this facade rather than reaching into a radio's implementation internals.
"""
from __future__ import annotations

from .ic7300.if_auto import demodulate_if_48k_to_16k, identify_wav
