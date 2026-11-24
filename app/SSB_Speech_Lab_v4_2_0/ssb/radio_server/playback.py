"""Bounded native playback buffer with occupancy-based clock correction."""
from threading import Lock
import numpy as np
from .profiles import RATE

class PlaybackBuffer:
    def __init__(self, target_ms, limit_ms):
        if not 0 < target_ms < limit_ms:
            raise ValueError('Invalid buffer targets')
        self.target = round(RATE*target_ms/1000)
        self.limit = round(RATE*limit_ms/1000)
        self.lock = Lock()
        self.data = np.empty(0, dtype=np.float32)
        self.ready = False
        self.phase = 0.
        self.underruns = self.overruns = self.gaps = 0
        self.ratio = 1.
        self.last_seq = None

    def push(self, seq, samples, discontinuity=False):
        with self.lock:
            if discontinuity or (self.last_seq is not None and seq != self.last_seq+1):
                self.gaps += 1
                self.data = self.data[:0]
                self.phase = 0.
                self.ready = False
                self.ratio = 1.
            self.last_seq = seq
            data = np.concatenate((self.data, samples))
            if len(data) > self.limit:
                self.overruns += 1
                data = data[-self.target:]
                self.phase = 0.
                self.ready = False
                self.ratio = 1.
            self.data = data

    def render(self, frames):
        with self.lock:
            if not self.ready:
                if len(self.data) < max(self.target, frames+2):
                    return np.zeros(frames, dtype=np.float32)
                self.ready = True
            # Small occupancy feedback changes the resampling ratio slowly.
            wanted = 1.+np.clip((len(self.data)-self.target)/RATE*.15, -.002, .002)
            self.ratio = .995*self.ratio + .005*wanted
            pos = self.phase + self.ratio*np.arange(frames)
            end = self.phase + self.ratio*frames
            consumed = int(end)
            if pos[-1] >= len(self.data)-1 or consumed >= len(self.data):
                self.underruns += 1
                self.data = self.data[:0]
                self.phase = 0.
                self.ready = False
                self.ratio = 1.
                return np.zeros(frames, dtype=np.float32)
            idx = pos.astype(int)
            frac = pos-idx
            out = self.data[idx]*(1-frac)+self.data[idx+1]*frac
            self.data = self.data[consumed:]
            self.phase = end-consumed
            return out.astype(np.float32)

    def state(self):
        with self.lock:
            return dict(buffer_ms=len(self.data)*1000/RATE, underruns=self.underruns,
                        overruns=self.overruns, gaps=self.gaps, ratio=self.ratio)
