"""Bounded independent display measurements. No browser DSP."""
from threading import Condition, Thread
import numpy as np

class DisplayMonitor:
    def __init__(self):
        self.cv=Condition();self.pending=None;self.latest={};self.closed=False
        self.raw=np.zeros(8192,dtype=np.float32);self.aud=self.raw.copy();self.count=0;self.pos=0;self.since=0
        self.thread=Thread(target=self.run,daemon=True,name='ssb-display');self.thread.start()

    def submit(self,raw,aud):
        n=len(raw)
        for x,y in ((raw,self.raw),(aud,self.aud)):
            k=min(n,len(y)-self.pos);y[self.pos:self.pos+k]=x[:k];y[:n-k]=x[k:]
        self.pos=(self.pos+n)%len(self.raw);self.count+=n;self.since+=n
        if self.count>=len(self.raw) and self.since>=4800:
            self.since=0
            with self.cv:
                self.pending=(np.roll(self.raw,-self.pos),np.roll(self.aud,-self.pos));self.cv.notify()

    def run(self):
        w=np.hanning(len(self.raw));scale=2/w.sum();freq=np.fft.rfftfreq(len(w),1/48000)
        bins=np.linspace(0,3500,160)
        while True:
            with self.cv:
                self.cv.wait_for(lambda:self.pending is not None or self.closed)
                if self.closed:return
                raw,aud=self.pending;self.pending=None
            def curve(x):
                p=20*np.log10(np.maximum(1e-7,np.abs(np.fft.rfft(x*w))*scale))
                return np.interp(bins,freq,p).tolist()
            def rms(x):return float(10*np.log10(max(1e-14,np.mean(np.square(x,dtype=np.float64)))))
            data=dict(raw=curve(raw),proc=curve(aud),rawStep=3500/159,procStep=3500/159,
                      input_db=rms(raw),output_db=rms(aud))
            with self.cv:self.latest=data

    def snapshot(self):
        with self.cv:return dict(self.latest)

    def close(self):
        with self.cv:self.closed=True;self.cv.notify_all()
        self.thread.join(timeout=2)
