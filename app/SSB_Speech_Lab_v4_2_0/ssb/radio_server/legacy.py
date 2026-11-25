"""Persistent Node adapter for the unchanged browser DSP algorithms."""
import base64
from .node_ipc import NodeIPC
from .async_tracking import AsyncTracking
import numpy as np
from .tracker_spectrum import FurnaceSpectrum, solar_spectrum_class, AutoNotchSpectrum

class LegacyDSP:
    def __init__(self, engine, contest, config=None):
        self.engine = engine
        if engine not in ('front','conventional','dpdfnet'):
            raise ValueError('Unknown DSP engine')
        config = config or {}
        self.qso_bridge = None
        qso = config.get('qso')
        if qso is not None and (contest or not isinstance(qso,dict) or config.get('vad') is not None or config.get('reference_buffer_ms') is not None):
            raise ValueError('QSO requires Normal mode, independent evidence and no virtual startup clock')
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
        solar_profile = config.get('solar_profile', 'baseline')
        if solar_profile not in ('baseline','fast60'):
            raise ValueError('solar_profile must be baseline or fast60')
        margin = config.get('solar_margin', 0)
        if type(margin) not in (int, float) or not 0 <= margin <= 20:
            raise ValueError('solar_margin must be 0–20 Hz')
        self.signal_mode = config.get('signal_mode', 'ssb')
        if self.signal_mode not in ('ssb', 'digital'):
            raise ValueError('signal_mode must be ssb or digital')
        self.applied_signal_mode = self.signal_mode
        self.active_notches = 0
        output = config.get('output', {} if engine=='dpdfnet' or config.get('vad') is not None or qso is not None else None)
        if output is not None and not isinstance(output, dict):
            raise ValueError('output must be a settings object or null')
        vad_config = config.get('vad')
        if vad_config is not None and (not isinstance(vad_config, dict) or output is None):
            raise ValueError('VAD requires an output settings object')
        if qso is not None and output is None:
            raise ValueError('QSO requires an output stage')
        if engine=='dpdfnet' and output is None:
            raise ValueError('DPDF requires output peak protection')
        from .dpdf import packet_size, validate_schedule
        neural_packet_samples = packet_size(config)
        buffer_ms = config.get('dpdf_buffer_ms',30 if contest else 50)
        if engine=='dpdfnet': validate_schedule(config, contest, 1)
        lag = config.get('dpdf_lag_samples')
        if lag is not None and (type(lag) is not int or not 0<=lag<=4080):
            raise ValueError('dpdf_lag_samples must be 0–4080 or null')
        # Experimental startup-state matching. Restrict to the tested scope;
        # asynchronous analysis and changing final cutoffs need separate tests.
        reference_buffer = config.get('reference_buffer_ms')
        if reference_buffer is not None:
            if (engine != 'dpdfnet' or type(reference_buffer) is not int
                    or not buffer_ms <= reference_buffer <= 150 or lag is None
                    or vad_config is not None or furnace or solar or auto
                    or params.get('band_low',250)!=250 or params.get('band_high',2950)!=2950
                    or output.get('finalBandLow',250)!=250 or output.get('finalBandHigh',2950)!=2950):
                raise ValueError('Experimental reference_buffer_ms requires DPDF, fixed lag/default band and no VAD or trackers')
        self.config = dict(config, params=params, output=output, dpdf_buffer_ms=buffer_ms, dpdf_packet_ms=neural_packet_samples//48,
                           dpdf_lag_samples=lag, furnace=furnace, furnace_floor=floor,
                           solar=solar, solar_margin=margin, solar_profile=solar_profile, auto_notch=auto)
        self.spectra = {k: cls() for k, cls, on in [('furnace', FurnaceSpectrum, furnace),
                         ('solar', solar_spectrum_class(self.config), solar), ('auto', AutoNotchSpectrum, auto)] if on}
        self.tracker_status = None
        self.delay_ms = (1024 if contest else 2048)/48 if engine == 'conventional' and not params['fast_path'] else 0
        if engine=='dpdfnet': self.delay_ms = buffer_ms
        if params.get('blanker_mode') == 'v3' and params.get('enable_blanker', True) and (config.get('separate_front') or not params.get('fast_path', False)):
            self.delay_ms += 12
        async_tracking = config.get('async_tracking', False)
        if type(async_tracking) is not bool:
            raise ValueError('async_tracking must be boolean')
        self.analysis = None
        self.analysis_version = -1
        self.dpdf = self.vad = None
        self.results = []
        self.vad_version = -1
        self.monitor = self.output_meter = None
        self.ipc = NodeIPC('legacy_worker.js', engine)
        try:
            if qso is not None:
                from .qso_bridge import QsoBridge
                self.qso_bridge = QsoBridge(qso)
                self.delay_ms += 1300
            if engine=='dpdfnet':
                from .dpdf import DpdfPackets
                self.dpdf = DpdfPackets(config)
            if vad_config is not None:
                from .vad import VadAnalysis
                self.vad = VadAnalysis(vad_config)
            self.request({'op':'init', 'config':self.config})
            if async_tracking and self.spectra:
                self.analysis = AsyncTracking(self.config)
        except BaseException:
            self.close()
            raise

    def request(self, message):
        qso = getattr(self, 'qso_bridge', None)
        data = self.ipc.request(qso.prepare(message) if qso else message)
        if qso: qso.receive(data)
        return data

    def update_levels(self, cfg):
        self.request(dict(op='levels',nr=cfg['params']['nr'],chain_strength=cfg['params']['chain_strength'],gain=cfg['output']['gain']))
        self.config['params'].update(nr=cfg['params']['nr'],chain_strength=cfg['params']['chain_strength'])
        self.config['output']['gain']=cfg['output']['gain']

    def set_signal_mode(self, mode):
        if mode not in ('ssb', 'digital'):
            raise ValueError('signal_mode must be ssb or digital')
        self.signal_mode = mode

    def process(self, samples):
        mode = self.signal_mode
        if self.dpdf is not None and mode=='ssb' and self.config['dpdf_buffer_ms']*48 < self.dpdf.packet_size+len(samples)-1:
            raise ValueError('DPDF buffer too short for the input block')
        if mode != self.applied_signal_mode:
            if self.analysis is not None:
                self.analysis.reset()
                self.analysis_version = -1
            for spec in self.spectra.values(): spec.reset()
            self.tracker_status = None
            self.results = []
            if self.dpdf is not None: self.dpdf.reset()
            if self.vad is not None: self.vad.reset(); self.vad_version=-1
        message = {'op':'audio','pcm':base64.b64encode(samples.astype('<f4',copy=False).tobytes()).decode()}
        message['signal_mode'] = mode
        if self.dpdf is not None: message['results'] = self.results
        if mode=='ssb' and self.vad is not None:
            version, decision=self.vad.snapshot()
            if version!=self.vad_version:
                message['vad_decision']=decision;self.vad_version=version
        if (mode == 'ssb' or self.config.get('separate_front')) and self.analysis is not None:
            self.analysis.submit(samples)
            version, result = self.analysis.snapshot()
            if version != self.analysis_version:
                message['tracker_update'] = result
                self.analysis_version = version
        elif (mode == 'ssb' or self.config.get('separate_front')) and self.spectra:
            message['scans'] = sorted([[at, kind, db] for kind, spec in self.spectra.items()
                                       for at, db in spec.scans(samples)], key=lambda x: x[0])
        data = self.request(message)
        self.results=[]
        if self.dpdf is not None:
            for chunk in data['chunks']:
                a=np.frombuffer(base64.b64decode(chunk['pcm'],validate=True),dtype='<f4')
                y=self.dpdf.process(a)
                self.results.append(dict(start=chunk['start'],pcm=base64.b64encode(y.tobytes()).decode()))
        if self.vad is not None and mode=='ssb':
            for frame in data['vad_frames']:
                self.vad.submit(np.frombuffer(base64.b64decode(frame,validate=True),dtype='<f4'))
        self.monitor, self.output_meter = data['monitor'], data['output_meter']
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
        self.results=[]
        if self.dpdf is not None:self.dpdf.reset()
        if self.vad is not None:self.vad.reset();self.vad_version=-1
        self.request({'op':'reset','signal_mode':self.signal_mode})
        self.applied_signal_mode=self.signal_mode
        for spec in self.spectra.values(): spec.reset()
        self.tracker_status = None
        self.active_notches = 0
        self.monitor = self.output_meter = None

    def close(self):
        try:
            if self.qso_bridge is not None: self.qso_bridge.close()
        finally:
            self._close_legacy()

    def _close_legacy(self):
        try:
            if self.analysis is not None:self.analysis.close()
        finally:
            try:
                if self.vad is not None:self.vad.close()
            finally:
                try:
                    if self.dpdf is not None:self.dpdf.close()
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
        cfg=dict({'async_tracking': True}, **(config or {}))
        if type(cfg.get('scheduled_neural',False)) is not bool:raise ValueError('scheduled_neural must be boolean')
        if cfg.get('scheduled_neural',False):
            from .scheduled_neural import ScheduledNeural
            self.legacy=ScheduledNeural(engine,contest,cfg)
        else:self.legacy=LegacyDSP(engine,contest,cfg)
    def process(self, samples):
        return self.process_demodulated(self.receiver.process(samples))
    def process_demodulated(self, samples):
        """Apply migrated DSP to AF already returned by the shared receiver."""
        return self.filters.process(self.legacy.process(samples))
    def reset(self):
        self.receiver.reset()
        self.legacy.reset()
        with self.filters.lock: self.filters.reset()
    def close(self):
        self.legacy.close()
