"""Audio-class USB capture via PortAudio (sounddevice). No transmitting or CAT control."""
from __future__ import annotations
from pathlib import Path
from threading import Lock, Thread, Event
from queue import Queue, Empty, Full
import time
import numpy as np
import soundfile as sf

class Recorder:
    def __init__(self):
        self._lock = Lock()
        self._stream = None
        self._thread = None
        self._queue = None
        self._running = Event()
        self._filename = None
        self._started = None
        self._sample_rate = None
        self._peak = 0.0
        self._dropped = 0
        self._status = ''

    _devices_cache = {'at': 0.0, 'list': None}

    @staticmethod
    def devices(force=False):
        now = time.monotonic()
        if not force and Recorder._devices_cache['list'] is not None and now - Recorder._devices_cache['at'] < 20.0:
            return Recorder._devices_cache['list']
        import sounddevice as sd
        result=[]
        for i, d in enumerate(sd.query_devices()):
            if d['max_input_channels'] > 0:
                result.append({'id':i, 'name':d['name'], 'inputs':d['max_input_channels'],
                               'rate':int(round(d['default_samplerate']))})
        Recorder._devices_cache['at'] = now
        Recorder._devices_cache['list'] = result
        return result

    def start(self, device_id: int, dest: Path):
        import sounddevice as sd
        with self._lock:
            if self._running.is_set():
                raise RuntimeError('Recording is already active')
            info=sd.query_devices(device_id, 'input')
            if info['max_input_channels'] < 1:
                raise ValueError('The selected device has no audio input')
            # A 16-kHz recorder would destroy a 12-kHz IF signal irreversibly.
            # Request 48 kHz explicitly; if unsupported, report the error.
            sample_rate = 48000
            sd.check_input_settings(device=device_id, channels=1, samplerate=sample_rate, dtype='float32')
            dest.parent.mkdir(parents=True, exist_ok=True)
            q=Queue(maxsize=256)
            self._queue=q
            self._peak=0.0
            self._dropped=0
            self._status=''
            self._filename=dest
            self._started=time.monotonic()
            self._sample_rate=sample_rate
            self._running.set()
            def callback(indata, frames, time_info, status):
                if status:
                    self._status=str(status)
                if not self._running.is_set():
                    return
                samples=indata[:,0].copy()
                self._peak=max(self._peak*.85, float(np.max(np.abs(samples))) if len(samples) else 0)
                try:
                    q.put_nowait(samples)
                except Full:
                    self._dropped+=frames
            try:
                self._thread=Thread(target=self._writer, args=(dest, sample_rate,q),daemon=True)
                self._thread.start()
                self._stream=sd.InputStream(device=device_id,channels=1,samplerate=sample_rate,
                                            blocksize=1024,dtype='float32', callback=callback)
                self._stream.start()
            except Exception:
                self._running.clear()
                if self._stream:
                    self._stream.close()
                self._stream=None
                if self._thread:
                    self._thread.join(timeout=3)
                raise
            return str(dest)

    def _writer(self, path, sr, q):
        try:
            with sf.SoundFile(str(path),mode='w',samplerate=sr,channels=1,subtype='PCM_16') as f:
                while self._running.is_set() or not q.empty():
                    try:
                        samples=q.get(timeout=.1)
                    except Empty:
                        continue
                    f.write(samples)
        except Exception as e:
            self._status='Recording write error: '+str(e)
            self._running.clear()

    def stop(self):
        with self._lock:
            if not self._running.is_set() and self._stream is None:
                raise RuntimeError('Not recording')
            stream=self._stream
            self._stream=None
            if stream:
                stream.stop()
                stream.close()
            self._running.clear()
            if self._thread:
                self._thread.join(timeout=10)
            path=self._filename
            return {'file':str(path),'status':self._status,'dropped_frames':self._dropped}

    def status(self):
        return {'active':self._running.is_set(),
                'elapsed':round(time.monotonic()-self._started,1) if self._running.is_set() and self._started else 0,
                'peak':round(self._peak,3), 'clipping':self._peak>=0.98,
                'dropped_frames':self._dropped, 'warning':self._status,
                'rate':self._sample_rate}
