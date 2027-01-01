"""Receive-only native monitor and BlackHole sinks; never keys the radio."""
from __future__ import annotations
import logging
import queue
import re
from threading import RLock
import numpy as np
from ssb.audio.pa_lifecycle import PA_LOCK, same_name

LOG = logging.getLogger('ssb.audio.native')

RADIO = re.compile(r'usb\s+audio\s+codec|usb\s+pnp|ic[- ]?\d{3,4}|icom|elecraft|kenwood|yaesu|transceiver|\bradio\b', re.I)
RATE = 48000

def output_devices(sd=None):
    if sd is None:
        import sounddevice as sd
    with PA_LOCK:
        LOG.warning('output enumerate begin')
        try: devices=sd.query_devices()
        finally: LOG.warning('output enumerate end')
    return [{'id':i, 'name':str(d['name']), 'channels':int(d['max_output_channels'])}
            for i,d in enumerate(devices)
            if int(d['max_output_channels'])>0 and not RADIO.search(str(d['name']))]

class RxSink:
    def __init__(self, sd, device):
        self.name=device['name']; self.queue=queue.Queue(maxsize=4)
        self.current=None; self.offset=0; self.dropped=0; self.underruns=0
        channels=min(2, device['channels'])
        # Historical receive sink, without the extra native format-probe stream.
        LOG.warning('output open begin name=%r device=%s channels=%s', self.name, device['id'], channels)
        with PA_LOCK:
            self.stream=sd.OutputStream(device=device['id'],channels=channels,samplerate=RATE,
                                        blocksize=1024,dtype='float32',callback=self.callback)
            try: self.stream.start()
            except BaseException:
                self.stream.close()
                raise
        LOG.warning('output open end name=%r', self.name)

    def callback(self,outdata,frames,time_info,status):
        outdata.fill(0); pos=0
        while pos<frames:
            if self.current is None or self.offset>=len(self.current):
                try: self.current=self.queue.get_nowait(); self.offset=0
                except queue.Empty:
                    self.underruns+=1;return
            n=min(frames-pos,len(self.current)-self.offset)
            outdata[pos:pos+n,:]=self.current[self.offset:self.offset+n,None]
            self.offset+=n;pos+=n

    def feed(self,x):
        try: self.queue.put_nowait(x)
        except queue.Full:
            try:
                self.dropped+=len(self.queue.get_nowait())
                self.queue.put_nowait(x)
            except (queue.Empty,queue.Full): self.dropped+=len(x)

    def close(self):
        LOG.warning('output close begin name=%r dropped=%s underruns=%s', self.name, self.dropped, self.underruns)
        with PA_LOCK:
            try: self.stream.abort()
            finally: self.stream.close()
        LOG.warning('output close end name=%r', self.name)

class ReceiverOutputs:
    def __init__(self):
        self.lock=RLock();self.monitor=None;self.fldigi=None;self.token=0
    def _close(self):
        for sink in {self.monitor,self.fldigi}-{None}:
            try: sink.close()
            except Exception: LOG.exception('output close failed')
        self.monitor=self.fldigi=None
    def stop(self):
        with self.lock:
            self._close();self.token+=1;return self.state()
    def state(self):
        return {'token':self.token,'monitor':self.monitor.name if self.monitor else '',
                'fldigi':self.fldigi.name if self.fldigi else '',
                'dropped_samples':sum(s.dropped for s in {self.monitor,self.fldigi}-{None}),
                'underruns':sum(s.underruns for s in {self.monitor,self.fldigi}-{None})}
    def configure(self,monitor='',fldigi=False):
        import sounddevice as sd
        with self.lock:
            self._close();self.token+=1
            devs=output_devices(sd)
            if monitor:
                matches=[d for d in devs if same_name(d['name'],monitor)]
                if len(matches)!=1: raise ValueError('Selected RX output missing or ambiguous; rescan devices')
            else: matches=[]
            blackholes=[d for d in devs if 'blackhole' in d['name'].lower()]
            bh=next((d for d in blackholes if '2ch' in d['name'].lower()),blackholes[0] if blackholes else None)
            try:
                if matches: self.monitor=RxSink(sd,matches[0])
                if fldigi and bh:
                    self.fldigi=self.monitor if matches and matches[0]['id']==bh['id'] else RxSink(sd,bh)
            except Exception:
                LOG.exception('output configure failed token=%s', self.token)
                self._close();raise
            return self.state()
    def feed(self,token,raw,muted=False):
        if len(raw)!=2048*4:raise ValueError('Expected exactly 2048 float32 samples')
        x=np.frombuffer(raw,dtype='<f4')
        if not np.isfinite(x).all():raise ValueError('Invalid RX audio')
        x=np.clip(x,-1,1)
        with self.lock:
            if int(token)!=self.token:raise ValueError('RX output session expired')
            if self.monitor and self.monitor is not self.fldigi:
                self.monitor.feed(np.zeros_like(x) if muted else x)
            if self.fldigi: self.fldigi.feed(x)
            return self.state()
RX_OUTPUT=ReceiverOutputs()
