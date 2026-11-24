"""Causal spectral measurement for the existing furnace tracker.

Match the Web Audio analyser's periodic Blackman window, magnitude smoothing
and 4096-point FFT. Scan every 384 samples (8 ms), independent of block size.
The analysis history is not an audio delay line.
"""
import numpy as np

class FurnaceSpectrum:
    N = 4096
    H = 384
    BINS = 512  # Covers 0–5988 Hz, beyond the tracker's 3800 Hz maximum.

    def __init__(self):
        phase = 2*np.pi*np.arange(self.N)/self.N
        self.window = .42-.5*np.cos(phase)+.08*np.cos(2*phase)
        self.reset()

    def reset(self):
        self.history = np.zeros(self.N, dtype=np.float32)
        self.smooth = np.zeros(self.BINS)
        self.pending = self.H

    def scans(self, samples):
        """Return [sample offset, spectrum] updates after consuming that offset."""
        out = []
        i = 0
        while i < len(samples):
            n = min(self.pending, len(samples)-i)
            self.history[:-n] = self.history[n:]
            self.history[-n:] = samples[i:i+n]
            i += n
            self.pending -= n
            if self.pending == 0:
                self.pending = self.H
                magnitude = np.abs(np.fft.rfft(self.history*self.window)[:self.BINS])/self.N
                self.smooth = .2*self.smooth+.8*magnitude
                db = 20*np.log10(np.maximum(1e-8, self.smooth))
                out.append([i, np.round(db, 5).tolist()])
        return out
