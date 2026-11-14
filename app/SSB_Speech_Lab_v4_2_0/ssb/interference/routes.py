"""Front-end worklet and the solar-comb tracker asset."""
from __future__ import annotations

from pathlib import Path

from ssb import config
from ssb.support.router import ROUTER

HERE = Path(__file__).resolve().parent

ROUTER.asset('/front_end_worklet.js', config.WORKLET_DIR / 'front_end_worklet.js')
ROUTER.asset('/solar_comb.js', HERE / 'solar_comb.js')
