"""Front-end worklet and the comb-tracker assets."""
from __future__ import annotations

from pathlib import Path

from ssb import config
from ssb.support.router import ROUTER

HERE = Path(__file__).resolve().parent

ROUTER.asset('/front_end_worklet.js', config.WORKLET_DIR / 'front_end_worklet.js')
ROUTER.asset('/solar_comb.js', HERE / 'solar_comb.js')
ROUTER.asset('/furnace_comb.js', HERE / 'furnace_comb.js')
