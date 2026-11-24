"""Stateful AF filters; no lookahead, no browser dependency."""
import math
import numpy as np
from scipy.signal import butter, sosfilt
from .profiles import RATE

class AFFilters:
    def __init__(self):
        self.configure({"bandpass": False, "low": 250, "high": 2950,
                        "notch": False, "frequency": 1000, "width": 8})

    def configure(self, settings):
        if not isinstance(settings, dict) or set(settings) != {"bandpass", "low", "high", "notch", "frequency", "width"}:
            raise ValueError("Invalid filter settings")
        s = dict(settings)
        for k in ("bandpass", "notch"):
            if type(s[k]) is not bool:
                raise ValueError("Expected boolean filter switch")
        for k in ("low", "high", "frequency", "width"):
            if type(s[k]) not in (int, float) or not math.isfinite(s[k]):
                raise ValueError("Expected finite filter frequency")
        if not (40 <= s['low'] < s['high'] <= 6000 and 50 <= s['frequency'] <= 6000 and 2 <= s['width'] <= 800):
            raise ValueError("Filter frequency outside supported range")
        sections = []
        if s['bandpass']:
            sections.extend(butter(4, s['low'], fs=RATE, btype='highpass', output='sos'))
            sections.extend(butter(4, s['high'], fs=RATE, output='sos'))
        if s['notch']:
            w = 2*math.pi*s['frequency']/RATE
            a = math.sin(w)*s['width']/(2*s['frequency'])
            d = 1+a
            sections.append([1/d, -2*math.cos(w)/d, 1/d, 1, -2*math.cos(w)/d, (1-a)/d])
        self.sos = np.asarray(sections).reshape(-1, 6)
        self.settings = s
        self.reset()

    def reset(self):
        self.zi = np.zeros((len(self.sos), 2))

    def process(self, x):
        if not len(self.sos):
            return x
        y, self.zi = sosfilt(self.sos, x, zi=self.zi)
        return y.astype('<f4')

class Pipeline:
    def __init__(self, receiver):
        self.receiver = receiver
        self.mode = receiver.mode
        self.filters = AFFilters()

    def reset(self):
        self.receiver.reset()
        self.filters.reset()

    def process(self, samples):
        return self.process_demodulated(self.receiver.process(samples))

    def process_demodulated(self, samples):
        """Apply the shared AF filters after receiver demodulation."""
        return self.filters.process(samples)
