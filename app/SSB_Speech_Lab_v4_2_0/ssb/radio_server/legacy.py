"""Persistent Node adapter for the unchanged browser DSP algorithms."""
import base64
from .node_ipc import NodeIPC
from .async_tracking import AsyncTracking
import numpy as np
from .tracker_spectrum import FurnaceSpectrum, SolarSpectrum, AutoNotchSpectrum

class LegacyDSP:
    def __init__(self, engine, contest, config=None):
        self.engine = engine
        config = config or {}
        params = dict(config.get('params', {}))
        if contest:
            params.update(blanker_mode='classic', low_latency=True)
        else:
            params['low_latency'] = False
        if engine == 'front':
            params.setdefault('enable_blanker', True)
        if engine == 'conventional':
            params.setdefault('fast_path', False)
        furnace, solar, auto = (config.get(k, False) for k in ('furnace', 'solar', 'auto_notch'))
        if any(type(v) is not bool for v in (furnace, solar, auto)):
            raise ValueError('Tracker switches must be boolean')
        if auto and (furnace or solar):
            raise ValueError('Automatic single-tone tracking is exclusive with comb tracking')
        if (furnace or solar or auto) and (config.get('notches') or params.get('notch_manual') or not params.get('enable_notch', True)):
            raise ValueError('Tracking requires enabled notches and no manual/static notch list')
        floor = config.get('furnace_floor', 800)
        if floor not in (120, 200, 800):
            raise ValueError('furnace_floor must be 120, 200 or 800 Hz')
        margin = config.get('solar_margin', 0)
        if type(margin) not in (int, float) or not 0 <= margin <= 20:
            raise ValueError('solar_margin must be 0–20 Hz')
        self.signal_mode = config.get('signal_mode', 'ssb')
        if self.signal_mode not in ('ssb', 'digital'):
            raise ValueError('signal_mode must be ssb or digital')
        self.applied_signal_mode = self.signal_mode
        self.active_notches = 0
        self.config = dict(config, params=params, furnace=furnace, furnace_floor=floor,
                           solar=solar, solar_margin=margin, auto_notch=auto)
        self.spectra = {k: cls() for k, cls, on in [('furnace', FurnaceSpectrum, furnace),
                         ('solar', SolarSpectrum, solar), ('auto', AutoNotchSpectrum, auto)] if on}
        self.tracker_status = None
        self.delay_ms = (1024 if contest else 2048)/48 if engine == 'conventional' and not params['fast_path'] else 0
        if params.get('blanker_mode') == 'v3' and params.get('enable_blanker', True) and not params.get('fast_path', False):
            self.delay_ms += 12
        async_tracking = config.get('async_tracking', False)
        if type(async_tracking) is not bool:
            raise ValueError('async_tracking must be boolean')
        self.analysis = None
        self.analysis_version = -1
        self.ipc = NodeIPC('legacy_worker.js', engine)
        try:
            self.request({'op':'init', 'config':self.config})
            if async_tracking and self.spectra:
                self.analysis = AsyncTracking(self.config)
        except BaseException:
            self.close()
            raise

    def request(self, message):
        return self.ipc.request(message)

    def set_signal_mode(self, mode):
        if mode not in ('ssb', 'digital'):
            raise ValueError('signal_mode must be ssb or digital')
        self.signal_mode = mode

    def process(self, samples):
        mode = self.signal_mode
        if mode != self.applied_signal_mode:
            if self.analysis is not None:
                self.analysis.reset()
                self.analysis_version = -1
            for spec in self.spectra.values(): spec.reset()
            self.tracker_status = None
        message = {'op':'audio','pcm':base64.b64encode(samples.astype('<f4',copy=False).tobytes()).decode()}
        message['signal_mode'] = mode
        if mode == 'ssb' and self.analysis is not None:
            self.analysis.submit(samples)
            version, result = self.analysis.snapshot()
            if version != self.analysis_version:
                message['tracker_update'] = result
                self.analysis_version = version
        elif mode == 'ssb' and self.spectra:
            message['scans'] = sorted([[at, kind, db] for kind, spec in self.spectra.items()
                                       for at, db in spec.scans(samples)], key=lambda x: x[0])
        data = self.request(message)
        self.tracker_status = data.get('tracker')
        self.active_notches = data['active_notches']
        self.applied_signal_mode = mode
        y = np.frombuffer(base64.b64decode(data['pcm'],validate=True),dtype='<f4')
        if y.shape != samples.shape or not np.isfinite(y).all():
            raise RuntimeError('Invalid DSP output')
        return y

    def reset(self):
        if self.analysis is not None:
            self.analysis.reset()
            self.analysis_version = -1
        self.request({'op':'reset'})
        for spec in self.spectra.values(): spec.reset()
        self.tracker_status = None
        self.active_notches = 0

    def close(self):
        try:
            if self.analysis is not None:self.analysis.close()
        finally:self.ipc.close()

from threading import Lock
from .filters import Pipeline, AFFilters

class LockedFilters(AFFilters):
    def __init__(self):
        self.lock = Lock()
        super().__init__()
    def configure(self, settings):
        with self.lock: super().configure(settings)
    def process(self, x):
        with self.lock: return super().process(x)

class LegacyPipeline(Pipeline):
    def __init__(self, receiver, engine, contest, config=None):
        self.receiver, self.mode = receiver, receiver.mode
        self.filters = LockedFilters()
        self.legacy = LegacyDSP(engine, contest, dict({'async_tracking': True}, **(config or {})))
    def process(self, samples):
        return self.filters.process(self.legacy.process(self.receiver.process(samples)))
    def reset(self):
        self.receiver.reset()
        self.legacy.reset()
        with self.filters.lock: self.filters.reset()
    def close(self):
        self.legacy.close()
