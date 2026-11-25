"""Opt-in client-only bounded adaptive playback; no radio DSP dependencies."""
from threading import Lock
import numpy as np

RATE = 48000


class AdaptivePlayback:
    def __init__(self, contest, fast_catchup=False):
        self.fast_catchup = bool(fast_catchup)
        self.minimum = 576 if contest else 1440
        self.maximum = 2880 if contest else 5760
        self.limit = 3840 if contest else 7680
        self.target = self.minimum
        self.data = np.empty(0, dtype=np.float32)
        self.lock = Lock()
        self.last = None
        self.last_size = 0
        self.ready = False
        self.phase = 0.
        self.ratio = 1.
        self.stable = 0
        self.gaps = self.underruns = self.overruns = 0
        self.concealed_samples = self.discarded_samples = self.silent_frames = 0
        self.duplicates = self.unfilled_gap_samples = 0

    def clear(self):
        self.discarded_samples += len(self.data)
        self.data = self.data[:0]
        self.ready = False
        self.phase = 0.
        self.ratio = 1.
        self.stable = 0

    def push(self, seq, samples, discontinuity=False):
        with self.lock:
            if self.last is not None and seq <= self.last and not discontinuity:
                self.duplicates += 1
                return
            missing = 0 if self.last is None else max(0, seq-self.last-1)
            if discontinuity or missing:
                self.gaps += 1
                self.stable = 0
                n = missing*self.last_size
                if not discontinuity and missing <= 2 and self.last_size == len(samples) and len(self.data) and n <= 960:
                    self.data = np.concatenate((self.data, np.zeros(n, dtype=np.float32)))
                    self.concealed_samples += n
                else:
                    self.unfilled_gap_samples += n
                    self.clear()
            self.last, self.last_size = seq, len(samples)
            self.data = np.concatenate((self.data, samples))
            if len(self.data) > self.limit:
                self.overruns += 1
                self.stable = 0
                drop = len(self.data)-self.limit
                self.discarded_samples += drop
                self.data = self.data[drop:]
                self.phase = 0.

    def render(self, frames, device_rate=RATE):
        with self.lock:
            out = np.zeros(frames, dtype=np.float32)
            base = RATE/device_rate
            if not self.ready:
                if len(self.data) < max(self.target, int(np.ceil(frames*base))+2):
                    self.silent_frames += frames
                    return out
                self.ready = True
            excess = len(self.data)-self.target
            fast = self.fast_catchup and excess > 240
            wanted = 1.+np.clip(excess/RATE*(.5 if fast else .15), -.002, .01 if fast else .002)
            self.ratio = .995*self.ratio+.005*wanted
            step = base*self.ratio
            pos = self.phase+step*np.arange(frames)
            n = min(frames, max(0, int(np.searchsorted(pos, len(self.data), side='left'))))
            if n:
                p = pos[:n]; j = p.astype(int); f = p-j
                out[:n] = self.data[j]*(1-f)+self.data[np.minimum(j+1,len(self.data)-1)]*f
            end = self.phase+step*frames
            used = int(end)
            if n < frames:
                self.underruns += 1
                self.silent_frames += frames-n
                # Play all available samples first, then re-prime; no valid-tail flush.
                self.data = self.data[:0]
                self.phase = 0.
                self.ready = False
                self.ratio = 1.
                self.stable = 0
                self.target = min(self.maximum, self.target+384)
            else:
                self.data = self.data[used:]
                self.phase = end-used
                self.stable += frames*base
                if self.stable >= 5*RATE:
                    self.target = max(self.minimum, self.target-48)
                    self.stable -= RATE
            return out

    def state(self):
        with self.lock:
            return dict(buffer_ms=len(self.data)/48, target_ms=self.target/48,
                        limit_ms=self.limit/48, underruns=self.underruns,
                        overruns=self.overruns, gaps=self.gaps, ratio=self.ratio,
                        concealed_samples=self.concealed_samples, discarded_samples=self.discarded_samples,
                        silent_frames=self.silent_frames, duplicates=self.duplicates,
                        unfilled_gap_samples=self.unfilled_gap_samples,fast_catchup=self.fast_catchup)
