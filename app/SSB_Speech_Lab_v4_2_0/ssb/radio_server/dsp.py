"""Headless receive demodulation; explicit AF/real IF, no suppression yet."""
import numpy as np
from scipy.signal import firwin, lfilter, butter, sosfilt
from .profiles import RATE

class Receiver:
    def __init__(self, mode='af', carrier=12000, side='usb'):
        if mode not in ('af', 'if') or side not in ('usb', 'lsb') or not 8000 <= carrier <= 16000:
            raise ValueError('Invalid receiver configuration')
        self.mode, self.carrier, self.side = mode, carrier, side
        self.h = None
        if mode == 'if':
            edges = (12300, 16000) if side == 'usb' else (8000, 11700)
            # Same fixed IF side filters and baseband orders as the legacy worklet.
            self.h = firwin(255, edges, fs=RATE, pass_zero=False, scale=False, window='hamming')
            self.sos = np.vstack((butter(6, 3400, fs=RATE, output='sos'),
                                  butter(4, 165, fs=RATE, btype='highpass', output='sos')))
        self.reset()

    def reset(self):
        self.phase = 0.0
        self.fir_state = np.zeros(254)
        self.iir_state = np.zeros((5, 2))

    def process(self, samples):
        if self.mode == 'af':
            return samples
        x, self.fir_state = lfilter(self.h, [1.], samples, zi=self.fir_state)
        omega = 2*np.pi*self.carrier/RATE
        phases = self.phase + omega*np.arange(1, len(x)+1)
        self.phase = (self.phase + omega*len(x)) % (2*np.pi)
        y, self.iir_state = sosfilt(self.sos, 2*x*np.cos(phases), zi=self.iir_state)
        return y.astype('<f4')
