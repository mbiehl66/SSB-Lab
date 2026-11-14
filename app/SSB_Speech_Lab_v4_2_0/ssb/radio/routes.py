"""IC-7300 IF demodulator asset."""
from __future__ import annotations

from pathlib import Path

from ssb.support.router import ROUTER

ROUTER.asset('/if_demod_worklet.js', Path(__file__).resolve().parent / 'ic7300' / 'if_demod_worklet.js')
