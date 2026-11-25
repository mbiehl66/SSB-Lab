"""Optional independent VAD analysis of aligned 100 ms reference packets."""
from collections import deque
from threading import Condition, Thread
import time
import numpy as np
from .metrics import LatencyWindow

class VadAnalysis:
    def __init__(self, config):
        self.config=config
        self.mode=config.get('mode','webrtc')
        if self.mode not in ('webrtc','dual','cnn_gru'):
            raise ValueError('Unknown VAD mode')
        self.model=self.make_model()
        self.cv=Condition();self.queue=deque();self.gen=0;self.latest=None
        self.version=0;self.stopped=False;self.error=None;self.dropped=0;self.completed=0
        self.processing=LatencyWindow()
        self.thread=Thread(target=self.run,daemon=True,name='ssb-vad');self.thread.start()

    def make_model(self):
        if self.mode=='cnn_gru':
            from ssb.suppression.neural.vad_stream import VADStream, MODEL_PATH
            model=VADStream(self.config.get('model_path',MODEL_PATH))
            for key,default,low,high in [('attack_ms',40,10,300),('hold_ms',120,0,500),
                                         ('release_ms',300,20,1500),('threshold',.5,.01,.99)]:
                value=float(self.config.get(key,default))
                if not np.isfinite(value):raise ValueError('Non-finite VAD setting')
                setattr(model.state,key,float(np.clip(value,low,high)))
            return model
        from ssb.suppression.neural.speech_vad import WebRtcVoiceDetector
        return WebRtcVoiceDetector(aggressiveness=2,dual=self.mode=='dual')

    def reset(self):
        with self.cv:
            self.gen+=1;self.dropped+=len(self.queue);self.queue.clear();self.latest=None;self.version+=1

    def submit(self,x):
        with self.cv:
            if self.stopped or self.error:return
            if len(self.queue)>=2:
                self.gen+=1;self.dropped+=len(self.queue);self.queue.clear();self.latest=None;self.version+=1
            self.queue.append((self.gen,time.monotonic(),x.copy()));self.cv.notify()

    def snapshot(self):
        with self.cv:
            if self.latest and time.monotonic()-self.latest[0]>.35:
                self.latest=None;self.version+=1
            return self.version,self.latest[1] if self.latest else None

    def state(self):
        with self.cv:
            state=dict(mode=self.mode,completed=self.completed,dropped=self.dropped,
                       error=self.error,pending=len(self.queue),capacity=2,
                       decision=self.latest[1] if self.latest and time.monotonic()-self.latest[0]<=.35 else None)
        state['processing_ms']=self.processing.state()
        return state

    def run(self):
        generation=0
        try:
            while True:
                with self.cv:
                    self.cv.wait_for(lambda:self.queue or self.stopped)
                    if self.stopped:return
                    gen,at,x=self.queue.popleft()
                if generation!=gen:
                    self.model=self.make_model();generation=gen
                started=time.perf_counter();r=self.model.process(x)
                self.processing.observe((time.perf_counter()-started)*1000)
                if self.mode=='cnn_gru':r=dict(r,speech_fraction=r['speech_state'])
                with self.cv:
                    if gen!=self.gen or time.monotonic()-at>.35:self.dropped+=1;continue
                    self.completed+=1;self.latest=(at,r);self.version+=1
        except Exception as exc:
            with self.cv:self.error=str(exc);self.latest=None;self.version+=1

    def close(self):
        with self.cv:self.stopped=True;self.queue.clear();self.cv.notify_all()
        self.thread.join(timeout=5)
        if self.thread.is_alive():raise RuntimeError('VAD worker failed to stop')
