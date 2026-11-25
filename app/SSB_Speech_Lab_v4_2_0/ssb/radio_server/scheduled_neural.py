"""Opt-in DPDF/VAD scheduler. Fixed sample clocks, bounded async inference.

Fixed alignment; interference trackers use the independent analysis worker.
Virtual startup compensation with active trackers remains unsupported.
"""
from collections import deque
from types import SimpleNamespace
import base64
import numpy as np
from .legacy import LegacyDSP
from .ordered_worker import OrderedWorker
from .recovery import RecoveringWorker
from .gap_inference import GapInference
from .vad import VadAnalysis


def encode(x):return base64.b64encode(x.astype('<f4',copy=False).tobytes()).decode()
def decode(s):return np.frombuffer(base64.b64decode(s,validate=True),dtype='<f4')


class ScheduledNeural(LegacyDSP):
    def __init__(self, engine, contest, config):
        self.neural_worker=self.vad_worker=None
        self.gap_inference=None
        self.vad_model=None
        self.vad_due=deque();self.vad_ready={};self.cursor=0;self.scheduler_monitor=None
        self.vad_applied=self.vad_missed=self.vad_late=self.neural_rejected=0
        cfg=dict(config);vad=cfg.pop('vad',None)
        if cfg.get('qso') is not None and vad is not None:
            raise ValueError('QSO replaces legacy VAD')
        if engine!='dpdfnet' or cfg.get('dpdf_lag_samples') is None:
            raise ValueError('Scheduled neural requires DPDF and fixed lag')
        tracking=any(cfg.get(k) for k in ('furnace','solar','auto_notch'))
        if tracking:
            if cfg.get('async_tracking',True) is not True:
                raise ValueError('Scheduled neural requires asynchronous tracking')
            cfg['async_tracking']=True
            reference=cfg.get('reference_buffer_ms')
            actual=cfg.get('dpdf_buffer_ms',30 if contest else 50)
            if reference is not None and (type(reference) is not int or reference!=actual):
                raise ValueError('Active trackers require equal reference and actual buffers, or no reference buffer')
            # Equal buffers have zero virtual startup compensation. Preserve
            # the inherited guard against nonzero compensation with tracking.
            cfg.pop('reference_buffer_ms',None)
        if type(cfg.get('scheduled_neural',True)) is not bool:raise ValueError('scheduled_neural must be boolean')
        if cfg.get('dpdf_packet_ms',20)!=10:raise ValueError('Scheduled neural requires 10 ms packets')
        if vad is not None and (not isinstance(vad,dict) or vad.get('mode')!='cnn_gru'):
            raise ValueError('Scheduled VAD supports CNN-GRU only')
        recover=cfg.get('recover_inference',False)
        if type(recover) is not bool:raise ValueError('recover_inference must be boolean')
        capacity=cfg.get('dpdf_state_queue_packets',8)
        if type(capacity) is not int or not 8<=capacity<=32:raise ValueError('DPDF state queue must contain 8–32 packets')
        warmup=cfg.get('dpdf_restart_warmup_ms',1200)
        if type(warmup) is not int or not 100<=warmup<=2000 or warmup%10:raise ValueError('DPDF restart warmup must be 100–2000 ms in 10 ms steps')
        gap_policy=cfg.get('dpdf_gap_policy','reset')
        if gap_policy not in ('reset','contiguous','stride3','stride4'):
            raise ValueError('Invalid DPDF gap policy')
        if gap_policy!='reset' and not recover:
            raise ValueError('DPDF gap policy requires recover_inference')
        delay=cfg.get('vad_control_ms',20)
        if type(delay) is not int or not 10<=delay<=80:raise ValueError('VAD control delay must be 10–80 ms')
        self.control_samples=delay*48
        super().__init__(engine,contest,cfg)
        try:
            self.config['vad']=vad;self.config['clocked_vad']=True
            self.extra=(self.config.get('reference_buffer_ms',self.config['dpdf_buffer_ms'])-self.config['dpdf_buffer_ms'])*48
            if gap_policy!='reset':
                self.gap_inference=GapInference(self.dpdf,lag_samples=cfg['dpdf_lag_samples'],restart_warmup_ms=warmup)
                self.neural_worker=OrderedWorker(self.gap_inference.process,self.gap_inference.reset,self.dpdf.close,
                                                capacity=capacity,name='ssb-dpdf',packet_samples=self.dpdf.packet_size,
                                                shed_stride=int(gap_policy[-1]) if gap_policy.startswith('stride') else 0)
            else:self.neural_worker=OrderedWorker(self.dpdf.process,self.dpdf.reset,self.dpdf.close,capacity=capacity,name='ssb-dpdf')
            if recover:
                # Keep 1.2 s default until post-reset activation is measured.
                self.neural_worker=RecoveringWorker(self.neural_worker,warmup*48)
            if vad is not None:
                def reset_vad():self.vad_model=VadAnalysis.make_model(SimpleNamespace(config=vad,mode='cnn_gru'))
                def infer(x):
                    r=self.vad_model.process(x);return dict(r,speech_fraction=r['speech_state'])
                reset_vad();self.vad_worker=OrderedWorker(infer,reset_vad,capacity=2,name='ssb-clocked-vad')
                if recover:self.vad_worker=RecoveringWorker(self.vad_worker,4800)
            self.request({'op':'init','config':self.config})
        except BaseException:self.close();raise

    def schedule_state(self):
        return dict(neural=self.neural_worker.state(),gap=self.gap_inference.state() if self.gap_inference else None,vad=self.vad_worker.state() if self.vad_worker else None,vad_applied=self.vad_applied,vad_missed=self.vad_missed,vad_late=self.vad_late,neural_rejected=self.neural_rejected,control_ms=self.control_samples/48,cursor=self.cursor,monitor=self.scheduler_monitor)

    def reset(self):
        if self.analysis is not None:self.analysis.reset()
        self.analysis_version=-1;self.tracker_status=None;self.active_notches=0
        self.neural_worker.reset()
        if self.vad_worker:self.vad_worker.reset()
        self.vad_due.clear();self.vad_ready.clear();self.cursor=0
        self.request({'op':'reset','signal_mode':self.signal_mode});self.applied_signal_mode=self.signal_mode
        self.monitor=self.output_meter=self.scheduler_monitor=None

    def process(self,samples):
        if samples.ndim!=1 or len(samples)>1024 or not np.isfinite(samples).all():raise ValueError('Invalid input audio')
        if self.signal_mode!=self.applied_signal_mode:self.reset()
        if self.config['dpdf_buffer_ms']*48<self.dpdf.packet_size+len(samples)-1:raise ValueError('DPDF buffer too short for input block')
        out=[];offset=0;mode=self.signal_mode
        # A snapshot can contain only earlier completed input blocks. Apply
        # it once at the capture boundary, not at every neural/VAD split.
        tracking_update={}
        if mode=='ssb' and self.analysis is not None and len(samples):
            version,result=self.analysis.snapshot()
            if version!=self.analysis_version:
                tracking_update['tracker_update']=result
                self.analysis_version=version
        while offset<len(samples):
            virtual=self.cursor+self.extra;stop=len(samples)
            msg=dict(op='audio',signal_mode=mode,results=[])
            if mode=='ssb':
                if offset==0:msg.update(tracking_update)
                msg['results']=[dict(start=k,pcm=encode(y)) for k,y,_ in self.neural_worker.drain()]
                if self.vad_worker:
                    for k,r,_ in self.vad_worker.drain():
                        if k<virtual:self.vad_late+=1
                        else:self.vad_ready[k]=r
                    if self.vad_due and self.vad_due[0]==virtual:
                        k=self.vad_due.popleft();decision=self.vad_ready.pop(k,None)
                        if decision is None:self.vad_missed+=1
                        else:self.vad_applied+=1;msg['vad_decision']=decision
                    stop=min(stop,offset+4800-virtual%4800)
                    if self.vad_due:stop=min(stop,offset+self.vad_due[0]-virtual)
                # Submit each model packet as soon as its last input sample is rendered.
                stop=min(stop,offset+self.dpdf.packet_size-self.cursor%self.dpdf.packet_size)
            msg['pcm']=encode(samples[offset:stop]);r=self.request(msg)
            y=decode(r['pcm'])
            if y.shape!=(stop-offset,) or not np.isfinite(y).all():raise RuntimeError('Invalid scheduled DSP output')
            out.append(y)
            self.cursor+=stop-offset;offset=stop
            for ch in r['chunks']:
                key=ch['start'];audio=decode(ch['pcm'])
                if self.gap_inference is not None:
                    accepted=self.neural_worker.submit(key,(key,audio),
                        expired_before=self.cursor-self.config['dpdf_buffer_ms']*48)
                else:accepted=self.neural_worker.submit(key,audio)
                if not accepted:self.neural_rejected+=1
            if self.vad_worker and mode=='ssb':
                for frame in r['vad_frames']:
                    due=self.cursor+self.extra+self.control_samples
                    self.vad_due.append(due);self.vad_worker.submit(due,decode(frame))
            self.monitor,self.output_meter=r['monitor'],r['output_meter'];self.scheduler_monitor=r['scheduler_monitor'];self.active_notches=r['active_notches']
            self.tracker_status=r['tracker']
        if mode=='ssb' and self.analysis is not None and len(samples):
            self.analysis.submit(samples)
        return np.concatenate(out) if out else np.empty(0,dtype='<f4')

    def close(self):
        try:
            if getattr(self,'qso_bridge',None):self.qso_bridge.close()
        finally:self._close_scheduled()

    def _close_scheduled(self):
        try:
            if getattr(self,'analysis',None) is not None:self.analysis.close()
        finally:
            try:
                if self.vad_worker:self.vad_worker.close()
            finally:
                try:
                    if self.neural_worker:self.neural_worker.close()
                    elif getattr(self,'dpdf',None):self.dpdf.close()
                finally:
                    if getattr(self,'ipc',None):self.ipc.close()
