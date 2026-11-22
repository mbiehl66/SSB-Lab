"""Offline processing job and the conventional self-test."""
from __future__ import annotations

import traceback
from datetime import datetime
from threading import Thread

import numpy as np

from ssb import config
from ssb.audio.service import recording_status
from ssb.support.router import ROUTER
from ssb.suppression.cf import engine
from ssb.suppression.cf import service as jobs


@ROUTER.post('/api/process')
def process(self, u):
    o = self._read_json()
    cfg = engine.Settings.from_json(o)
    out = config.RESULTS_DIR / datetime.now().strftime('%Y-%m-%d_%H-%M-%S_%f')
    src = jobs.begin_processing(out, recording_active=recording_status()['active'])

    def worker():
        try:
            result = engine.run(src, out, cfg, jobs.set_progress)
            result['run_id'] = out.name
            jobs.finish_processing(result=result)
        except Exception as e:
            traceback.print_exc()
            jobs.finish_processing(error=e)

    Thread(target=worker, daemon=True).start()
    return self._respond_json({'started': True})


@ROUTER.get('/api/selftest')
def selftest(self, u):
    # Test the offline noise suppression mathematically, without using a radio
    # recording or producing an audible effect.
    from ssb.suppression.cf.dsp import PROC_FS, stft_process
    rng = np.random.default_rng(2026)
    x = rng.normal(0, 0.10, PROC_FS * 2).astype(np.float32)
    y, details = stft_process(x, PROC_FS, 0.0, 1.0, 2048, 14.0, 8.0, 0)
    rx = float(np.sqrt(np.mean(x.astype(np.float64) ** 2)))
    ry = float(np.sqrt(np.mean(y.astype(np.float64) ** 2)))
    attenuation_db = float(20 * np.log10(max(rx, 1e-12) / max(ry, 1e-12)))
    return self._respond_json({'test': '2 s synthetic broadband noise',
                               'noise_reduction': 100,
                               'attenuation_db': round(attenuation_db, 2),
                               'pass': attenuation_db > 1.0,
                               'interpretation': 'Algorithm changes synthetic noise; this does NOT establish SSB intelligibility improvement.'})


ROUTER.asset('/live_worklet.js', config.WORKLET_DIR / 'live_worklet.js')
