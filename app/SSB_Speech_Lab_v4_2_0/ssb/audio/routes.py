"""Output-worklet asset. This branch has no server-side live capture."""
from __future__ import annotations

from ssb import config
from ssb.support.router import ROUTER

ROUTER.asset('/output_worklet.js', config.WORKLET_DIR / 'output_worklet.js')
